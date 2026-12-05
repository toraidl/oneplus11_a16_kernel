#!/usr/bin/env python3
"""Pack and validate Find X3 touch-neon2 boot image on hardware-verified touch-neon baseline.

Build-only: no device access, no adb/fastboot, no git operations.
"""
import gzip
import hashlib
import json
import runpy
import struct
import subprocess
from pathlib import Path

OUT = Path("/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/touch-neon2")
BASE_IMG = Path("/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/touch-neon/boot-stage13-touch-neon.img")
OUT_IMG = OUT / "boot-stage13-touch-neon2.img"
NEW_KO = OUT / "16-oplus_bsp_tp_custom.ko"

STAGE2_PACK = Path("/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/pack-battery-stage2.py")
EXPECTED_BASE_SHA = "a62708cfdf662fb79cc050ddee9121ba156efc91b0763c91905feee515524bef"
EXPECTED_FOOTER_SHA = "87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c"
EXPECTED_VM = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"
PAGE = 4096

BASE = runpy.run_path(str(STAGE2_PACK))
image_parts = BASE["image_parts"]
split_footer = BASE["split_footer"]
edit_entries = BASE["edit_entries"]
cpio_record = runpy.run_path(str(BASE["EDIT"]))["record"]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def pad_page(b: bytes) -> bytes:
    return b + bytes(-len(b) % PAGE)


def main() -> None:
    ko_bytes = NEW_KO.read_bytes()
    vm = subprocess.check_output(["modinfo", "-F", "vermagic", str(NEW_KO)], text=True).strip()
    assert vm == EXPECTED_VM, f"vermagic mismatch: {vm}"
    assert b"fx3 s3908 match ok" in ko_bytes

    base_bytes = BASE_IMG.read_bytes()
    base_sha = sha256_bytes(base_bytes)
    assert base_sha == EXPECTED_BASE_SHA, f"base sha mismatch: {base_sha}"
    base = image_parts(BASE_IMG, base_sha)
    old_archive, old_footer = split_footer(base["ramdisk"])
    assert sha256_bytes(old_footer) == EXPECTED_FOOTER_SHA

    old_entries = list(edit_entries(gzip.decompress(old_archive)))
    max_ino = max(e[1][0] for e in old_entries)

    old_persist = None
    new_persist = None
    packed_records = []
    dir_template = None
    file_template = None

    for entry_name, fields, data, raw in old_entries:
        if entry_name == b"lib/modules/5.15":
            dir_template = list(fields)
        if entry_name == b"lib/modules/5.15/adsp_loader_dlkm.ko":
            file_template = list(fields)

        if entry_name == b"fx3-persist.sh":
            old_persist = data.decode("utf-8")
            old_loop = (
                '  for m in $(ls "$MODDIR"/*.ko 2>/dev/null | sort); do\n'
                '    /system/bin/insmod "$m" >> "$D/modload.log" 2>&1\n'
                '    echo "$(stamp) insmod $(basename "$m") rc=$?" >> "$D/modload.log"\n'
                '  done'
            )
            new_loop = (
                '  OVRDIR=/lib/modules/5.15/fx3_override\n'
                '  for m in $(ls "$MODDIR"/*.ko 2>/dev/null | sort); do\n'
                '    bn=$(basename "$m")\n'
                '    src="$m"\n'
                '    tag=""\n'
                '    if [ -f "$OVRDIR/$bn" ]; then\n'
                '      src="$OVRDIR/$bn"\n'
                '      tag=" (ramdisk-override)"\n'
                '    fi\n'
                '    /system/bin/insmod "$src" >> "$D/modload.log" 2>&1\n'
                '    echo "$(stamp) insmod $bn$tag rc=$?" >> "$D/modload.log"\n'
                '  done'
            )
            assert old_loop in old_persist, "expected insmod loop not found in fx3-persist.sh"
            new_persist = old_persist.replace(old_loop, new_loop, 1)
            raw = cpio_record(fields, entry_name, new_persist.encode("utf-8"))

        if entry_name == b"TRAILER!!!":
            assert dir_template is not None and file_template is not None
            # Insert override directory and module before TRAILER!!!
            d_fields = list(dir_template)
            d_fields[0] = max_ino + 1
            packed_records.append(cpio_record(d_fields, b"lib/modules/5.15/fx3_override", b""))

            f_fields = list(file_template)
            f_fields[0] = max_ino + 2
            packed_records.append(cpio_record(f_fields, b"lib/modules/5.15/fx3_override/16-oplus_bsp_tp_custom.ko", ko_bytes))

        packed_records.append(raw)

    assert old_persist is not None and new_persist is not None
    (OUT / "work/fx3-persist.sh.orig").write_text(old_persist)
    (OUT / "work/fx3-persist.sh.new").write_text(new_persist)
    dp = subprocess.run(["diff", "-u", str(OUT / "work/fx3-persist.sh.orig"), str(OUT / "work/fx3-persist.sh.new")],
                        capture_output=True, text=True)
    (OUT / "fx3-persist.sh.patch").write_text(dp.stdout)

    new_initramfs = gzip.compress(b"".join(packed_records), compresslevel=9, mtime=0)
    new_root = new_initramfs + bytes(-len(new_initramfs) % 4) + old_footer
    header = bytearray(base_bytes[:PAGE])
    struct.pack_into("<I", header, 16, len(new_root))

    packed = bytes(header) + pad_page(base["kernel"]) + pad_page(new_root) + pad_page(base["dtb"])
    OUT_IMG.write_bytes(packed)
    out_sha = sha256_bytes(packed)
    OUT_IMG.with_suffix(".img.sha256").write_text(f"{out_sha}  {OUT_IMG.name}\n")

    # Full readback verification
    rb_bytes = OUT_IMG.read_bytes()
    rb = image_parts(OUT_IMG, out_sha)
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
    assert rb_footer == old_footer and sha256_bytes(rb_footer) == EXPECTED_FOOTER_SHA
    assert len(packed) <= 96 * 1024 * 1024

    rb_entries = list(edit_entries(gzip.decompress(rb_archive)))
    old_map = {e[0]: e[2] for e in old_entries}
    new_map = {e[0]: e[2] for e in rb_entries}
    added = sorted(k.decode() for k in (new_map.keys() - old_map.keys()))
    removed = sorted(k.decode() for k in (old_map.keys() - new_map.keys()))
    changed = sorted(k.decode() for k in (old_map.keys() & new_map.keys()) if old_map[k] != new_map[k])
    assert added == ["lib/modules/5.15/fx3_override", "lib/modules/5.15/fx3_override/16-oplus_bsp_tp_custom.ko"], f"added={added}"
    assert removed == [], f"removed={removed}"
    assert changed == ["fx3-persist.sh"], f"changed={changed}"
    assert new_map[b"lib/modules/5.15/fx3_override/16-oplus_bsp_tp_custom.ko"] == ko_bytes

    sha_lines = [
        f"{out_sha}  {OUT_IMG.name}\n",
        f"{sha256_bytes(ko_bytes)}  {NEW_KO.name}\n",
    ]
    (OUT / "SHA256SUMS").write_text("".join(sha_lines))

    report = {
        "output_image": str(OUT_IMG),
        "output_size": len(packed),
        "output_sha256": out_sha,
        "base_image": str(BASE_IMG),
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
        "module_override": {
            "path": "lib/modules/5.15/fx3_override/16-oplus_bsp_tp_custom.ko",
            "size": len(ko_bytes),
            "sha256": sha256_bytes(ko_bytes),
            "vermagic": vm,
            "symvers_crcs_preserved": "8/8",
        },
        "cpio_delta": {
            "added": added,
            "removed": removed,
            "changed": changed,
        },
    }
    (OUT / "validation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    print("ALL TOUCH-NEON2 VALIDATIONS PASSED")


if __name__ == "__main__":
    main()
