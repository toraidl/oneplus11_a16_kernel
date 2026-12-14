#!/usr/bin/env python3
"""Manifest-driven zero-hardware-KSU vendor packer for SM8250 5.15 (2026-12-14).

Bakes ALL remaining hardware KSU modules directly into vendor.img for:
  1. OnePlus 8T (kebab / KB2000):
     - Base: vendor-kebab-5.15-fastboot-v2-20261214.img (s2idle/BT/SLPI/CNSS/MHI-PM/NFC/OIS + fastboot fstab)
     - Adds: oplus_bsp_tri_key.ko, oplus_bsp_ist_up.ko, oplus_bsp_ist_down.ko
  2. OPPO Find X3 (OP4E5D / PEDM00):
     - Base: vendor-fx3-5.15-s2idle-20261213.img (r5 Goodix FOD/ESOC/SW-QMAP + s2idle/BT/SLPI/CNSS/MHI-PM)
     - Replaces: camera.ko, leds-qpnp-flash-v2.ko, oplus_sensor.ko (<- oplus_sensor6.ko 6792B 4.19 ABI)
     - Adds: synx-driver.ko, videocc-sm8250.ko, msm-cvp.ko, mhi_dev_satellite.ko

Runs Full Boot+Vendor ABI Gate, fsck.erofs, and Extract-Verify Gate G0 on both images.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

ROOT = Path("/home/bruce/kernel_build")
OUT_DIR = ROOT / "out/sm8250-s2idle-baseline-20261213"
EROFS_BIN = Path("/home/bruce/coloros_port/bin/Linux/x86_64")
FSCK_EROFS = Path("/home/bruce/coloros_port/otatools/bin/fsck.erofs")
KERNEL_SYMVERS = ROOT / "fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/vmlinux.symvers"
BAKE_DIR = Path("/tmp/bake-20261214")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_fs(p: Path, prefix: str) -> dict[str, tuple[str, str, str]]:
    out = {}
    for l in p.read_text().splitlines():
        sp = l.split()
        if len(sp) >= 4:
            k = sp[0]
            if k.startswith(prefix):
                k = "vendor" + k[len(prefix):]
            out[k] = tuple(sp[1:4])
    return out


def parse_fc(p: Path, prefix: str) -> dict[str, str]:
    out = {}
    for l in p.read_text().splitlines():
        sp = l.split()
        if len(sp) >= 2:
            k = sp[0].replace(r"\.", ".").replace(r"\+", "+")
            if k.startswith(prefix):
                k = "/vendor" + k[len(prefix):]
            out[k] = sp[-1]
    return out


def run_full_abi_gate(boot_img: Path, vmod_dir: Path) -> dict:
    blob = boot_img.read_bytes()
    magic, ksize, kaddr, rsize, raddr, ssize, saddr, tags, psize, hver, osver = struct.unpack("<8s10I", blob[:48])
    align = lambda v, p=4096: (v + p - 1) & ~(p - 1)
    off_r = psize + align(ksize, psize)
    cpio = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(blob[off_r:off_r + rsize])

    providers: dict[str, tuple[str, int]] = {}
    for row in KERNEL_SYMVERS.read_text().splitlines():
        parts = row.split()
        if len(parts) >= 2:
            providers[parts[1]] = ("vmlinux", int(parts[0], 16))

    boot_kos: dict[str, bytes] = {}
    boot_load: list[str] = []
    pos = 0
    while pos + 110 <= len(cpio):
        fields = [int(cpio[pos + 6 + i * 8:pos + 14 + i * 8], 16) for i in range(13)]
        fsz, nsz = fields[6], fields[11]
        name = cpio[pos + 110:pos + 110 + nsz - 1].decode(errors="replace")
        d0 = align(pos + 110 + nsz, 4)
        data = cpio[d0:d0 + fsz]
        pos = align(d0 + fsz, 4)
        if name == "TRAILER!!!":
            break
        if name.startswith("lib/modules/5.15/") and name.endswith(".ko"):
            boot_kos[name.split("/")[-1]] = data
        elif name == "lib/modules/5.15/modules.load":
            boot_load = [l.strip() for l in data.decode().splitlines() if l.strip()]

    with tempfile.TemporaryDirectory() as td:
        for bn in boot_load:
            p = Path(td) / bn
            p.write_bytes(boot_kos[bn])
            r = subprocess.run(["/sbin/modprobe", "--show-exports", str(p)], capture_output=True, text=True)
            for l in r.stdout.splitlines():
                sp = l.split()
                if len(sp) >= 2:
                    providers[sp[1]] = (f"boot:{bn}", int(sp[0], 16))

    vendor_kos = sorted(vmod_dir.glob("*.ko"))
    for p in vendor_kos:
        r = subprocess.run(["/sbin/modprobe", "--show-exports", str(p)], capture_output=True, text=True)
        for l in r.stdout.splitlines():
            sp = l.split()
            if len(sp) >= 2:
                providers[sp[1]] = (f"vendor:{p.name}", int(sp[0], 16))
    for p in vendor_kos:
        r = subprocess.run(["/sbin/modprobe", "--dump-modversions", str(p)], capture_output=True, text=True, check=True)
        for l in r.stdout.splitlines():
            crc_s, sym = l.split()[:2]
            own = providers.get(sym)
            assert own is not None, f"VENDOR MISSING SYMBOL {p.name}: {sym}"
            assert own[1] == int(crc_s, 16), f"VENDOR CRC MISMATCH {p.name}: {sym} {crc_s} vs {own}"

    return {"boot_modules": len(boot_load), "vendor_modules": len(vendor_kos), "missing": 0, "crc_mismatch": 0}


def pack_device(
    device: str,
    base_vendor: Path,
    boot_img: Path,
    out_vendor: Path,
    ko_replace: dict[str, tuple[Path, str | None]],  # dst_name -> (src_path, new_deps_or_None)
    ko_add: dict[str, tuple[Path, str]],              # dst_name -> (src_path, deps)
    rc_rel: str,
    rc_patches: list[tuple[str, str]],
    erofs_args: list[str],
    expected_ctx_counts: dict[str, int],
) -> dict:
    work = Path(f"/tmp/pack-noksu-{device}")
    if work.exists():
        shutil.rmtree(work)
    (work / "ext").mkdir(parents=True)
    (work / "verify").mkdir(parents=True)

    in_copy = work / "vendor.img"
    shutil.copyfile(base_vendor, in_copy)
    subprocess.run([str(EROFS_BIN / "extract.erofs"), "-x", "-i", str(in_copy), "-o", str(work / "ext"), "-T0"],
                   check=True, stdout=subprocess.DEVNULL)

    vroot = work / "ext/vendor"
    fs_cfg = work / "ext/config/vendor_fs_config"
    fc_cfg = work / "ext/config/vendor_file_contexts"
    orig_fs = work / "base_fs_config.orig"
    orig_fc = work / "base_file_contexts.orig"
    shutil.copyfile(fs_cfg, orig_fs)
    shutil.copyfile(fc_cfg, orig_fc)

    vmod = vroot / "lib/modules/5.15"
    dep_path = vmod / "modules.dep"
    dep_map: dict[str, str] = {}
    for l in dep_path.read_text().splitlines():
        if l.strip():
            k, v = l.split(":", 1)
            dep_map[k.strip()] = v.strip()

    baked_shas = {}
    for name, (src, new_deps) in ko_replace.items():
        dst = vmod / name
        assert dst.exists(), f"{device}: expected existing {dst}"
        shutil.copyfile(src, dst)
        os.chmod(dst, 0o644)
        baked_shas[f"lib/modules/5.15/{name}"] = sha256_file(dst)
        if new_deps is not None:
            dep_map[name] = new_deps

    fs_append = []
    fc_append = []
    for name, (src, deps) in ko_add.items():
        dst = vmod / name
        existed = dst.exists()
        shutil.copyfile(src, dst)
        os.chmod(dst, 0o644)
        baked_shas[f"lib/modules/5.15/{name}"] = sha256_file(dst)
        dep_map[name] = deps
        if not existed:
            rel = f"lib/modules/5.15/{name}"
            fs_append.append(f"vendor/{rel} 0 0 0644")
            esc = re.escape(f"/vendor/{rel}").replace(r"\/", "/")
            fc_append.append(f"{esc} u:object_r:vendor_file:s0")

    dep_path.write_text("\n".join(f"{k}: {v}" if v else f"{k}:" for k, v in dep_map.items()) + "\n", encoding="utf-8")
    if fs_append:
        fs_cfg.write_text(fs_cfg.read_text().rstrip("\n") + "\n" + "\n".join(fs_append) + "\n")
    if fc_append:
        fc_cfg.write_text(fc_cfg.read_text().rstrip("\n") + "\n" + "\n".join(fc_append) + "\n")

    rc_path = vroot / rc_rel
    rc_txt = rc_path.read_text(encoding="utf-8")
    for old_s, new_s in rc_patches:
        assert old_s in rc_txt, f"{device}: patch anchor not found in {rc_rel}: {old_s!r}"
        rc_txt = rc_txt.replace(old_s, new_s, 1)
    rc_path.write_text(rc_txt, encoding="utf-8")
    baked_shas[rc_rel] = sha256_file(rc_path)
    baked_shas["lib/modules/5.15/modules.dep"] = sha256_file(dep_path)

    abi_res = run_full_abi_gate(boot_img, vmod)
    print(f"[{device}] ABI GATE PASS: {abi_res}")

    subprocess.run([
        str(EROFS_BIN / "mkfs.erofs"),
        *erofs_args,
        "-T", "1648635685",
        "--mount-point=/vendor",
        f"--fs-config-file={fs_cfg}",
        f"--file-contexts={fc_cfg}",
        str(out_vendor),
        str(vroot),
    ], check=True, stdout=subprocess.DEVNULL)

    subprocess.run([str(FSCK_EROFS), str(out_vendor)], check=True, stdout=subprocess.DEVNULL)
    verify_in = work / "verify_in.img"
    shutil.copyfile(out_vendor, verify_in)
    subprocess.run([str(EROFS_BIN / "extract.erofs"), "-x", "-i", str(verify_in), "-o", str(work / "verify"), "-T0"],
                   check=True, stdout=subprocess.DEVNULL)

    ver_root = work / "verify/verify_in"
    ver_fs = parse_fs(work / "verify/config/verify_in_fs_config", "verify_in")
    ver_fc = parse_fc(work / "verify/config/verify_in_file_contexts", "/verify_in")
    base_fs = parse_fs(orig_fs, "vendor")
    base_fc = parse_fc(orig_fc, "/vendor")

    fs_regress = [(k, v, ver_fs.get(k)) for k, v in base_fs.items() if ver_fs.get(k) != v]
    fc_regress = [(k, v, ver_fc.get(k)) for k, v in base_fc.items() if ver_fc.get(k) != v]
    assert not fs_regress, f"{device} FS_CONFIG REGRESSION: {fs_regress[:5]}"
    assert not fc_regress, f"{device} SELINUX REGRESSION: {fc_regress[:5]}"

    ctx_counts = {}
    for ctx_name, exp_cnt in expected_ctx_counts.items():
        full_ctx = f"u:object_r:{ctx_name}:s0"
        actual_cnt = sum(1 for v in ver_fc.values() if v == full_ctx)
        assert actual_cnt == exp_cnt, f"{device} {ctx_name} count mismatch: {actual_cnt} != {exp_cnt}"
        ctx_counts[ctx_name] = actual_cnt

    for rel, exp_sha in baked_shas.items():
        got_sha = sha256_file(ver_root / rel)
        assert got_sha == exp_sha, f"{device} extracted SHA mismatch for {rel}: {got_sha} != {exp_sha}"

    v_sha = sha256_file(out_vendor)
    v_size = out_vendor.stat().st_size
    shutil.rmtree(work)
    print(f"[{device}] GATE G0 PASS: {out_vendor.name} ({v_size} B, sha256={v_sha})")
    return {
        "image": str(out_vendor),
        "size": v_size,
        "sha256": v_sha,
        "abi_gate": abi_res,
        "selinux_counts": ctx_counts,
        "regressions": 0,
        "baked_files": baked_shas,
    }


def main() -> None:
    kebab_res = pack_device(
        device="kebab",
        base_vendor=OUT_DIR / "vendor-kebab-5.15-fastboot-v2-20261214.img",
        boot_img=OUT_DIR / "boot-kebab-5.15-smb5-mp2650-otg-v3-20261214.img",
        out_vendor=OUT_DIR / "vendor-kebab-5.15-noksu-20261214.img",
        ko_replace={},
        ko_add={
            "oplus_bsp_tri_key.ko": (BAKE_DIR / "kebab/oplus_bsp_tri_key.ko", "panel_event_notifier.ko"),
            "oplus_bsp_ist_up.ko": (BAKE_DIR / "kebab/oplus_bsp_ist_up.ko", "oplus_bsp_tri_key.ko"),
            "oplus_bsp_ist_down.ko": (BAKE_DIR / "kebab/oplus_bsp_ist_down.ko", "oplus_bsp_tri_key.ko"),
        },
        rc_rel="etc/init/hw/init.sm8250-5.15.rc",
        rc_patches=[
            (
                "smp2p_sleepstate sm8250_bt_wakeup_fix nxp-nci",
                "smp2p_sleepstate sm8250_bt_wakeup_fix nxp-nci oplus_bsp_tri_key oplus_bsp_ist_up oplus_bsp_ist_down",
            ),
        ],
        erofs_args=["-zlz4hc,12", "-C16384"],
        expected_ctx_counts={
            "same_process_hal_file": 302,
            "vendor_qti_init_shell_exec": 14,
            "vendor_firmware_file": 61,
            "vendor_modinstall-sh_exec": 1,
        },
    )

    fx3_res = pack_device(
        device="fx3",
        base_vendor=OUT_DIR / "vendor-fx3-5.15-s2idle-20261213.img",
        boot_img=OUT_DIR / "boot-fx3-5.15-smb5-v2-20261214.img",
        out_vendor=OUT_DIR / "vendor-fx3-5.15-noksu-20261214.img",
        ko_replace={
            "camera.ko": (BAKE_DIR / "fx3/camera.ko", "leds-qpnp-flash-v2.ko synx-driver.ko"),
            "leds-qpnp-flash-v2.ko": (BAKE_DIR / "fx3/leds-qpnp-flash-v2.ko", ""),
            "oplus_sensor.ko": (BAKE_DIR / "fx3/oplus_sensor6.ko", ""),
        },
        ko_add={
            "synx-driver.ko": (BAKE_DIR / "fx3/synx-driver.ko", ""),
            "videocc-sm8250.ko": (BAKE_DIR / "fx3/videocc-sm8250.ko", ""),
            "msm-cvp.ko": (BAKE_DIR / "fx3/msm-cvp.ko", "synx-driver.ko"),
            "mhi_dev_satellite.ko": (BAKE_DIR / "fx3/mhi_dev_satellite.ko", ""),
        },
        rc_rel="etc/init/hw/init.fx3-5.15.rc",
        rc_patches=[
            (
                "mhi_dev_uci mhi_pci_generic fx3_rmnet_ctl fx3_mhi_net rmnet",
                "mhi_dev_uci mhi_dev_satellite mhi_pci_generic fx3_rmnet_ctl fx3_mhi_net rmnet",
            ),
            (
                "camcc-sm8250 leds-qpnp-flash-v2 camera",
                "camcc-sm8250 leds-qpnp-flash-v2 synx-driver camera videocc-sm8250 msm-cvp",
            ),
        ],
        erofs_args=["-zlz4hc,1"],
        expected_ctx_counts={
            "same_process_hal_file": 147,
            "vendor_qti_init_shell_exec": 14,
            "vendor_firmware_file": 61,
        },
    )

    out_json = ROOT / "sm8250_s2idle_fixes/pack-baseline-20261213/noksu-vendor-20261214.json"
    out_json.write_text(json.dumps({"kebab": kebab_res, "fx3": fx3_res}, indent=2) + "\n")
    print("WROTE:", out_json)


if __name__ == "__main__":
    main()
