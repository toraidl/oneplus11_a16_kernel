#!/usr/bin/env python3
"""Build the authorized GPIO28 isolated-read A/B using the exact v30h pair.

This is an offline builder only. It never invokes adb or fastboot.
"""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path("/home/bruce/kernel_build")
EXP = ROOT / "fx3_device_analysis/exp-boot1"
OUT = EXP / "candidates/usb-cascade-repair-20261129-v30n-gpio28-causal-pair"
V21 = EXP / "candidates/usb-cascade-repair-20261128-v21-tlmm-only-helper"
V30H = EXP / "candidates/usb-cascade-repair-20261128-v30h-tlmm-read-path-split-23-45"
V30H_A = V30H / "arm-a-read-0-22"
KERNEL_SHA = "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d"
DTB_SHA = "7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55"
CMDLINE_SHA = "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27"
BASE_A_IMAGE_SHA = "c2694cb5f1eb1fabe7c75f927726866cfe464200f53160b216911ae2f98ff146"
PDC_SHA = "a0db04dbdb3a1d894b721f1a156489e08c209908abe971ba648f073ad4e12159"
ARMS = {
    # Actual 0..22 and one actual read at 28; 23..27 are skipped. All >=23 return IN.
    "arm-a-single-gpio28": {
        "params": (-1, 0, 28, 23, 180, 23, 27),
        "reads": [*range(23), 28],
        "tag": "usbfix-tlmm-v30n-gpio28-only",
    },
    # Actual 0..34 except GPIO28; all >=23 return IN.
    "arm-b-read-0-34-skip-28": {
        "params": (-1, 0, 34, 23, 180, 28, 28),
        "reads": [*range(28), *range(29, 35)],
        "tag": "usbfix-tlmm-v30n-skip-gpio28",
    },
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha(path.read_bytes())


def import_file(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import builder {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    if OUT.exists() and any(OUT.iterdir()):
        raise SystemExit(f"output must be new or empty: {OUT}")
    OUT.mkdir(parents=True, exist_ok=True)
    pinned = {
        "kernel.Image": (V30H / "kernel.Image", KERNEL_SHA),
        "dtb-v3e.dtb": (V30H / "dtb-v3e.dtb", DTB_SHA),
        "cmdline.txt": (V30H / "cmdline.txt", CMDLINE_SHA),
        "successful v30h A image": (V30H_A / "usb-cascade-repair.img", BASE_A_IMAGE_SHA),
    }
    for label, (path, expected) in pinned.items():
        actual = sha_file(path)
        if actual != expected:
            raise SystemExit(f"pinned input mismatch: {label}: got {actual}, expected {expected}")

    base = import_file("v21_cpio_builder", V21 / "build-scripts/build_pre_tlmm_isolation.py")
    diag = import_file("v30h_tlmm_diag", EXP / "build_tlmm_read_window_bisect_force_input.py")
    audit = import_file("v30h_abi_audit", V30H / "audit_module_abi.py")
    records = base.parse_newc((V30H_A / "ramdisk/initramfs-kcap.cpio").read_bytes())
    blobs = {name: payload for name, _fields, payload in records}
    if sha(blobs["modules/qcom-pdc.ko"]) != PDC_SHA:
        raise SystemExit("helper-original PDC mismatch")
    v30h_manifest = json.loads((V30H / "diagnostic-manifest.json").read_text())
    module_hashes = v30h_manifest["diagnostic_module_hashes"]
    for name, expected in module_hashes.items():
        if sha(blobs[name]) != expected:
            raise SystemExit(f"diagnostic module mismatch: {name}")

    for name, source in (
        ("kernel.Image", V30H / "kernel.Image"),
        ("dtb-v3e.dtb", V30H / "dtb-v3e.dtb"),
        ("cmdline.txt", V30H / "cmdline.txt"),
        ("audit_module_abi.py", V30H / "audit_module_abi.py"),
        ("pack_boot.py", V30H / "pack_boot.py"),
        ("module-build-environment.json", V30H / "module-build-environment.json"),
    ):
        shutil.copy2(source, OUT / name)
    shutil.copytree(V30H / "source-diffs", OUT / "source-diffs")
    shutil.copy2(Path(__file__).resolve(), OUT / Path(__file__).name)

    base_init = (V21 / "init_kexecfull.c").read_text()
    cmdline = (OUT / "cmdline.txt").read_text()
    results = {}
    arm_records_by_name = {}
    for arm_name, spec in ARMS.items():
        arm = OUT / arm_name
        arm.mkdir()
        params = spec["params"]
        source = diag.patch_init_source(base_init, *params)
        init_source = arm / "init_kexecfull.c"
        init_source.write_text(source)
        init = arm / "init_kexecfull"
        subprocess.run([
            str(diag.CLANG_BIN / "clang"), "--target=aarch64-linux-gnu", "-fuse-ld=lld",
            "-nostdlib", "-static", "-fno-pie", "-Wl,-e,_start", "-Wl,--build-id=none",
            "-O2", "-o", str(init), str(init_source),
        ], check=True, cwd=ROOT)
        arm_records = [(name, fields, init.read_bytes() if name == "init" else payload)
                       for name, fields, payload in records]
        changed = [name for (name, _, payload), (_, _, other) in zip(records, arm_records)
                   if payload != other]
        if changed != ["init"]:
            raise SystemExit(f"unexpected CPIO changes in {arm_name}: {changed}")
        arm_records_by_name[arm_name] = arm_records
        cpio = base.build_newc(arm_records)
        ram = arm / "ramdisk"
        ram.mkdir()
        cpio_file = ram / "initramfs-kcap.cpio"
        cpio_file.write_bytes(cpio)
        gzip_file = ram / "initramfs-kcap.cpio.gz"
        gzip_file.write_bytes(gzip.compress(cpio, compresslevel=9, mtime=0))

        modules = {name: payload for name, _, payload in arm_records
                   if name.startswith("modules/") and name.endswith(".ko")}
        abi = audit.audit_module_versions(modules, diag.KERNEL_SYMVERS, diag.PEER_SYMVERS, KERNEL_SHA)
        (arm / "module-abi-audit.json").write_text(json.dumps(abi, indent=2, sort_keys=True) + "\n")
        if (not abi["all_import_crcs_match"] or abi["mismatches"] or abi["untracked_imports"]
                or abi["total_imports"] != 1057 or len(modules) != 24):
            raise SystemExit(f"module ABI audit failed in {arm_name}")

        image = arm / "usb-cascade-repair.img"
        subprocess.run([
            sys.executable, str(OUT / "pack_boot.py"), str(image), str(OUT / "kernel.Image"),
            str(gzip_file), str(OUT / "dtb-v3e.dtb"), cmdline,
        ], check=True, cwd=ROOT)
        (arm / "device-test-command.txt").write_text(
            f"timeout 330s bash {EXP}/run-safe-ffs-test.sh {image} {spec['tag']} 300\n"
        )
        manifest = {
            "classification": "offline diagnostic; temporary fastboot boot only; no persistent device writes",
            "arm": arm_name,
            "base_control_image_sha256": BASE_A_IMAGE_SHA,
            "base_cpio_sha256": sha_file(V30H_A / "ramdisk/initramfs-kcap.cpio"),
            "module_parameters": {
                "skip_direction": params[0], "real_direction_first": params[1],
                "real_direction_last": params[2], "force_input_first": params[3],
                "force_input_last": params[4], "skip_range_first": params[5],
                "skip_range_last": params[6],
            },
            "actual_read_offsets": spec["reads"],
            "cached_direction": "actual 0..22; forced input for every offset >=23 through 180",
            "changed_cpio_entries_from_v30h_A": changed,
            "image_sha256": sha_file(image), "cpio_sha256": sha_file(cpio_file),
            "cpio_gzip_sha256": sha_file(gzip_file), "init_sha256": sha_file(init),
            "kernel_sha256": sha_file(OUT / "kernel.Image"),
            "dtb_sha256": sha_file(OUT / "dtb-v3e.dtb"),
            "cmdline_sha256": sha_file(OUT / "cmdline.txt"),
            "helper_original_pdc_sha256": sha(blobs["modules/qcom-pdc.ko"]),
            "module_count": len(modules), "abi_imports": abi["total_imports"],
            "abi_mismatches": len(abi["mismatches"]), "abi_untracked": len(abi["untracked_imports"]),
            "device_test_tag": spec["tag"],
        }
        (arm / "diagnostic-manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        results[arm_name] = manifest

    # Pairwise CPIO record audit: only init differs between A and B.
    a = arm_records_by_name["arm-a-single-gpio28"]
    b = arm_records_by_name["arm-b-read-0-34-skip-28"]
    pair_changes = [name for (name, _, pa), (_, _, pb) in zip(a, b) if pa != pb]
    if pair_changes != ["init"]:
        raise SystemExit(f"A/B pair differs outside init: {pair_changes}")
    pair = {
        "classification": "authorized isolated causal comparison; A and B differ only in init module parameters",
        "control": str(V30H_A / "usb-cascade-repair.img"),
        "control_image_sha256": BASE_A_IMAGE_SHA,
        "fixed_inputs": {"kernel_sha256": KERNEL_SHA, "dtb_sha256": DTB_SHA,
                         "cmdline_sha256": CMDLINE_SHA, "helper_original_pdc_sha256": PDC_SHA,
                         "diagnostic_modules": module_hashes},
        "changed_cpio_entries_between_arms": pair_changes,
        "arms": results,
        "interpretation_limits": [
            "A probes whether one GPIO28 read is sufficient to reproduce the no-capture correlation.",
            "B tests whether excluding GPIO28 permits the otherwise read-through-34 arm to capture.",
            "No capture alone does not identify an instruction, prove a fault, or establish secure ownership.",
            "Forced-input direction returns are diagnostic-only and are not a production fix.",
        ],
    }
    (OUT / "pair-manifest.json").write_text(json.dumps(pair, indent=2, sort_keys=True) + "\n")
    (OUT / "REVIEW_BEFORE_BOOT.md").write_text(
        "# GPIO28 isolated-read causal pair\n\n"
        "Both candidates reuse the exact v30h diagnostic modules and common CPIO. Kernel Image, DTB, cmdline, "
        "helper-original PDC, reader and all other modules are fixed. The A/B CPIOs differ only in `init`.\n\n"
        "Arm A performs actual reads at 0..22 and GPIO28 only; 23..27 and all offsets >=29 are skipped. "
        "Arm B reads 0..34 except GPIO28. Both force every offset >=23 to return input, preserving the cache values.\n\n"
        "Use the strict runner one arm at a time. Collect raw reserve5 and `/proc/boot_dmesg` before and after. "
        "A no-capture result is a read-path correlation, not a fault-PC or secure-ownership finding.\n"
    )
    sums = []
    for path in sorted(OUT.rglob("*")):
        if path.is_file() and path.name != "SHA256SUMS.txt":
            sums.append(f"{path.relative_to(OUT)} sha256={sha_file(path)}")
    (OUT / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n")
    print(json.dumps(pair, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
