#!/usr/bin/env python3
"""Pack and validate native kernel-side audio boot images (stage13 + stage6 control).

Build-only: no device access, no adb/fastboot, no git operations.
"""
import gzip
import hashlib
import json
import runpy
import struct
import subprocess
from pathlib import Path

OUT = Path("/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/audio-native")
STAGE2_PACK = Path("/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/pack-battery-stage2.py")
ORIG_SYMVERS = Path("/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-audio-integration-v8-20261203/slice-combined-v2.20/work/source/Module.symvers")
NEW_SYMVERS = OUT / "work/source/Module.symvers"
KO_DIR = OUT / "ko"

FOOTER_SHA = "87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c"
EXPECTED_VM = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"
PAGE = 4096

REPLACED_MODS = {
    b"lib/modules/5.15/adsp_loader_dlkm.ko": KO_DIR / "adsp_loader_dlkm.ko",
    b"lib/modules/5.15/q6_dlkm.ko": KO_DIR / "q6_dlkm.ko",
    b"lib/modules/5.15/bolero_cdc_dlkm.ko": KO_DIR / "bolero_cdc_dlkm.ko",
}

BASE = runpy.run_path(str(STAGE2_PACK))
image_parts = BASE["image_parts"]
split_footer = BASE["split_footer"]
edit_entries = BASE["edit_entries"]
cpio_record = runpy.run_path(str(BASE["EDIT"]))["record"]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pad_page(section: bytes) -> bytes:
    return section + bytes(-len(section) % PAGE)


def check_symvers() -> dict:
    def load_sv(p: Path) -> dict:
        out = {}
        for line in p.read_text().splitlines():
            parts = line.split()
            if len(parts) >= 3:
                out[parts[1]] = (parts[0], parts[2])
        return out

    old_sv = load_sv(ORIG_SYMVERS)
    new_sv = load_sv(NEW_SYMVERS)
    missing = sorted(set(old_sv) - set(new_sv))
    crc_changed = sorted(s for s in set(old_sv) & set(new_sv) if old_sv[s][0] != new_sv[s][0])
    assert not missing, f"missing exported symbols: {missing[:10]}"
    assert not crc_changed, f"CRC changed on exported symbols: {crc_changed[:10]}"
    return {
        "old_symbol_count": len(old_sv),
        "new_symbol_count": len(new_sv),
        "missing": missing,
        "crc_changed": crc_changed,
    }


def check_modules() -> dict:
    info = {}
    for cpio_name, ko_path in REPLACED_MODS.items():
        data = ko_path.read_bytes()
        vm = subprocess.check_output(["modinfo", "-F", "vermagic", str(ko_path)], text=True).strip()
        assert vm == EXPECTED_VM, f"vermagic mismatch in {ko_path}: {vm}"
        parms = subprocess.check_output(["modinfo", "-F", "parm", str(ko_path)], text=True)
        assert "fx3_populate_gate" not in parms, f"fx3_populate_gate still present in {ko_path}"
        assert "fx3_bolero_gate" not in parms, f"fx3_bolero_gate still present in {ko_path}"
        assert b"FX3_NATIVE_AUDIO" in data, f"FX3_NATIVE_AUDIO marker missing in {ko_path}"
        info[cpio_name.decode()] = {
            "path": str(ko_path),
            "size": len(data),
            "sha256": sha256_bytes(data),
            "vermagic": vm,
            "gates_removed": True,
        }
    return info


def repack_and_validate(name: str, base_img: Path, out_img: Path) -> dict:
    base_bytes = base_img.read_bytes()
    base_sha = sha256_bytes(base_bytes)
    base = image_parts(base_img, base_sha)
    old_archive, old_footer = split_footer(base["ramdisk"])
    assert sha256_bytes(old_footer) == FOOTER_SHA

    old_entries = list(edit_entries(gzip.decompress(old_archive)))
    seen = set()
    packed_records = []
    for entry_name, fields, _data, raw in old_entries:
        if entry_name in REPLACED_MODS:
            raw = cpio_record(fields, entry_name, REPLACED_MODS[entry_name].read_bytes())
            seen.add(entry_name)
        packed_records.append(raw)
    assert seen == set(REPLACED_MODS), f"missed modules: {set(REPLACED_MODS) - seen}"

    new_initramfs = gzip.compress(b"".join(packed_records), compresslevel=9, mtime=0)
    new_root = new_initramfs + bytes(-len(new_initramfs) % 4) + old_footer
    header = bytearray(base_bytes[:PAGE])
    struct.pack_into("<I", header, 16, len(new_root))

    packed = bytes(header) + pad_page(base["kernel"]) + pad_page(new_root) + pad_page(base["dtb"])
    out_img.write_bytes(packed)
    out_sha = sha256_bytes(packed)
    out_img.with_suffix(".img.sha256").write_text(f"{out_sha}  {out_img.name}\n")

    rb_bytes = out_img.read_bytes()
    rb = image_parts(out_img, out_sha)
    rb_archive, rb_footer = split_footer(rb["ramdisk"])
    assert rb_bytes[:8] == b"ANDROID!"
    assert rb_bytes[:16] == base_bytes[:16] and rb_bytes[20:PAGE] == base_bytes[20:PAGE]
    k_size, r_size, s_size, page_size, hdr_ver = struct.unpack_from("<I4xI4xI8xII", rb_bytes, 8)
    dtb_size = struct.unpack_from("<I", rb_bytes, 1648)[0]
    assert page_size == PAGE and hdr_ver == 2 and s_size == 0
    assert k_size == len(base["kernel"]) == len(rb["kernel"])
    assert r_size == len(new_root) == len(rb["ramdisk"])
    assert dtb_size == len(base["dtb"]) == len(rb["dtb"])
    assert rb["kernel"] == base["kernel"]
    assert rb["dtb"] == base["dtb"]
    assert rb_footer == old_footer and sha256_bytes(rb_footer) == FOOTER_SHA
    assert len(packed) <= 96 * 1024 * 1024

    rb_entries = list(edit_entries(gzip.decompress(rb_archive)))
    old_map = {e[0]: e[1:] for e in old_entries}
    new_map = {e[0]: e[1:] for e in rb_entries}
    added = sorted(k.decode() for k in (new_map.keys() - old_map.keys()))
    removed = sorted(k.decode() for k in (old_map.keys() - new_map.keys()))
    changed = sorted(k.decode() for k in (old_map.keys() & new_map.keys()) if old_map[k][2] != new_map[k][2])
    expected_changed = sorted(k.decode() for k in REPLACED_MODS)
    assert added == [] and removed == [] and changed == expected_changed, (
        f"unexpected CPIO delta: added={added} removed={removed} changed={changed}"
    )
    assert [e[0] for e in rb_entries] == [e[0] for e in old_entries]
    # Confirm no auto-plant stopgap in fx3-stage4-probe
    assert b".fx3_audio_triggers_planted" not in new_map[b"fx3-stage4-probe"][1]

    return {
        "name": name,
        "output_image": str(out_img),
        "output_size": len(packed),
        "output_sha256": out_sha,
        "base_image": str(base_img),
        "base_sha256": base_sha,
        "header": {
            "version": hdr_ver,
            "page_size": page_size,
            "kernel_size": k_size,
            "ramdisk_size": r_size,
            "dtb_size": dtb_size,
            "only_ramdisk_size_changed": True,
        },
        "components": {
            "kernel_sha256": sha256_bytes(rb["kernel"]),
            "dtb_sha256": sha256_bytes(rb["dtb"]),
            "ramdisk_sha256": sha256_bytes(rb["ramdisk"]),
            "footer_size": len(rb_footer),
            "footer_sha256": sha256_bytes(rb_footer),
        },
        "cpio_delta": {
            "added": added,
            "removed": removed,
            "changed": changed,
            "member_count": len(rb_entries),
            "order_preserved": True,
            "auto_plant_absent": True,
        },
    }


def main() -> None:
    symvers = check_symvers()
    modules = check_modules()
    specs = [
        (
            "stage13-95c83605-audio-native",
            Path("/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/boot-geni-clkoptional.img"),
            OUT / "boot-stage13-95c83605-audio-native.img",
        ),
        (
            "stage6-94c4cc16-audio-native",
            Path("/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage6/boot.img"),
            OUT / "boot-stage6-94c4cc16-audio-native.img",
        ),
    ]
    images = []
    sha_lines = []
    for name, base_img, out_img in specs:
        res = repack_and_validate(name, base_img, out_img)
        images.append(res)
        sha_lines.append(f"{res['output_sha256']}  {out_img.name}\n")
        print(f"OK {out_img.name}: {res['output_size']} B, sha256={res['output_sha256'][:16]}...", flush=True)

    (OUT / "SHA256SUMS").write_text("".join(sha_lines))
    report = {
        "symvers_abi_check": symvers,
        "modules": modules,
        "images": images,
    }
    (OUT / "validation.json").write_text(json.dumps(report, indent=2) + "\n")
    print("ALL NATIVE AUDIO VALIDATIONS PASSED", flush=True)


if __name__ == "__main__":
    main()
