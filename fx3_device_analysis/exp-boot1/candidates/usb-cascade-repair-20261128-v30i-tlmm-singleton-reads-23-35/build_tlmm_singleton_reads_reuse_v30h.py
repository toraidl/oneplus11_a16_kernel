#!/usr/bin/env python3
"""Build singleton TLMM read probes using the exact v30h module pair."""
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
V21 = EXP / "candidates/usb-cascade-repair-20261128-v21-tlmm-only-helper"
V30H = EXP / "candidates/usb-cascade-repair-20261128-v30h-tlmm-read-path-split-23-45"
V30H_A = V30H / "arm-a-read-0-22"
KERNEL_SHA = "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d"
DTB_SHA = "7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55"
CMDLINE_SHA = "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27"
PDC_SHA = "a0db04dbdb3a1d894b721f1a156489e08c209908abe971ba648f073ad4e12159"
BASE_A_IMAGE_SHA = "c2694cb5f1eb1fabe7c75f927726866cfe464200f53160b216911ae2f98ff146"
ARMS = {
    "read-only-gpio23": (-1, 0, 23, 23, 45, 0, -1),
    "read-only-gpio35": (-1, 0, 35, 23, 45, 23, 34),
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest_file(path: Path) -> str:
    return digest(path.read_bytes())


def import_file(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {Path(__file__).name} OUTPUT_DIR")
    out = Path(sys.argv[1]).resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"output directory must be new or empty: {out}")
    out.mkdir(parents=True, exist_ok=True)

    for name, path, expected in (
        ("kernel.Image", V30H / "kernel.Image", KERNEL_SHA),
        ("dtb-v3e.dtb", V30H / "dtb-v3e.dtb", DTB_SHA),
        ("cmdline.txt", V30H / "cmdline.txt", CMDLINE_SHA),
        ("baseline A image", V30H_A / "usb-cascade-repair.img", BASE_A_IMAGE_SHA),
    ):
        if digest_file(path) != expected:
            raise SystemExit(f"pinned input mismatch: {name} {path}")

    base_cpio_path = V30H_A / "ramdisk/initramfs-kcap.cpio"
    base_build = import_file("v21_cpio_builder", V21 / "build-scripts/build_pre_tlmm_isolation.py")
    records = base_build.parse_newc(base_cpio_path.read_bytes())
    blobs = {name: payload for name, _fields, payload in records}
    if digest(blobs["modules/qcom-pdc.ko"]) != PDC_SHA:
        raise SystemExit("helper-original PDC hash mismatch")
    v30h_manifest = json.loads((V30H / "diagnostic-manifest.json").read_text())
    module_hashes = v30h_manifest["diagnostic_module_hashes"]
    for module_path, expected in module_hashes.items():
        if digest(blobs[module_path]) != expected:
            raise SystemExit(f"reused v30h diagnostic module mismatch: {module_path}")

    for name, source in (
        ("kernel.Image", V30H / "kernel.Image"),
        ("dtb-v3e.dtb", V30H / "dtb-v3e.dtb"),
        ("cmdline.txt", V30H / "cmdline.txt"),
        ("audit_module_abi.py", V30H / "audit_module_abi.py"),
        ("pack_boot.py", V30H / "pack_boot.py"),
        ("module-build-environment.json", V30H / "module-build-environment.json"),
    ):
        shutil.copy2(source, out / name)
    shutil.copytree(V30H / "source-diffs", out / "source-diffs")
    shutil.copy2(Path(__file__).resolve(), out / Path(__file__).name)

    diagnostic_builder = import_file(
        "v30h_tlmm_diagnostic_builder",
        EXP / "build_tlmm_read_window_bisect_force_input.py",
    )
    audit = import_file("v30h_module_abi_audit", V30H / "audit_module_abi.py")
    base_init = (V21 / "init_kexecfull.c").read_text()
    cmdline = (out / "cmdline.txt").read_text()
    arm_manifest: dict[str, object] = {}

    for arm, params in ARMS.items():
        arm_dir = out / arm
        arm_dir.mkdir()
        init_source = diagnostic_builder.patch_init_source(base_init, *params)
        init_c = arm_dir / "init_kexecfull.c"
        init_bin = arm_dir / "init_kexecfull"
        init_c.write_text(init_source)
        compiler = diagnostic_builder.CLANG_BIN / "clang"
        command = [
            str(compiler), "--target=aarch64-linux-gnu", "-fuse-ld=lld",
            "-nostdlib", "-static", "-fno-pie", "-Wl,-e,_start",
            "-Wl,--build-id=none", "-O2", "-o", str(init_bin), str(init_c),
        ]
        subprocess.run(command, check=True, cwd=ROOT)

        arm_records = []
        for name, fields, payload in records:
            if name == "init":
                payload = init_bin.read_bytes()
            arm_records.append((name, fields, payload))
        cpio = base_build.build_newc(arm_records)
        ramdisk = arm_dir / "ramdisk"
        ramdisk.mkdir()
        cpio_path = ramdisk / "initramfs-kcap.cpio"
        cpio_gz_path = ramdisk / "initramfs-kcap.cpio.gz"
        cpio_path.write_bytes(cpio)
        cpio_gz_path.write_bytes(gzip.compress(cpio, compresslevel=9, mtime=0))

        module_blobs = {
            name: payload for name, _fields, payload in arm_records
            if name.startswith("modules/") and name.endswith(".ko")
        }
        abi = audit.audit_module_versions(module_blobs, diagnostic_builder.KERNEL_SYMVERS,
                                          diagnostic_builder.PEER_SYMVERS, KERNEL_SHA)
        (arm_dir / "module-abi-audit.json").write_text(json.dumps(abi, indent=2, sort_keys=True) + "\n")
        if not abi["all_import_crcs_match"]:
            raise RuntimeError(f"module ABI audit failed for {arm}")

        image = arm_dir / "usb-cascade-repair.img"
        subprocess.run([
            sys.executable, str(out / "pack_boot.py"), str(image),
            str(out / "kernel.Image"), str(cpio_gz_path), str(out / "dtb-v3e.dtb"), cmdline,
        ], check=True, cwd=ROOT)
        test_tag = "usbfix-tlmm-v30i-gpio23" if arm.endswith("gpio23") else "usbfix-tlmm-v30i-gpio35"
        (arm_dir / "device-test-command.txt").write_text(
            f"timeout 330s bash {EXP}/run-safe-ffs-test.sh {image} {test_tag} 300\n"
        )
        arm_manifest[arm] = {
            "module_parameters": {
                "skip_direction": params[0],
                "real_direction_first": params[1],
                "real_direction_last": params[2],
                "force_input_first": params[3],
                "force_input_last": params[4],
                "skip_range_first": params[5],
                "skip_range_last": params[6],
            },
            "real_read_offsets": [*range(0, 23), params[2]] if params[2] in (23, 35) else [],
            "cached_directions": "actual for offsets 0..22; input for offsets 23..180",
            "init_sha256": digest_file(init_bin),
            "cpio_sha256": digest_file(cpio_path),
            "cpio_gzip_sha256": digest_file(cpio_gz_path),
            "image_sha256": digest_file(image),
            "abi_imports": abi["total_imports"],
            "abi_mismatches": len(abi["mismatches"]),
            "abi_untracked": len(abi["untracked_imports"]),
        }

    (out / "build-command.txt").write_text(
        f"python3 {Path(__file__).resolve()} {out}\n"
    )
    manifest = {
        "classification": "offline singleton-read diagnostic; no device boot in this builder",
        "base_control": str(V30H_A / "usb-cascade-repair.img"),
        "base_control_image_sha256": BASE_A_IMAGE_SHA,
        "base_cpio_sha256": digest_file(base_cpio_path),
        "kernel_sha256": KERNEL_SHA,
        "dtb_sha256": DTB_SHA,
        "cmdline_sha256": CMDLINE_SHA,
        "helper_original_pdc_sha256": PDC_SHA,
        "reused_diagnostic_modules": module_hashes,
        "arms": arm_manifest,
        "notes": [
            "Both arms reuse the exact v30h pinctrl modules and common CPIO payloads; only init changes from the v30h A control.",
            "GPIO23 arm adds one read at offset 23; GPIO35 arm skips 23..34 and adds one read at offset 35.",
            "Both singleton reads are logged and force the gpiolib registration-time callback return to input; no direction-setting API is called.",
            "The cache remains actual for offsets 0..22 and input for offsets 23..180, matching the successful v30h A control.",
            "A successful 4.19 FFS capture proves only transport and captured 5.15 probe reachability, not 5.15 UDC/gadget success.",
        ],
    }
    (out / "diagnostic-manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    review = (
        "# TLMM single-read probes\n\n"
        "These arms reuse the exact v30h diagnostic modules and common CPIO. The v30h A arm is the successful control: actual directions for offsets 0..22, input cached for 23..180. GPIO23 adds only one forced-input read at 23; GPIO35 skips 23..34 and adds only one forced-input read at 35. Each candidate changes only init parameters relative to A.\n\n"
        "Use the strict stock-recovery runner one arm at a time. Preserve STOP and raw evidence. A no-capture result supports a read-path correlation for that one offset but does not identify the faulting instruction or prove secure ownership. Do not turn forced-input behavior into a production fix.\n"
    )
    (out / "REVIEW_BEFORE_BOOT.md").write_text(review)

    sums = []
    for path in sorted(out.rglob("*")):
        if path.is_file() and path.name != "SHA256SUMS.txt":
            sums.append(f"{path.relative_to(out)} sha256={digest_file(path)}")
    (out / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n")
    print(f"output={out}")
    for arm, row in arm_manifest.items():
        print(f"arm={arm} image_sha256={row['image_sha256']} abi_imports={row['abi_imports']} mismatches={row['abi_mismatches']}")


if __name__ == "__main__":
    main()
