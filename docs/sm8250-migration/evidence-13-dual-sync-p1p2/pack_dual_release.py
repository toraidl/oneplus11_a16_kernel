#!/usr/bin/env python3
"""Unified SM8250 5.15.197 dual-device (Find X3 + OnePlus 8T) release packer for HEAD a363634d2.

Produces and strictly verifies:
  1. Find X3 boot:   boot-findx3-5.15.197-a363634d2-drv-ksulkm.img
     - Migrated DTB via tools/sm8250/dt_migrate.py --board findx3 --enable-psci-cpuidle
       (QCA6390 RC0 DRV, mmcx-supply, aggre2_noc, unbound sync_state cleanup, s6e3hc3 HBM)
     - Updated ramdisk boot modules: mhi.ko (M3_FAST), icc-rpmh.ko (be4809bd7 sync_state)
     - Preserves KSU LKM v3.3.2, oppo_419 boot modules, bootconfig footer, boot v2 roundtrip.
  2. Find X3 vendor: vendor-findx3-5.15.197-a363634d2-drv-p1p2.img
     - Base: out/release-20261218-qrtr-hello/vendor-findx3-5.15.197-qrtr-hello-20261218.img
     - Syncs DRV/s2idle stack: pci_msm_drv.ko (drv_disable_l1ss=Y), cnss2.ko, qca_cld3_wlan.ko (5.2.1.62O),
       sm8250_mhi_pci.ko (+ mhi_pci_generic.ko), sm8250_pdc_wakeup.ko, sm8250_sleep_stats.ko
     - Adds 7 Phase 1/2 telemetry modules: horae_shell_temp.ko, oplus_bsp_mm_osvelte.ko,
       oplus_bsp_midas.ko, oplus_procs_load.ko, oplus_freqqos_monitor.ko,
       oplus_bsp_task_cpustats.ko, oplus_nfc.ko
     - Updates modules.dep, fs_config, file_contexts, and etc/init/hw/init.fx3-5.15.rc@a363634d2.
  3. Kebab (8T) vendor: vendor-kebab-5.15.197-a363634d2-drv-p1p2.img
     - Paired boot: out/release-20261217-icc-syncstate-fix/boot-kebab-5.15.197-icc-syncstate-fix-sm8250-ksulkm-drv.img (already at latest DRV+sync_state+M3_FAST baseline)
     - Base: out/release-20261218-kebab-qrtr-hello/vendor-kebab-5.15.197-qrtr-hello-l1ss-default-20261218.img
     - Adds 7 Phase 1/2 telemetry modules + updates sm8250_pdc_wakeup.ko / sm8250_sleep_stats.ko / rq_stats.ko
     - Updates modules.dep, fs_config, file_contexts, and etc/init/hw/init.sm8250-5.15.rc@a363634d2.

Gates:
  - llvm-strip --strip-debug on every newly baked .ko (0 debug sections, symtab preserved)
  - Full boot + vendor evaluate_abi_closure() against out/core/vmlinux.symvers (0 missing, 0 CRC mismatches)
  - Boot v2 roundtrip + bootconfig footer validation
  - fsck.erofs + full EROFS re-extraction verification of file hashes, fs_config, and file_contexts.
"""
import gzip
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

sys.path.insert(0, "/home/bruce/kernel_sm8250_5.15/tools/sm8250")
from boot_v2 import _parse_boot_v2, build_boot_v2, verify_boot_v2_roundtrip
from elf_abi import (
    evaluate_abi_closure,
    load_vendor_module_dir,
    load_vmlinux_symvers,
    parse_elf64_ko,
    strip_ko_debug,
)
from pack_boot import build_cpio_record, decompress_ramdisk, parse_cpio, verify_bootconfig_footer

REPO = pathlib.Path("/home/bruce/kernel_sm8250_5.15")
KDIR = REPO / "out/core"
CORE_ID = "16a04db141eae2e9cb57993b58565541f7f374ef780b1d8d641b8d25470ebe09"
MOD_ROOT = KDIR / "oplus-modules-a363634d2"

LLVM_STRIP = pathlib.Path(
    "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-strip"
)
DTC = KDIR / "scripts/dtc/dtc"
FDTOV = KDIR / "scripts/dtc/fdtoverlay"
EROFS_BIN = pathlib.Path("/home/bruce/coloros_port/bin/Linux/x86_64")
FSCK_EROFS = pathlib.Path("/home/bruce/coloros_port/otatools/bin/fsck.erofs")

OUT_DIR = REPO / "out/release-20261218-a363634d2"

# Shared verified artifacts
ICC_RPMH_RAW = KDIR.parent / f"icc-syncstate-fix/{CORE_ID}/kebab/artifacts/icc-rpmh.ko"
PCI_MSM_STRIPPED = KDIR / "qcom-modules-pci-l1ss-default/artifacts/pci_msm_drv.stripped.ko"
WLAN_STRIPPED = REPO / "out/wlan-verify/qca_cld3_wlan.ko"

FX3_BASE_BOOT = REPO / "out/release-20261218-qrtr-ipcr/device-boot-prefix-b7f4bc46.img"
FX3_BASE_VENDOR = REPO / "out/release-20261218-qrtr-hello/vendor-findx3-5.15.197-qrtr-hello-20261218.img"
FX3_STOCK_SUMMARY = REPO / "out/release-20261216-16558303b/stock/findx3/stock-summary.json"
FX3_INIT_RC = REPO / "boards/findx3/vendor/etc/init/hw/init.fx3-5.15.rc"

KEBAB_PAIRED_BOOT = REPO / "out/release-20261217-icc-syncstate-fix/boot-kebab-5.15.197-icc-syncstate-fix-sm8250-ksulkm-drv.img"
KEBAB_BASE_VENDOR = REPO / "out/release-20261218-kebab-qrtr-hello/vendor-kebab-5.15.197-qrtr-hello-l1ss-default-20261218.img"
KEBAB_INIT_RC = REPO / "boards/kebab/vendor/etc/init/hw/init.sm8250-5.15.rc"


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def strip_ko(raw_path: pathlib.Path) -> bytes:
    return strip_ko_debug(str(LLVM_STRIP), raw_path.read_bytes(), raw_path.name, {})


def escape_fc_path(rel: str) -> str:
    # Match extract.erofs file_contexts escaping for dots and pluses
    return rel.replace(".", r"\.").replace("+", r"\+")


def parse_fs(path: pathlib.Path, prefix: str) -> dict:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.split()
        key = parts[0]
        if key.startswith(prefix):
            key = key[len(prefix):] or "/"
        out[key] = tuple(parts[1:])
    return out


def parse_fc(path: pathlib.Path, prefix: str) -> dict:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.split()
        key = parts[0]
        if key.startswith(prefix):
            key = key[len(prefix):] or "/"
        out[key] = parts[1]
    return out


def tree_hashes(root: pathlib.Path) -> dict:
    out = {}
    for p in sorted(root.rglob("*")):
        rel = str(p.relative_to(root))
        if p.is_symlink():
            out[rel] = "L:" + os.readlink(p)
        elif p.is_file():
            out[rel] = sha256_file(p)
        else:
            out[rel] = "D"
    return out


def extract_boot_elfs(boot_path: pathlib.Path) -> dict:
    b = _parse_boot_v2(boot_path.read_bytes(), tolerate_legacy_id_mismatch=True)
    cpio, _ = decompress_ramdisk(b.ramdisk)
    entries = parse_cpio(cpio)
    mod_prefix = b"lib/modules/5.15/"
    elfs = {}
    for ename, _ef, edata in entries:
        if ename.startswith(mod_prefix) and ename.endswith(b".ko"):
            elfs[ename[len(mod_prefix):].decode()] = parse_elf64_ko(edata)
    return elfs


def pack_findx3_boot(work: pathlib.Path) -> tuple[pathlib.Path, dict]:
    print("=== [1/3] Packing Find X3 Boot (DRV DTB + mhi M3_FAST + icc-rpmh) ===")
    dt_dir = work / "fx3_dt"
    dt_dir.mkdir(parents=True)
    out_dtb = dt_dir / "dtb.migrated.dtb"
    dt_report = dt_dir / "dt_report.json"

    subprocess.run(
        [
            sys.executable,
            str(REPO / "tools/sm8250/dt_migrate.py"),
            "--board", "findx3",
            "--stock-summary", str(FX3_STOCK_SUMMARY),
            "--out-dtb", str(out_dtb),
            "--report", str(dt_report),
            "--dtc", str(DTC),
            "--fdtoverlay", str(FDTOV),
            "--enable-psci-cpuidle",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    dt_meta = json.loads(dt_report.read_text())
    assert dt_meta["fdtoverlay_check"] == "PASS"
    assert dt_meta["unbound_sync_state_merged_check"] == "PASS"

    base_bytes = FX3_BASE_BOOT.read_bytes()
    b = _parse_boot_v2(base_bytes, tolerate_legacy_id_mismatch=True)
    cpio_bytes, footer = decompress_ramdisk(b.ramdisk)
    assert footer, "expected bootconfig footer in Find X3 ramdisk"
    verify_bootconfig_footer(footer)

    entries = parse_cpio(cpio_bytes)

    mhi_raw = MOD_ROOT / f"netstack_base/{CORE_ID}/findx3/artifacts/mhi.ko"
    assert mhi_raw.is_file(), f"missing {mhi_raw}"
    assert ICC_RPMH_RAW.is_file(), f"missing {ICC_RPMH_RAW}"

    replacements = {
        b"lib/modules/5.15/mhi.ko": strip_ko(mhi_raw),
        b"lib/modules/5.15/icc-rpmh.ko": strip_ko(ICC_RPMH_RAW),
    }

    rebuilt = bytearray()
    replaced_names = []
    for name, fields, data in entries:
        if name in replacements:
            new_data = replacements[name]
            new_fields = list(fields)
            new_fields[6] = len(new_data)
            rebuilt.extend(build_cpio_record(name, new_fields, new_data))
            replaced_names.append(name.decode())
        else:
            rebuilt.extend(build_cpio_record(name, fields, data))
    assert set(replaced_names) == {k.decode() for k in replacements}, f"replaced={replaced_names}"

    # Re-append TRAILER!!!
    rebuilt.extend(build_cpio_record(b"TRAILER!!!", [0] * 13, b""))
    gz_ramdisk = gzip.compress(bytes(rebuilt), compresslevel=6, mtime=0) + footer

    new_dtb_bytes = out_dtb.read_bytes()
    packed = build_boot_v2(
        base_bytes,
        kernel=b.kernel,
        ramdisk=gz_ramdisk,
        second=b.second,
        recovery_dtbo=b.recovery_dtbo,
        dtb=new_dtb_bytes,
        cmdline=b.cmdline,
    )
    verify_boot_v2_roundtrip(
        packed,
        kernel=b.kernel,
        ramdisk=gz_ramdisk,
        second=b.second,
        recovery_dtbo=b.recovery_dtbo,
        dtb=new_dtb_bytes,
        cmdline=b.cmdline,
    )

    out_boot = OUT_DIR / "boot-findx3-5.15.197-a363634d2-drv-ksulkm.img"
    out_boot.write_bytes(packed)

    # Verify boot elfs
    boot_elfs = extract_boot_elfs(out_boot)
    for k in ("mhi.ko", "icc-rpmh.ko"):
        assert not boot_elfs[k]["debug_sections"], f"{k} still has debug sections"
        assert boot_elfs[k]["has_symtab"], f"{k} missing symtab"

    info = {
        "image": str(out_boot),
        "size": out_boot.stat().st_size,
        "sha256": sha256_file(out_boot),
        "base_boot": str(FX3_BASE_BOOT),
        "base_boot_sha256": sha256_file(FX3_BASE_BOOT),
        "dtb_size": len(new_dtb_bytes),
        "dtb_sha256": sha256_bytes(new_dtb_bytes),
        "boot_modules": len(boot_elfs),
        "replaced_modules": {
            "mhi.ko": sha256_bytes(replacements[b"lib/modules/5.15/mhi.ko"]),
            "icc-rpmh.ko": sha256_bytes(replacements[b"lib/modules/5.15/icc-rpmh.ko"]),
        },
        "dt_gates": {
            "fdtoverlay_check": dt_meta["fdtoverlay_check"],
            "unbound_sync_state_merged_check": dt_meta["unbound_sync_state_merged_check"],
            "psci_cpuidle": dt_meta["psci_cpuidle"]["enabled"],
        },
    }
    print(f"  -> {out_boot.name} ({info['size']} B, sha256={info['sha256'][:16]}..., kos={len(boot_elfs)})")
    return out_boot, info


def pack_vendor(
    *,
    board: str,
    base_vendor: pathlib.Path,
    paired_boot: pathlib.Path,
    out_vendor: pathlib.Path,
    init_rc_rel: str,
    init_rc_src: pathlib.Path,
    replace_kos: dict[str, bytes],
    add_kos: dict[str, bytes],
    dep_additions: dict[str, list[str]],
    erofs_comp: str,
    work: pathlib.Path,
) -> dict:
    print(f"=== Packing {board} Vendor ({out_vendor.name}) ===")
    vwork = work / f"vendor_{board}"
    (vwork / "vext").mkdir(parents=True)
    (vwork / "vver").mkdir(parents=True)

    vin = vwork / "vendor_in.img"
    shutil.copyfile(base_vendor, vin)
    subprocess.run(
        [str(EROFS_BIN / "extract.erofs"), "-x", "-i", str(vin), "-o", str(vwork / "vext"), "-T0"],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    vroot = vwork / "vext/vendor_in"
    fs_cfg = vwork / "vext/config/vendor_in_fs_config"
    fc_cfg = vwork / "vext/config/vendor_in_file_contexts"

    base_tree = tree_hashes(vroot)
    orig_fs = parse_fs(fs_cfg, "vendor_in")
    orig_fc = parse_fc(fc_cfg, "/vendor_in")

    vmod = vroot / "lib/modules/5.15"
    baked = {}

    # 1. Replace existing .ko files
    for ko_name, ko_bytes in sorted(replace_kos.items()):
        rel = f"lib/modules/5.15/{ko_name}"
        dst = vroot / rel
        assert dst.is_file(), f"expected existing module in base {board} vendor: {rel}"
        dst.write_bytes(ko_bytes)
        os.chmod(dst, 0o644)
        baked[rel] = sha256_bytes(ko_bytes)

    # 2. Add new .ko files
    added_rels = []
    for ko_name, ko_bytes in sorted(add_kos.items()):
        rel = f"lib/modules/5.15/{ko_name}"
        dst = vroot / rel
        assert not dst.exists(), f"module already exists in base {board} vendor (put in replace_kos): {rel}"
        dst.write_bytes(ko_bytes)
        os.chmod(dst, 0o644)
        baked[rel] = sha256_bytes(ko_bytes)
        added_rels.append(rel)

    # 3. Update init rc
    rc_dst = vroot / init_rc_rel
    assert rc_dst.is_file(), f"missing init rc in base {board} vendor: {init_rc_rel}"
    shutil.copyfile(init_rc_src, rc_dst)
    os.chmod(rc_dst, 0o644)
    baked[init_rc_rel] = sha256_file(rc_dst)

    # 4. Update modules.dep
    dep_path = vmod / "modules.dep"
    dep_lines = [l for l in dep_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    existing_dep_keys = {l.split(":", 1)[0].strip() for l in dep_lines}
    for ko_name, deps in dep_additions.items():
        if ko_name not in existing_dep_keys:
            dep_str = (" " + " ".join(deps)) if deps else ""
            dep_lines.append(f"{ko_name}:{dep_str}")
    dep_path.write_text("\n".join(dep_lines) + "\n", encoding="utf-8")
    os.chmod(dep_path, 0o644)
    baked["lib/modules/5.15/modules.dep"] = sha256_file(dep_path)

    # 5. Full Boot + Vendor ELF ABI Closure Gate
    boot_elfs = extract_boot_elfs(paired_boot)
    vendor_raw = load_vendor_module_dir(vmod)
    vendor_elfs = {}
    touched_kos = set(replace_kos) | set(add_kos)
    for k, v in vendor_raw.items():
        info = parse_elf64_ko(v)
        if k in touched_kos:
            assert not info["debug_sections"], f"{board}: {k} still has debug sections"
        assert info["has_symtab"], f"{board}: {k} missing symtab"
        vendor_elfs[k] = info

    vmlinux_crcs = load_vmlinux_symvers(KDIR / "vmlinux.symvers")
    abi = evaluate_abi_closure(vmlinux_crcs, boot_elfs, vendor_elfs, allowed_mismatches=set())
    assert abi["ok"] and not abi["missing"] and not abi["crc_mismatches"], f"{board} ABI FAIL: {abi}"

    # 6. Normalize & append fs_config and file_contexts for added files
    fs_lines = [
        ("vendor" + l[len("vendor_in"):] if l.startswith("vendor_in") else l)
        for l in fs_cfg.read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    fc_lines = [
        ("/vendor" + l[len("/vendor_in"):] if l.startswith("/vendor_in") else l)
        for l in fc_cfg.read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    for rel in added_rels:
        fs_lines.append(f"vendor/{rel} 0 0 0644")
        fc_lines.append(f"/vendor/{escape_fc_path(rel)} u:object_r:vendor_file:s0")

    fs_norm = vwork / "vendor_fs_config"
    fc_norm = vwork / "vendor_file_contexts"
    fs_norm.write_text("\n".join(fs_lines) + "\n", encoding="utf-8")
    fc_norm.write_text("\n".join(fc_lines) + "\n", encoding="utf-8")

    # 7. Pack EROFS & fsck.erofs
    if out_vendor.exists():
        out_vendor.unlink()
    mkfs_cmd = [
        str(EROFS_BIN / "mkfs.erofs"),
        f"-z{erofs_comp}",
    ]
    if erofs_comp == "lz4hc,12":
        mkfs_cmd.append("-C16384")
    mkfs_cmd.extend([
        "-T", "1648635685",
        "--mount-point=/vendor",
        f"--fs-config-file={fs_norm}",
        f"--file-contexts={fc_norm}",
        str(out_vendor),
        str(vroot),
    ])
    subprocess.run(mkfs_cmd, check=True, stdout=subprocess.DEVNULL)
    subprocess.run([str(FSCK_EROFS), str(out_vendor)], check=True, stdout=subprocess.DEVNULL)

    # 8. Round-trip extract & verify zero regressions
    vver_in = vwork / "vver_in.img"
    shutil.copyfile(out_vendor, vver_in)
    subprocess.run(
        [str(EROFS_BIN / "extract.erofs"), "-x", "-i", str(vver_in), "-o", str(vwork / "vver"), "-T0"],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    ver_root = vwork / "vver/vver_in"
    ver_tree = tree_hashes(ver_root)
    ver_fs = parse_fs(vwork / "vver/config/vver_in_fs_config", "vver_in")
    ver_fc = parse_fc(vwork / "vver/config/vver_in_file_contexts", "/vver_in")

    expected_added = set(added_rels)
    actual_added = set(ver_tree) - set(base_tree)
    actual_removed = set(base_tree) - set(ver_tree)
    assert actual_added == expected_added, f"added mismatch: {actual_added ^ expected_added}"
    assert not actual_removed, f"unexpected removals: {actual_removed}"

    changed = sorted(k for k in base_tree if base_tree[k] != ver_tree[k])
    expected_changed = set(baked) - expected_added
    assert set(changed) <= expected_changed, f"unexpected changes: {set(changed) - expected_changed}"
    for rel, exp_sha in baked.items():
        assert ver_tree[rel] == exp_sha, f"baked hash mismatch: {rel}"

    # Verify existing fs_config & file_contexts unchanged, and added entries exact
    for k, v in orig_fs.items():
        assert ver_fs.get(k) == v, f"fs_config drifted at {k}: {orig_fs[k]} -> {ver_fs.get(k)}"
    for k, v in orig_fc.items():
        assert ver_fc.get(k) == v, f"file_contexts drifted at {k}: {orig_fc[k]} -> {ver_fc.get(k)}"
    for rel in added_rels:
        assert ver_fs.get(f"/{rel}") == ("0", "0", "0644"), f"bad fs_config for {rel}: {ver_fs.get('/' + rel)}"
        assert ver_fc.get(f"/{escape_fc_path(rel)}") == "u:object_r:vendor_file:s0", (
            f"bad fc for {rel}: {ver_fc.get('/' + escape_fc_path(rel))}"
        )

    report = {
        "image": str(out_vendor),
        "size": out_vendor.stat().st_size,
        "sha256": sha256_file(out_vendor),
        "base_vendor": str(base_vendor),
        "base_vendor_sha256": sha256_file(base_vendor),
        "paired_boot": str(paired_boot),
        "paired_boot_sha256": sha256_file(paired_boot),
        "boot_modules": len(boot_elfs),
        "vendor_modules": len(vendor_elfs),
        "total_modules": len(boot_elfs) + len(vendor_elfs),
        "abi_closure": {"ok": True, "missing": 0, "crc_mismatches": 0},
        "added_paths": sorted(actual_added),
        "changed_paths": changed,
        "baked": baked,
        "fs_regressions": 0,
        "fc_regressions": 0,
    }
    print(
        f"  -> {out_vendor.name} ({report['size']} B, sha256={report['sha256'][:16]}..., "
        f"boot={len(boot_elfs)} + vendor={len(vendor_elfs)}, added={len(actual_added)}, changed={len(changed)})"
    )
    return report


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path("/tmp/pack_dual_a363634d2")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    source_head = subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip()

    # 1. Pack Find X3 boot
    fx3_boot_path, fx3_boot_info = pack_findx3_boot(work)

    # Shared Phase 1/2 7 modules + dep map
    p1p2_deps = {
        "oplus_nfc.ko": ["oplus_project.ko"],
        "horae_shell_temp.ko": [],
        "oplus_bsp_mm_osvelte.ko": [],
        "oplus_bsp_midas.ko": [],
        "oplus_procs_load.ko": [],
        "oplus_freqqos_monitor.ko": [],
        "oplus_bsp_task_cpustats.ko": [],
    }

    def load_p1p2(board: str) -> dict[str, bytes]:
        def_dir = MOD_ROOT / f"default/{CORE_ID}/{board}/artifacts"
        ext_dir = MOD_ROOT / f"extra/{CORE_ID}/{board}/artifacts"
        return {
            "horae_shell_temp.ko": strip_ko(def_dir / "horae_shell_temp.ko"),
            "oplus_bsp_mm_osvelte.ko": strip_ko(def_dir / "oplus_bsp_mm_osvelte.ko"),
            "oplus_bsp_midas.ko": strip_ko(def_dir / "oplus_bsp_midas.ko"),
            "oplus_procs_load.ko": strip_ko(def_dir / "oplus_procs_load.ko"),
            "oplus_freqqos_monitor.ko": strip_ko(def_dir / "oplus_freqqos_monitor.ko"),
            "oplus_bsp_task_cpustats.ko": strip_ko(def_dir / "oplus_bsp_task_cpustats.ko"),
            "oplus_nfc.ko": strip_ko(ext_dir / "oplus_nfc.ko"),
        }

    # 2. Pack Find X3 vendor (sync DRV/s2idle stack + Phase 1/2 7 modules)
    fx3_def = MOD_ROOT / f"default/{CORE_ID}/findx3/artifacts"
    fx3_ext = MOD_ROOT / f"extra/{CORE_ID}/findx3/artifacts"
    fx3_net_base = MOD_ROOT / f"netstack_base/{CORE_ID}/findx3/artifacts"
    fx3_net_cnss = MOD_ROOT / f"netstack_cnss2/{CORE_ID}/findx3/artifacts"

    fx3_mhi_pci = strip_ko(fx3_net_base / "sm8250_mhi_pci.ko")
    fx3_replace = {
        "pci_msm_drv.ko": PCI_MSM_STRIPPED.read_bytes(),
        "cnss2.ko": strip_ko(fx3_net_cnss / "cnss2.ko"),
        "qca_cld3_wlan.ko": WLAN_STRIPPED.read_bytes(),
        "sm8250_mhi_pci.ko": fx3_mhi_pci,
        "mhi_pci_generic.ko": fx3_mhi_pci,
        "rq_stats.ko": strip_ko(fx3_def / "rq_stats.ko"),
    }
    fx3_add = {
        **load_p1p2("findx3"),
        "sm8250_pdc_wakeup.ko": strip_ko(fx3_def / "sm8250_pdc_wakeup.ko"),
        "sm8250_sleep_stats.ko": strip_ko(fx3_ext / "sm8250_sleep_stats.ko"),
    }
    fx3_deps = {
        **p1p2_deps,
        "sm8250_pdc_wakeup.ko": [],
        "sm8250_sleep_stats.ko": [],
    }
    fx3_vendor_path = OUT_DIR / "vendor-findx3-5.15.197-a363634d2-drv-p1p2.img"
    fx3_vendor_info = pack_vendor(
        board="findx3",
        base_vendor=FX3_BASE_VENDOR,
        paired_boot=fx3_boot_path,
        out_vendor=fx3_vendor_path,
        init_rc_rel="etc/init/hw/init.fx3-5.15.rc",
        init_rc_src=FX3_INIT_RC,
        replace_kos=fx3_replace,
        add_kos=fx3_add,
        dep_additions=fx3_deps,
        erofs_comp="lz4hc,1",
        work=work,
    )

    # 3. Pack Kebab (8T) vendor (Phase 1/2 7 modules + fresh pdc_wakeup/sleep_stats/rq_stats + init rc)
    k8_def = MOD_ROOT / f"default/{CORE_ID}/kebab/artifacts"
    k8_ext = MOD_ROOT / f"extra/{CORE_ID}/kebab/artifacts"
    k8_replace = {
        "sm8250_pdc_wakeup.ko": strip_ko(k8_def / "sm8250_pdc_wakeup.ko"),
        "sm8250_sleep_stats.ko": strip_ko(k8_ext / "sm8250_sleep_stats.ko"),
        "rq_stats.ko": strip_ko(k8_def / "rq_stats.ko"),
    }
    k8_add = load_p1p2("kebab")
    k8_vendor_path = OUT_DIR / "vendor-kebab-5.15.197-a363634d2-drv-p1p2.img"
    k8_vendor_info = pack_vendor(
        board="kebab",
        base_vendor=KEBAB_BASE_VENDOR,
        paired_boot=KEBAB_PAIRED_BOOT,
        out_vendor=k8_vendor_path,
        init_rc_rel="etc/init/hw/init.sm8250-5.15.rc",
        init_rc_src=KEBAB_INIT_RC,
        replace_kos=k8_replace,
        add_kos=k8_add,
        dep_additions=p1p2_deps,
        erofs_comp="lz4hc,12",
        work=work,
    )

    shutil.rmtree(work)

    manifest = {
        "status": "ALL_PASS",
        "source_head": source_head,
        "kernel_release": "5.15.197-o-g8d7cf4db3a07",
        "findx3": {
            "boot": fx3_boot_info,
            "vendor": fx3_vendor_info,
        },
        "kebab": {
            "boot": {
                "image": str(KEBAB_PAIRED_BOOT),
                "size": KEBAB_PAIRED_BOOT.stat().st_size,
                "sha256": sha256_file(KEBAB_PAIRED_BOOT),
                "unchanged": True,
            },
            "vendor": k8_vendor_info,
        },
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("\n=== ALL_DUAL_RELEASE_GATES_PASS ===")
    print(f"Manifest: {OUT_DIR / 'manifest.json'}")


if __name__ == "__main__":
    main()
