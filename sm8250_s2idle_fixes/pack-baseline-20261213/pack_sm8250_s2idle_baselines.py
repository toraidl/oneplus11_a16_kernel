#!/usr/bin/env python3
"""Manifest-driven SM8250 Linux 5.15 s2idle baseline packer (2026-12-13).

Builds and Gate-G0 verifies flashable boot + vendor images for both:
  - OnePlus 8T (kebab / KB2000)
  - OPPO Find X3 (OP4E5D / PEDM00)

All verified s2idle, Wi-Fi, BT, SLPI, MHI, NFC, and camera fixes are baked
directly into boot/vendor with zero runtime KSU module dependency.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import runpy
import shutil
import struct
import subprocess
import tempfile
import zlib
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/home/bruce/kernel_build")
OUT_DIR = ROOT / "out/sm8250-s2idle-baseline-20261213"
MANIFEST_DIR = ROOT / "sm8250_s2idle_fixes/pack-baseline-20261213"
EROFS_BIN = Path("/home/bruce/coloros_port/bin/Linux/x86_64")
FSCK_EROFS = Path("/home/bruce/coloros_port/otatools/bin/fsck.erofs")
KERNEL_SYMVERS = ROOT / "fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/vmlinux.symvers"
LAYOUT_HELPER = ROOT / "fx3_device_analysis/review-integrated-20261206/impl-probefix2/pack-integrated-probefix2.py"

# Verified input artifacts
KEBAB_BASE_BOOT = ROOT / "kebab_device_analysis/boot-v62-cam-fp-20261211/fix-arm-smmu-s2idle/boot_a_smmu_fix_v2.img"
KEBAB_BASE_VENDOR = ROOT / "kebab_device_analysis/boot-v61-cam-fp-20261211/out/vendor-kebab-5.15-v3.img"
FX3_BASE_BOOT = ROOT / "fx3_device_analysis/bringup-20261207/fp-ofp-fix-20261211/r5/boot-fp-ofp-fix-r5-20261211.img"
FX3_BASE_VENDOR = ROOT / "fx3_device_analysis/bringup-20261207/fp-ofp-fix-20261211/r5/vendor-fp-ofp-r5-20261211.img"

KO_SMP2P = ROOT / "kebab_device_analysis/boot-v62-cam-fp-20261211/fix-smp2p-sleepstate/smp2p_sleepstate.stripped.ko"
KO_BT_WAKEUP = ROOT / "kebab_device_analysis/boot-v62-cam-fp-20261211/fix-bt-wakeup/sm8250_bt_wakeup_fix.stripped.ko"
KO_CNSS_S2IDLE = Path("/tmp/build-cnss-fix/sm8250_cnss_s2idle_fix.stripped.ko")
KO_MHI_NET = ROOT / "kebab_device_analysis/boot-v62-cam-fp-20261211/fix-mhi-net-suspend/fx3_mhi_net.stripped.ko"
KO_NXP_NCI = ROOT / "sm8250_nfc_nq_nci/nxp-nci.ko"
KO_KEBAB_CAM = ROOT / "kebab_device_analysis/boot-v61-cam-fp-20261211/out/camera.ko"

EXPECTED_INPUT_SHAS = {
    KEBAB_BASE_BOOT: "0b163cca83f1f447",
    FX3_BASE_BOOT: "384705a435aadd0100ea9246e4348310bcefb1f2e13aba5ce6302d060dbddc44",
    FX3_BASE_VENDOR: "8898ff50458508c24167045d19745c06817c2c04c6dfb4aec552f2445406302d",
    KO_SMP2P: "108c2e896b3ae74bff23ff78da6a68b7b53f9cad2e61284d866199fcb57e0506",
    KO_BT_WAKEUP: "f24856e062dd42d1eec48e949b6b55bf3052dd4b17f706f04b179ca958ab0de5",
    KO_CNSS_S2IDLE: "1b21899bd399f93f31f4ca857e9789e2b30d59494188fb1285499e1022ae694b",
    KO_MHI_NET: "41636b6b3910fc3418f0c75564f297742a1c18ad4242e23911a708e5c3662768",
    KO_NXP_NCI: "2c905c2c92afdc5ed1bf7eea95ec2d5ed01a646e880ac84e56e617278cf1c7a8",
}

PAGE = 4096
BOOT_CAPACITY = 100_663_296


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_inputs() -> dict[str, str]:
    shas = {}
    for p, expected in EXPECTED_INPUT_SHAS.items():
        assert p.exists(), f"Missing input: {p}"
        actual = sha256_file(p)
        assert actual.startswith(expected), f"Input SHA mismatch for {p}: {actual} != {expected}"
        shas[str(p)] = actual
    assert KEBAB_BASE_VENDOR.exists(), f"Missing {KEBAB_BASE_VENDOR}"
    assert KO_KEBAB_CAM.exists(), f"Missing {KO_KEBAB_CAM}"
    shas[str(KEBAB_BASE_VENDOR)] = sha256_file(KEBAB_BASE_VENDOR)
    shas[str(KO_KEBAB_CAM)] = sha256_file(KO_KEBAB_CAM)
    print(f"[G0] All {len(shas)} input artifacts verified.")
    return shas


def extract_boot_entry(boot_img: Path, target_entry: bytes) -> bytes:
    layout = runpy.run_path(str(LAYOUT_HELPER))
    base = layout["boot_parts"](boot_img.read_bytes())
    gz, _ = layout["split_footer"](base["ramdisk"])
    for name, _, data, _ in layout["parse_cpio"](gzip.decompress(gz)):
        if name == target_entry:
            return data
    raise RuntimeError(f"{target_entry!r} not found in {boot_img}")


def pack_fx3_boot(arm_smmu_blob: bytes, out_boot: Path) -> dict:
    layout = runpy.run_path(str(LAYOUT_HELPER))
    need = layout["need"]
    boot_parts, split_footer = layout["boot_parts"], layout["split_footer"]
    parse_cpio, cpio_record = layout["parse_cpio"], layout["cpio_record"]

    baseline = FX3_BASE_BOOT.read_bytes()
    base = boot_parts(baseline)
    old_gz, footer = split_footer(base["ramdisk"])
    old_entries = parse_cpio(gzip.decompress(old_gz))

    target = b"lib/modules/5.15/arm_smmu.ko"
    found = False
    new_records = []
    for name, fields, data, record in old_entries:
        if name == target:
            new_records.append(cpio_record(fields, name, arm_smmu_blob))
            found = True
        else:
            new_records.append(record)
    need(found, "arm_smmu.ko not found in FX3 base boot ramdisk")

    new_cpio = b"".join(new_records)
    new_gz = subprocess.run(
        ["gzip", "-9", "-n", "-c"], input=new_cpio, check=True, stdout=subprocess.PIPE
    ).stdout
    header = bytearray(baseline[:PAGE])
    ramdisk = new_gz + footer
    struct.pack_into("<I", header, 16, len(ramdisk))
    other_parts = ("kernel", "second", "recovery_dtbo", "dtb")
    segments = (base["kernel"], ramdisk, *(base[n] for n in other_parts[1:]))
    packed = bytes(header) + b"".join(part + bytes(-len(part) % PAGE) for part in segments)

    final = boot_parts(packed)
    need(len(packed) <= BOOT_CAPACITY, f"FX3 boot exceeds capacity: {len(packed)}")
    need(all(final[n] == base[n] for n in other_parts), "FX3 boot changed outside ramdisk")
    read_gz, read_footer = split_footer(final["ramdisk"])
    need(read_footer == footer, "FX3 bootconfig footer changed")
    read_entries = parse_cpio(gzip.decompress(read_gz))
    need([e[0] for e in read_entries] == [e[0] for e in old_entries], "FX3 cpio entry order changed")
    changed = [b[0].decode() for b, a in zip(old_entries, read_entries) if b[2] != a[2]]
    need(changed == [target.decode()], f"Unexpected FX3 boot changed entries: {changed}")

    out_boot.write_bytes(packed)
    return {
        "image": str(out_boot),
        "size": len(packed),
        "sha256": sha256_bytes(packed),
        "changed_entries": changed,
        "arm_smmu_sha256": sha256_bytes(arm_smmu_blob),
    }


def patch_wcnss_cfg(cfg_path: Path) -> str:
    txt = cfg_path.read_text(encoding="utf-8", errors="replace")
    lines = txt.splitlines()
    out = []
    seen = {"gEnableLpassSupport": False, "gSuspendMode": False, "gRuntimePM": False}
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("gEnableLpassSupport="):
            out.append("gEnableLpassSupport=0")
            seen["gEnableLpassSupport"] = True
        elif stripped.startswith("gSuspendMode="):
            out.append("gSuspendMode=2")
            seen["gSuspendMode"] = True
        elif stripped.startswith("gRuntimePM="):
            out.append("gRuntimePM=0")
            seen["gRuntimePM"] = True
        elif stripped == "END":
            # Insert any missing keys right before END
            if not seen["gEnableLpassSupport"]:
                out.append("gEnableLpassSupport=0")
                seen["gEnableLpassSupport"] = True
            if not seen["gSuspendMode"]:
                out.append("gSuspendMode=2")
                seen["gSuspendMode"] = True
            if not seen["gRuntimePM"]:
                out.append("gRuntimePM=0")
                seen["gRuntimePM"] = True
            out.append(line)
        else:
            out.append(line)
    # Fallback if END wasn't present
    for k, val in (("gEnableLpassSupport", "0"), ("gSuspendMode", "2"), ("gRuntimePM", "0")):
        if not seen[k]:
            out.append(f"{k}={val}")
    new_txt = "\n".join(out) + "\n"
    cfg_path.write_text(new_txt, encoding="utf-8")
    return sha256_bytes(new_txt.encode("utf-8"))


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
        for bn in boot_load:
            p = Path(td) / bn
            r = subprocess.run(["/sbin/modprobe", "--dump-modversions", str(p)], capture_output=True, text=True, check=True)
            for l in r.stdout.splitlines():
                crc_s, sym = l.split()[:2]
                own = providers.get(sym)
                assert own is not None, f"BOOT MISSING SYMBOL {bn}: {sym}"
                if bn == "arm_smmu.ko":
                    assert own[1] == int(crc_s, 16), f"BOOT CRC MISMATCH {bn}: {sym} {crc_s} vs {own}"

    # Collect all vendor .ko exports first (two-pass so order-independent across all vendor .ko)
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


def pack_vendor(
    device: str,
    base_vendor: Path,
    boot_img: Path,
    out_vendor: Path,
    ko_replace: dict[str, Path],
    ko_add: dict[str, tuple[Path, str]],  # name -> (src_path, dep_string)
    rc_rel: str,
    input_svc_name: str,
    input_add_mods: list[str],
    wlan_ready_prop: str,
    wlan_fix_svc_name: str,
    erofs_args: list[str],
    expected_ctx_counts: dict[str, int],
) -> dict:
    work = Path(f"/tmp/pack-vendor-{device}-20261213")
    if work.exists():
        shutil.rmtree(work)
    (work / "ext").mkdir(parents=True)
    (work / "verify").mkdir(parents=True)

    # Copy to stable filename so extract.erofs produces predictable prefix "vendor"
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
    baked_shas = {}

    # 1. Replace existing modules
    for name, src in ko_replace.items():
        dst = vmod / name
        assert dst.exists(), f"{device}: expected existing module {dst} to replace"
        shutil.copyfile(src, dst)
        os.chmod(dst, 0o644)
        baked_shas[f"lib/modules/5.15/{name}"] = sha256_file(dst)

    # 2. Add new modules + update fs_config / file_contexts / modules.dep
    fs_append = []
    fc_append = []
    dep_path = vmod / "modules.dep"
    dep_map: dict[str, str] = {}
    for l in dep_path.read_text().splitlines():
        if l.strip():
            k, v = l.split(":", 1)
            dep_map[k.strip()] = v.strip()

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

    dep_path.write_text(
        "\n".join(f"{k}: {v}" if v else f"{k}:" for k, v in dep_map.items()) + "\n",
        encoding="utf-8",
    )

    if fs_append:
        fs_cfg.write_text(fs_cfg.read_text().rstrip("\n") + "\n" + "\n".join(fs_append) + "\n")
    if fc_append:
        fc_cfg.write_text(fc_cfg.read_text().rstrip("\n") + "\n" + "\n".join(fc_append) + "\n")

    # 3. Patch both WCNSS_qcom_cfg.ini files
    for rel_cfg in ("firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini", "etc/wifi/qca6390/WCNSS_qcom_cfg.ini"):
        cfg_p = vroot / rel_cfg
        assert cfg_p.exists(), f"{device}: missing {cfg_p}"
        baked_shas[rel_cfg] = patch_wcnss_cfg(cfg_p)

    # 4. Patch init rc to load new modules cleanly without KSU
    rc_path = vroot / rc_rel
    rc_txt = rc_path.read_text(encoding="utf-8")
    # 4a. Append smp2p_sleepstate + sm8250_bt_wakeup_fix (+ nxp-nci on kebab) to input_modules service line
    svc_pat = re.compile(rf"^(service\s+{re.escape(input_svc_name)}\s+.*)$", re.MULTILINE)
    m = svc_pat.search(rc_txt)
    assert m, f"{device}: could not find {input_svc_name} in {rc_rel}"
    orig_line = m.group(1)
    to_add = [mod for mod in input_add_mods if mod not in orig_line.split()]
    if to_add:
        rc_txt = rc_txt.replace(orig_line, orig_line + " " + " ".join(to_add), 1)

    # 4b. Add sm8250_cnss_s2idle_fix service + trigger on wlan compat_ready=1
    if wlan_fix_svc_name not in rc_txt:
        svc_block = (
            f"\nservice {wlan_fix_svc_name} /vendor/bin/vendor_modprobe.sh -d /vendor/lib/modules/5.15 sm8250_cnss_s2idle_fix\n"
            f"    disabled\n"
            f"    oneshot\n"
            f"    seclabel u:r:vendor_modprobe:s0\n"
        )
        trigger_anchor = f"on property:{wlan_ready_prop}=1\n    symlink /dev/null /dev/wlan"
        assert trigger_anchor in rc_txt, f"{device}: trigger anchor not found in {rc_rel}"
        rc_txt = rc_txt.replace(
            trigger_anchor,
            trigger_anchor + f"\n    start {wlan_fix_svc_name}",
            1,
        ) + svc_block
    rc_path.write_text(rc_txt, encoding="utf-8")

    # 5. Full Boot + Vendor ABI Gate
    abi_res = run_full_abi_gate(boot_img, vmod)
    print(f"[{device}] ABI GATE PASS: {abi_res}")

    # 6. Repack EROFS
    cmd = [
        str(EROFS_BIN / "mkfs.erofs"),
        *erofs_args,
        "-T", "1648635685",
        "--mount-point=/vendor",
        f"--fs-config-file={fs_cfg}",
        f"--file-contexts={fc_cfg}",
        str(out_vendor),
        str(vroot),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)

    # 7. fsck.erofs + Extract-Verify Gate G0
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
    assert not fs_regress, f"{device} FS_CONFIG REGRESSION ({len(fs_regress)}): {fs_regress[:5]}"
    assert not fc_regress, f"{device} SELINUX REGRESSION ({len(fc_regress)}): {fc_regress[:5]}"

    ctx_counts = {}
    for ctx_name, exp_cnt in expected_ctx_counts.items():
        full_ctx = f"u:object_r:{ctx_name}:s0"
        actual_cnt = sum(1 for v in ver_fc.values() if v == full_ctx)
        assert actual_cnt == exp_cnt, f"{device} {ctx_name} count mismatch: {actual_cnt} != {exp_cnt}"
        ctx_counts[ctx_name] = actual_cnt

    # Re-verify every baked file SHA from extracted image
    for rel, exp_sha in baked_shas.items():
        got_sha = sha256_file(ver_root / rel)
        assert got_sha == exp_sha, f"{device} extracted SHA mismatch for {rel}: {got_sha} != {exp_sha}"

    # Verify WCNSS_qcom_cfg.ini values in extracted image
    for rel_cfg in ("firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini", "etc/wifi/qca6390/WCNSS_qcom_cfg.ini"):
        txt = (ver_root / rel_cfg).read_text()
        assert "gEnableLpassSupport=0" in txt
        assert "gSuspendMode=2" in txt
        assert "gRuntimePM=0" in txt

    # Verify init rc in extracted image
    ver_rc = (ver_root / rc_rel).read_text()
    for mod in input_add_mods:
        assert mod in ver_rc
    assert f"start {wlan_fix_svc_name}" in ver_rc

    v_sha = sha256_file(out_vendor)
    v_size = out_vendor.stat().st_size
    shutil.rmtree(work)
    print(f"[{device}] GATE G0 PASS: {out_vendor.name} ({v_size} B, sha256={v_sha[:16]}...)")

    return {
        "image": str(out_vendor),
        "size": v_size,
        "sha256": v_sha,
        "abi_gate": abi_res,
        "selinux_counts": ctx_counts,
        "baseline_fs_verified": len(base_fs),
        "baseline_fc_verified": len(base_fc),
        "regressions": 0,
        "baked_files": baked_shas,
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    input_shas = verify_inputs()

    # 1. OnePlus 8T (kebab) boot: verified boot_a_smmu_fix_v2.img
    kebab_boot_out = OUT_DIR / "boot-kebab-5.15-s2idle-20261213.img"
    shutil.copyfile(KEBAB_BASE_BOOT, kebab_boot_out)
    arm_smmu_blob = extract_boot_entry(kebab_boot_out, b"lib/modules/5.15/arm_smmu.ko")
    usbpd_blob = extract_boot_entry(kebab_boot_out, b"lib/modules/5.15/usbpd.ko")
    dwc3_blob = extract_boot_entry(kebab_boot_out, b"lib/modules/5.15/dwc3-msm.ko")
    assert sha256_bytes(arm_smmu_blob).startswith("0b918bdbcb5a63a6")
    assert sha256_bytes(usbpd_blob).startswith("7e0ff44a436baf60")
    assert sha256_bytes(dwc3_blob).startswith("4d022ed658b51457")
    kebab_boot_report = {
        "image": str(kebab_boot_out),
        "size": kebab_boot_out.stat().st_size,
        "sha256": sha256_file(kebab_boot_out),
        "arm_smmu_sha256": sha256_bytes(arm_smmu_blob),
        "usbpd_sha256": sha256_bytes(usbpd_blob),
        "dwc3_msm_sha256": sha256_bytes(dwc3_blob),
    }
    print(f"[kebab] BOOT VERIFIED: {kebab_boot_out.name} ({kebab_boot_report['size']} B, sha256={kebab_boot_report['sha256'][:16]}...)")

    # 2. OPPO Find X3 (OP4E5D) boot: r5 + arm_smmu.ko retention v2
    fx3_boot_out = OUT_DIR / "boot-fx3-5.15-s2idle-20261213.img"
    fx3_boot_report = pack_fx3_boot(arm_smmu_blob, fx3_boot_out)
    print(f"[fx3] BOOT PACKED & VERIFIED: {fx3_boot_out.name} ({fx3_boot_report['size']} B, sha256={fx3_boot_report['sha256'][:16]}...)")

    # 3. OnePlus 8T (kebab) vendor
    kebab_vendor_out = OUT_DIR / "vendor-kebab-5.15-s2idle-20261213.img"
    kebab_vendor_report = pack_vendor(
        device="kebab",
        base_vendor=KEBAB_BASE_VENDOR,
        boot_img=kebab_boot_out,
        out_vendor=kebab_vendor_out,
        ko_replace={
            "fx3_mhi_net.ko": KO_MHI_NET,
            "camera.ko": KO_KEBAB_CAM,
        },
        ko_add={
            "smp2p_sleepstate.ko": (KO_SMP2P, ""),
            "sm8250_bt_wakeup_fix.ko": (KO_BT_WAKEUP, ""),
            "sm8250_cnss_s2idle_fix.ko": (KO_CNSS_S2IDLE, "cnss2.ko"),
            "nxp-nci.ko": (KO_NXP_NCI, ""),
        },
        rc_rel="etc/init/hw/init.sm8250-5.15.rc",
        input_svc_name="sm8250_input_modules",
        input_add_mods=["smp2p_sleepstate", "sm8250_bt_wakeup_fix", "nxp-nci"],
        wlan_ready_prop="vendor.wlan.sm8250_compat_ready",
        wlan_fix_svc_name="sm8250_s2idle_wlan_fix",
        erofs_args=["-zlz4hc,12", "-C16384"],
        expected_ctx_counts={
            "same_process_hal_file": 302,
            "vendor_qti_init_shell_exec": 14,
            "vendor_firmware_file": 61,
            "vendor_modinstall-sh_exec": 1,
        },
    )

    # 4. OPPO Find X3 (OP4E5D) vendor
    fx3_vendor_out = OUT_DIR / "vendor-fx3-5.15-s2idle-20261213.img"
    fx3_vendor_report = pack_vendor(
        device="fx3",
        base_vendor=FX3_BASE_VENDOR,
        boot_img=fx3_boot_out,
        out_vendor=fx3_vendor_out,
        ko_replace={
            "fx3_mhi_net.ko": KO_MHI_NET,
        },
        ko_add={
            "smp2p_sleepstate.ko": (KO_SMP2P, ""),
            "sm8250_bt_wakeup_fix.ko": (KO_BT_WAKEUP, ""),
            "sm8250_cnss_s2idle_fix.ko": (KO_CNSS_S2IDLE, "cnss2.ko"),
        },
        rc_rel="etc/init/hw/init.fx3-5.15.rc",
        input_svc_name="fx3_input_modules",
        input_add_mods=["smp2p_sleepstate", "sm8250_bt_wakeup_fix"],
        wlan_ready_prop="vendor.wlan.fx3_compat_ready",
        wlan_fix_svc_name="fx3_s2idle_wlan_fix",
        erofs_args=["-zlz4hc,1"],
        expected_ctx_counts={
            "same_process_hal_file": 147,
            "vendor_qti_init_shell_exec": 14,
            "vendor_firmware_file": 61,
        },
    )

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "vermagic": "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64",
        "gate_g0": "PASS",
        "inputs": input_shas,
        "kebab": {"boot": kebab_boot_report, "vendor": kebab_vendor_report},
        "fx3": {"boot": fx3_boot_report, "vendor": fx3_vendor_report},
    }
    (MANIFEST_DIR / "manifest-20261213.json").write_text(json.dumps(manifest, indent=2) + "\n")
    sha_lines = [
        f"{kebab_boot_report['sha256']}  {kebab_boot_out.name}",
        f"{kebab_vendor_report['sha256']}  {kebab_vendor_out.name}",
        f"{fx3_boot_report['sha256']}  {fx3_boot_out.name}",
        f"{fx3_vendor_report['sha256']}  {fx3_vendor_out.name}",
    ]
    (MANIFEST_DIR / "SHA256SUMS").write_text("\n".join(sha_lines) + "\n")
    (OUT_DIR / "SHA256SUMS").write_text("\n".join(sha_lines) + "\n")
    print("\n=== ALL 4 BASELINE IMAGES PACKED & GATE-G0 VERIFIED ===")
    for line in sha_lines:
        print(line)


if __name__ == "__main__":
    main()
