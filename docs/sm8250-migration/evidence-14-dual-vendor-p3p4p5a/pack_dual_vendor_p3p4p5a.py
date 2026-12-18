#!/usr/bin/env python3
"""Unified SM8250 5.15.197 dual-device (Find X3 + OnePlus 8T) vendor packer for HEAD 72159871a.

Solidifies Phase 3 + Phase 4 + Phase 5A (11 new Oplus scheduling/game/sync modules)
on top of the verified 2026-12-18 a363634d2 DRV + Phase 1/2 vendor baseline:
  - Phase 3 (with 6 review hardening commits):
      oplus_bsp_sched_assist.ko (incl. qos_wake_up_new_task_callback export)
      oplus_schedinfo.ko
      oplus_bsp_task_load.ko
  - Phase 4:
      oplus_bsp_frame_boost.ko
      ua_cpu_ioctl.ko
      task_overload.ko
      game_opt.ko
  - Phase 5A:
      oplus_binder_strategy.ko
      oplus_locking_strategy.ko
      oplus_bsp_task_sched.ko
      oplus_bsp_qos_sched.ko

Boot partitions on both devices are unchanged (already synced to DRV + sync_state + M3_FAST).

Gates:
  - llvm-strip --strip-debug on every newly baked .ko (0 debug sections, symtab preserved)
  - Auto-computed & cross-checked vendor modules.dep (direct + transitive vendor deps)
  - Full boot + vendor evaluate_abi_closure() against out/core/vmlinux.symvers (0 missing, 0 CRC mismatches)
  - fsck.erofs + full EROFS re-extraction verification of file hashes, fs_config, and file_contexts.
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys

sys.path.insert(0, "/home/bruce/kernel_sm8250_5.15/tools/sm8250")
from boot_v2 import _parse_boot_v2
from elf_abi import (
    evaluate_abi_closure,
    load_vendor_module_dir,
    load_vmlinux_symvers,
    parse_elf64_ko,
    strip_ko_debug,
)
from pack_boot import decompress_ramdisk, parse_cpio

REPO = pathlib.Path("/home/bruce/kernel_sm8250_5.15")
KDIR = REPO / "out/core"
CORE_ID = "16a04db141eae2e9cb57993b58565541f7f374ef780b1d8d641b8d25470ebe09"
MOD_ROOT = KDIR / "oplus-modules-72159871a/default"

LLVM_STRIP = pathlib.Path(
    "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-strip"
)
EROFS_BIN = pathlib.Path("/home/bruce/coloros_port/bin/Linux/x86_64")
FSCK_EROFS = pathlib.Path("/home/bruce/coloros_port/otatools/bin/fsck.erofs")

OUT_DIR = REPO / "out/release-20261218-72159871a"

FX3_PAIRED_BOOT = REPO / "out/release-20261218-a363634d2/boot-findx3-5.15.197-a363634d2-drv-ksulkm.img"
FX3_BASE_VENDOR = REPO / "out/release-20261218-a363634d2/vendor-findx3-5.15.197-a363634d2-drv-p1p2.img"
FX3_INIT_RC = REPO / "boards/findx3/vendor/etc/init/hw/init.fx3-5.15.rc"

KEBAB_PAIRED_BOOT = REPO / "out/release-20261217-icc-syncstate-fix/boot-kebab-5.15.197-icc-syncstate-fix-sm8250-ksulkm-drv.img"
KEBAB_BASE_VENDOR = REPO / "out/release-20261218-a363634d2/vendor-kebab-5.15.197-a363634d2-drv-p1p2.img"
KEBAB_INIT_RC = REPO / "boards/kebab/vendor/etc/init/hw/init.sm8250-5.15.rc"

NEW_P3P4P5A_KOS = [
    "oplus_bsp_sched_assist.ko",
    "oplus_schedinfo.ko",
    "oplus_bsp_task_load.ko",
    "oplus_bsp_frame_boost.ko",
    "ua_cpu_ioctl.ko",
    "task_overload.ko",
    "game_opt.ko",
    "oplus_binder_strategy.ko",
    "oplus_locking_strategy.ko",
    "oplus_bsp_task_sched.ko",
    "oplus_bsp_qos_sched.ko",
]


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


def compute_vendor_deps(
    target_kos: list[str],
    vmlinux_crcs: dict[str, int],
    boot_elfs: dict[str, dict],
    vendor_elfs: dict[str, dict],
) -> dict[str, list[str]]:
    """Compute depmod-style vendor dependency list (direct + transitive) from ELF symbols."""
    boot_exports: set[str] = set()
    for info in boot_elfs.values():
        boot_exports.update(info["exports"])

    vendor_sym_owner: dict[str, str] = {}
    for k, info in sorted(vendor_elfs.items()):
        for sym in info["exports"]:
            vendor_sym_owner[sym] = k

    direct: dict[str, list[str]] = {}
    for k, info in vendor_elfs.items():
        deps = set()
        for sym in info["versions"]:
            if sym in vmlinux_crcs or sym in boot_exports:
                continue
            owner = vendor_sym_owner.get(sym)
            if owner and owner != k:
                deps.add(owner)
        direct[k] = sorted(deps)

    # Transitive deps in depmod order (direct deps first, then deeper deps)
    out: dict[str, list[str]] = {}
    for k in target_kos:
        ordered: list[str] = []
        seen: set[str] = set()
        queue = list(direct.get(k, []))
        while queue:
            cur = queue.pop(0)
            if cur in seen:
                continue
            seen.add(cur)
            ordered.append(cur)
            for nxt in direct.get(cur, []):
                if nxt not in seen:
                    queue.append(nxt)
        out[k] = ordered
    return out


def pack_vendor(
    *,
    board: str,
    base_vendor: pathlib.Path,
    paired_boot: pathlib.Path,
    out_vendor: pathlib.Path,
    init_rc_rel: str,
    init_rc_src: pathlib.Path,
    add_kos: dict[str, bytes],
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

    # 1. Add 11 new Phase 3/4/5A .ko files
    added_rels = []
    for ko_name, ko_bytes in sorted(add_kos.items()):
        rel = f"lib/modules/5.15/{ko_name}"
        dst = vroot / rel
        assert not dst.exists(), f"module already exists in base {board} vendor: {rel}"
        dst.write_bytes(ko_bytes)
        os.chmod(dst, 0o644)
        baked[rel] = sha256_bytes(ko_bytes)
        added_rels.append(rel)

    # 2. Update init rc
    rc_dst = vroot / init_rc_rel
    assert rc_dst.is_file(), f"missing init rc in base {board} vendor: {init_rc_rel}"
    shutil.copyfile(init_rc_src, rc_dst)
    os.chmod(rc_dst, 0o644)
    baked[init_rc_rel] = sha256_file(rc_dst)

    # 3. Full Boot + Vendor ELF ABI Closure Gate
    boot_elfs = extract_boot_elfs(paired_boot)
    vendor_raw = load_vendor_module_dir(vmod)
    vendor_elfs = {}
    touched_kos = set(add_kos)
    for k, v in vendor_raw.items():
        info = parse_elf64_ko(v)
        if k in touched_kos:
            assert not info["debug_sections"], f"{board}: {k} still has debug sections"
        assert info["has_symtab"], f"{board}: {k} missing symtab"
        vendor_elfs[k] = info

    vmlinux_crcs = load_vmlinux_symvers(KDIR / "vmlinux.symvers")
    abi = evaluate_abi_closure(vmlinux_crcs, boot_elfs, vendor_elfs, allowed_mismatches=set())
    assert abi["ok"] and not abi["missing"] and not abi["crc_mismatches"], f"{board} ABI FAIL: {abi}"

    # 4. Auto-compute exact modules.dep entries for added modules & append
    dep_additions = compute_vendor_deps(NEW_P3P4P5A_KOS, vmlinux_crcs, boot_elfs, vendor_elfs)
    print(f"  [{board}] computed modules.dep additions:")
    for ko_name, deps in dep_additions.items():
        print(f"    {ko_name}: {' '.join(deps)}")

    dep_path = vmod / "modules.dep"
    dep_lines = [l for l in dep_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    existing_dep_keys = {l.split(":", 1)[0].strip() for l in dep_lines}
    for ko_name, deps in dep_additions.items():
        assert ko_name not in existing_dep_keys, f"{board}: duplicate modules.dep key {ko_name}"
        dep_str = (" " + " ".join(deps)) if deps else ""
        dep_lines.append(f"{ko_name}:{dep_str}")
    dep_path.write_text("\n".join(dep_lines) + "\n", encoding="utf-8")
    os.chmod(dep_path, 0o644)
    baked["lib/modules/5.15/modules.dep"] = sha256_file(dep_path)

    # 5. Normalize & append fs_config and file_contexts for added files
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

    # 6. Pack EROFS & fsck.erofs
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

    # 7. Round-trip extract & verify zero regressions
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
        "modules_dep_additions": dep_additions,
        "baked": baked,
        "fs_regressions": 0,
        "fc_regressions": 0,
    }
    print(
        f"  -> {out_vendor.name} ({report['size']} B, sha256={report['sha256'][:16]}..., "
        f"boot={len(boot_elfs)} + vendor={len(vendor_elfs)}, added={len(actual_added)}, changed={len(changed)})"
    )
    return report


def load_p3p4p5a(board: str) -> dict[str, bytes]:
    art_dir = MOD_ROOT / f"{CORE_ID}/{board}/artifacts"
    out = {}
    for ko in NEW_P3P4P5A_KOS:
        p = art_dir / ko
        assert p.is_file(), f"missing built artifact: {p}"
        out[ko] = strip_ko(p)
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path("/tmp/pack_dual_72159871a")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    source_head = subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip()

    fx3_vendor_path = OUT_DIR / "vendor-findx3-5.15.197-72159871a-p3p4p5a.img"
    fx3_vendor_info = pack_vendor(
        board="findx3",
        base_vendor=FX3_BASE_VENDOR,
        paired_boot=FX3_PAIRED_BOOT,
        out_vendor=fx3_vendor_path,
        init_rc_rel="etc/init/hw/init.fx3-5.15.rc",
        init_rc_src=FX3_INIT_RC,
        add_kos=load_p3p4p5a("findx3"),
        erofs_comp="lz4hc,1",
        work=work,
    )

    k8_vendor_path = OUT_DIR / "vendor-kebab-5.15.197-72159871a-p3p4p5a.img"
    k8_vendor_info = pack_vendor(
        board="kebab",
        base_vendor=KEBAB_BASE_VENDOR,
        paired_boot=KEBAB_PAIRED_BOOT,
        out_vendor=k8_vendor_path,
        init_rc_rel="etc/init/hw/init.sm8250-5.15.rc",
        init_rc_src=KEBAB_INIT_RC,
        add_kos=load_p3p4p5a("kebab"),
        erofs_comp="lz4hc,12",
        work=work,
    )

    shutil.rmtree(work)

    manifest = {
        "status": "ALL_PASS",
        "source_head": source_head,
        "kernel_release": "5.15.197-o-g8d7cf4db3a07",
        "findx3": {
            "boot": {
                "image": str(FX3_PAIRED_BOOT),
                "size": FX3_PAIRED_BOOT.stat().st_size,
                "sha256": sha256_file(FX3_PAIRED_BOOT),
                "unchanged": True,
            },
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
    print("\n=== ALL_DUAL_VENDOR_P3P4P5A_GATES_PASS ===")
    print(f"Manifest: {OUT_DIR / 'manifest.json'}")


if __name__ == "__main__":
    main()
