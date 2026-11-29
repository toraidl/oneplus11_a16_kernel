#!/usr/bin/env python3
"""Build an isolated, hash-manifested PEDM00 5.15 USB diagnostic image."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import shlex
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from audit_module_abi import (
    EXPECTED_KERNEL_IMAGE_SHA256,
    audit_module_versions,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TOOLCHAIN = ROOT / "oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang"
PACK_KCAP = HERE / "pack_kcap.py"
PACK_BOOT = HERE / "pack_boot.py"
PATCH_PDC = HERE / "patch_qcom_pdc_bus_token.py"
PATCH_SMB5_DTB = HERE / "patch_smb5_dt_compatible.py"
PATCH_SMB5_MATCH = HERE / "patch_qpnp_smb5_match.py"
PATCH_SPMI_GPIO = HERE / "build_patched_pinctrl_spmi_gpio.py"
AUDIT_MODULE_ABI = HERE / "audit_module_abi.py"
INIT_SOURCE = HERE / "init_kexecfull.c"
READER_SOURCE = HERE / "init_ffsexfil.c"
FFS_VALIDATOR = ROOT / "fx3_device_analysis/validate_ffs_capture.py"
DIST = ROOT / "oneplus11_a16/kernel_platform/out/kona-thinlto/dist"
KERNEL_SYMVERS = ROOT / "oneplus11_a16/kernel_platform/common/Module.symvers"
PEER_SYMVERS = ROOT / "oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/Module.symvers"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def extract_newc(data: bytes) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    off = 0
    while off + 110 <= len(data):
        hdr = data[off:off + 110]
        if hdr[:6] != b"070701":
            raise ValueError(f"invalid newc magic at offset {off}")
        fields = [int(hdr[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        size, namesize = fields[6], fields[11]
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode()
        file_off = (name_off + namesize + 3) & ~3
        end = file_off + size
        if end > len(data):
            raise ValueError(f"truncated cpio entry {name}")
        if name == "TRAILER!!!":
            return files
        files[name] = data[file_off:end]
        off = (end + 3) & ~3
    raise ValueError("newc archive lacks TRAILER!!!")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-image", type=Path, required=True,
                    help="known v2 kusbcasc image; its 5.15 kernel, dtb, and cmdline are reused")
    ap.add_argument("--pdc-source", type=Path, required=True,
                    help="unpatched AArch64 qcom-pdc.ko built for this kernel family")
    ap.add_argument("--modules-dir", type=Path, default=DIST)
    ap.add_argument("--kernel-symvers", type=Path, default=KERNEL_SYMVERS)
    ap.add_argument("--peer-symvers", type=Path, default=PEER_SYMVERS)
    ap.add_argument("--pdc-bus-token-mode", choices=("nop", "direct-store"), default="nop",
                    help="NOP workaround or direct irq_domain bus-token field store")
    ap.add_argument("--patch-pm8150b-smb5-compatible", action="store_true",
                    help="add the driver-supported qcom,pm8150-smb5 compatible to the PM8150B SMB5 DT node")
    ap.add_argument("--patch-smb5-of-match", action="store_true",
                    help="patch the pinned qpnp-smb5-main.ko OF match entry to accept qcom,qpnp-smb5 as PM8150B")
    ap.add_argument("--patch-spmi-gpio-generic", action="store_true",
                    help="build the pinned SPMI GPIO source with per-node reg-window sizing for qcom,spmi-gpio")
    ap.add_argument("--output-dir", type=Path, required=True,
                    help="must be a new or empty experiment directory")
    args = ap.parse_args()
    if args.patch_pm8150b_smb5_compatible and args.patch_smb5_of_match:
        raise SystemExit("choose one SMB5 compatibility repair per candidate")

    out = args.output_dir.resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"output directory is not empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    base_data = args.base_image.read_bytes()
    if base_data[:8] != b"ANDROID!":
        raise SystemExit("base image has invalid ANDROID! magic")
    ks, _ka, rs, _ra = struct.unpack_from("<IIII", base_data, 8)
    page = struct.unpack_from("<I", base_data, 36)[0]
    hv = struct.unpack_from("<I", base_data, 40)[0]
    dtb_size = struct.unpack_from("<I", base_data, 1648)[0]
    if hv != 2 or page != 4096:
        raise SystemExit(f"expected boot header v2/page 4096, got v{hv}/page {page}")
    kernel_off = page
    ramdisk_off = kernel_off + ((ks + page - 1) // page) * page
    dtb_off = ramdisk_off + ((rs + page - 1) // page) * page
    kernel = base_data[kernel_off:kernel_off + ks]
    dtb = base_data[dtb_off:dtb_off + dtb_size]
    cmdline = (base_data[64:576].split(b"\0", 1)[0]
               + base_data[608:1632].split(b"\0", 1)[0])
    if len(kernel) != ks or len(dtb) != dtb_size:
        raise SystemExit("base image component bounds are invalid")
    if sha(kernel) != EXPECTED_KERNEL_IMAGE_SHA256:
        raise SystemExit(f"kernel Image is not the ABI-audited vmlinux build: {sha(kernel)}")
    dtb_input_hash = sha(dtb)
    if args.patch_pm8150b_smb5_compatible:
        (out / "dtb-v3e.original.dtb").write_bytes(dtb)
    if args.patch_pm8150b_smb5_compatible:
        from importlib.util import module_from_spec, spec_from_file_location
        spec = spec_from_file_location("patch_smb5_dt_compatible", PATCH_SMB5_DTB)
        if spec is None or spec.loader is None:
            raise SystemExit("cannot load SMB5 DT compatible patcher")
        patcher = module_from_spec(spec)
        spec.loader.exec_module(patcher)
        dtb, changed = patcher.patch(dtb)
        if not changed:
            raise SystemExit("requested SMB5 DT compatible patch found an already-patched input")

    shutil.copy2(args.base_image, out / "base-kusbcasc.img")
    (out / "kernel.Image").write_bytes(kernel)
    (out / "dtb-v3e.dtb").write_bytes(dtb)
    (out / "cmdline.txt").write_bytes(cmdline)
    init_source_copy = out / "init_kexecfull.c"
    init_source_copy.write_bytes(INIT_SOURCE.read_bytes())
    init_bin = out / "init_kexecfull"
    compile_prefix = [
        str(TOOLCHAIN), "--target=aarch64-linux-gnu", "-fuse-ld=lld",
        "-nostdlib", "-static", "-fno-pie", "-Wl,-e,_start",
        "-Wl,--build-id=none", "-O2",
    ]
    subprocess.run([*compile_prefix, "-o", str(init_bin), str(init_source_copy)], check=True)
    reader_source_copy = out / "init_ffsexfil.c"
    reader_source_copy.write_bytes(READER_SOURCE.read_bytes())
    reader_init = out / "init_ffsexfil"
    subprocess.run([*compile_prefix, "-o", str(reader_init), str(reader_source_copy)], check=True)
    if b"FX3CAP03" not in reader_init.read_bytes():
        raise SystemExit("compiled reader init does not contain FX3CAP03 wire marker")

    pdc_out = out / ("qcom-pdc-nop.ko" if args.pdc_bus_token_mode == "nop" else "qcom-pdc-direct.ko")
    pdc_patch_cmd = [sys.executable, str(PATCH_PDC), str(args.pdc_source), str(pdc_out),
                     "--mode", args.pdc_bus_token_mode]
    pdc_proof = None
    if args.pdc_bus_token_mode == "direct-store":
        pdc_proof = out / "pdc-direct-store-proof.json"
        pdc_patch_cmd.extend([
            "--kernel-image", str(out / "kernel.Image"),
            "--kernel-vmlinux", str(ROOT / "oneplus11_a16/kernel_platform/common/vmlinux"),
            "--image-command", str(ROOT / "oneplus11_a16/kernel_platform/common/arch/arm64/boot/.Image.cmd"),
            "--proof-report", str(pdc_proof),
        ])
    subprocess.run(pdc_patch_cmd, check=True)
    pdc_mode_file = out / "pdc-patch-mode.txt"
    pdc_mode_file.write_text(f"{args.pdc_bus_token_mode}\n")
    smb5_original = args.modules_dir / "qpnp-smb5-main.ko"
    smb5_out = None
    if args.patch_smb5_of_match:
        original_copy = out / "qpnp-smb5-main.original.ko"
        original_copy.write_bytes(smb5_original.read_bytes())
        spec = importlib.util.spec_from_file_location("patch_qpnp_smb5_match", PATCH_SMB5_MATCH)
        if spec is None or spec.loader is None:
            raise SystemExit("cannot load SMB5 OF-match patcher")
        patcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(patcher)
        patched_smb5, _field_off = patcher.patch(original_copy.read_bytes())
        smb5_out = out / "qpnp-smb5-main.patched.ko"
        smb5_out.write_bytes(patched_smb5)
    spmi_gpio_out = None
    spmi_gpio_build_dir = None
    if args.patch_spmi_gpio_generic:
        spmi_gpio_build_dir = out / "pinctrl-spmi-gpio-build"
        subprocess.run([
            sys.executable, str(PATCH_SPMI_GPIO), "--output-dir", str(spmi_gpio_build_dir),
        ], check=True)
        spmi_gpio_out = spmi_gpio_build_dir / "pinctrl-spmi-gpio.ko"
    cpio_dir = out / "ramdisk"
    pack_kcap_cmd = [
        sys.executable, str(PACK_KCAP), "--output-dir", str(cpio_dir),
        "--init", str(init_bin), "--modules-dir", str(args.modules_dir),
        "--pdc-module", str(pdc_out), "--reader-init", str(reader_init),
    ]
    if smb5_out is not None:
        pack_kcap_cmd.extend(("--smb5-module", str(smb5_out)))
    if spmi_gpio_out is not None:
        pack_kcap_cmd.extend(("--spmi-gpio-module", str(spmi_gpio_out)))
    subprocess.run(pack_kcap_cmd, check=True)

    archive = gzip.decompress((cpio_dir / "initramfs-kcap.cpio.gz").read_bytes())
    files = extract_newc(archive)
    required = {
        "modules/qcom-pdc.ko", "modules/qti-regmap-debugfs.ko",
        "modules/qcom-spmi-pmic.ko", "modules/qpnp-smb5-main.ko",
        "modules/dwc3-msm.ko", "rkernel", "rinitrd",
    }
    if spmi_gpio_out is not None:
        required.add("modules/pinctrl-spmi-gpio.ko")
    missing = sorted(required - files.keys())
    if missing:
        raise SystemExit(f"initramfs missing required entries: {missing}")
    if sha(files["modules/qcom-pdc.ko"]) != sha(pdc_out.read_bytes()):
        raise SystemExit("packed PDC hash differs from patched input")
    if smb5_out is not None and sha(files["modules/qpnp-smb5-main.ko"]) != sha(smb5_out.read_bytes()):
        raise SystemExit("packed SMB5 module hash differs from patched input")
    if spmi_gpio_out is not None and sha(files["modules/pinctrl-spmi-gpio.ko"]) != sha(spmi_gpio_out.read_bytes()):
        raise SystemExit("packed pinctrl-spmi-gpio hash differs from the isolated source build")
    reader_files = extract_newc(gzip.decompress(files["rinitrd"]))
    if "init" not in reader_files or b"FX3CAP03" not in reader_files["init"]:
        raise SystemExit("packed reader init does not contain the FX3CAP03 protocol header")
    if any(name in files for name in ("modules/arm_smmu.ko", "modules/qcom_iommu_util.ko", "modules/iommu-logger.ko")):
        raise SystemExit("known unstable IOMMU group unexpectedly present")

    abi_report = audit_module_versions(
        {name: blob for name, blob in files.items()
         if name.startswith("modules/") and name.endswith(".ko")},
        args.kernel_symvers,
        args.peer_symvers,
        sha(kernel),
    )
    abi_report_path = out / "module-abi-audit.json"
    abi_report_path.write_text(__import__("json").dumps(abi_report, indent=2, sort_keys=True) + "\n")
    if not abi_report["all_import_crcs_match"]:
        raise SystemExit("packed module ABI audit failed; see module-abi-audit.json")

    boot = out / "usb-cascade-repair.img"
    subprocess.run([
        sys.executable, str(PACK_BOOT), str(boot), str(out / "kernel.Image"),
        str(cpio_dir / "initramfs-kcap.cpio.gz"), str(out / "dtb-v3e.dtb"),
        cmdline.decode("ascii"),
    ], check=True)
    packed = boot.read_bytes()
    if packed[:8] != b"ANDROID!" or struct.unpack_from("<I", packed, 40)[0] != 2:
        raise SystemExit("output image is not boot header v2")
    if packed[576:608] != bytes(32):
        raise SystemExit("boot v2 ID/reserved field was overwritten by cmdline")
    out_ks, = struct.unpack_from("<I", packed, 8)
    out_rs, = struct.unpack_from("<I", packed, 16)
    out_ds, = struct.unpack_from("<I", packed, 1648)
    if out_ks != len(kernel) or out_rs != (cpio_dir / "initramfs-kcap.cpio.gz").stat().st_size or out_ds != len(dtb):
        raise SystemExit("output image component sizes do not match packed inputs")
    out_cmdline = packed[64:576].split(b"\0", 1)[0] + packed[608:1632].split(b"\0", 1)[0]
    if out_cmdline != cmdline:
        raise SystemExit("boot v2 cmdline round trip failed")

    # Preserve the exact init source and scripts alongside each candidate so
    # a later source edit cannot silently change the recipe being reviewed.
    script_sources = [PACK_KCAP, PACK_BOOT, PATCH_PDC, PATCH_SMB5_DTB, PATCH_SMB5_MATCH,
                      AUDIT_MODULE_ABI,
                      *([PATCH_SPMI_GPIO] if args.patch_spmi_gpio_generic else []),
                      HERE / "build_usb_candidate.py",
                      FFS_VALIDATOR, ROOT / "fx3_device_analysis/pyusb_read.py",
                      HERE / "run-safe-ffs-test.sh"]
    script_snapshot = out / "build-scripts"
    script_snapshot.mkdir(exist_ok=True)
    script_manifest = []
    for source in script_sources:
        dest = script_snapshot / source.name
        shutil.copy2(source, dest)
        script_manifest.append((f"script_{source.stem}", dest, sha(dest.read_bytes())))
    repro_out = out.parent / (out.name + "-repro")
    repro_command = [
        "python3", str(HERE / "build_usb_candidate.py"),
        "--base-image", str(args.base_image.resolve()),
        "--pdc-source", str(args.pdc_source.resolve()),
        "--modules-dir", str(args.modules_dir.resolve()),
        "--kernel-symvers", str(args.kernel_symvers.resolve()),
        "--peer-symvers", str(args.peer_symvers.resolve()),
        "--output-dir", str(repro_out),
        "--pdc-bus-token-mode", args.pdc_bus_token_mode,
    ]
    if args.patch_pm8150b_smb5_compatible:
        repro_command.append("--patch-pm8150b-smb5-compatible")
    if args.patch_smb5_of_match:
        repro_command.append("--patch-smb5-of-match")
    if args.patch_spmi_gpio_generic:
        repro_command.append("--patch-spmi-gpio-generic")
    (out / "build-command.txt").write_text(shlex.join(repro_command) + "\n")
    test_tag = out.name.replace("usb-cascade-repair-", "usbfix-qti-")
    test_command = ["bash", str(HERE / "run-safe-ffs-test.sh"), str(boot), test_tag, "300"]
    if args.patch_pm8150b_smb5_compatible or args.patch_smb5_of_match or args.patch_spmi_gpio_generic:
        test_command.append("require-usb-suppliers")
    (out / "device-test-command.txt").write_text(shlex.join(test_command) + "\n")

    manifest_items = [
        ("base_image", args.base_image, sha(base_data)),
        ("pdc_source", args.pdc_source, sha(args.pdc_source.read_bytes())),
        ("kernel_symvers", args.kernel_symvers, sha(args.kernel_symvers.read_bytes())),
        ("peer_symvers", args.peer_symvers, sha(args.peer_symvers.read_bytes())),
        ("module_abi_audit", abi_report_path, sha(abi_report_path.read_bytes())),
        ("init_source_copy", init_source_copy, sha(init_source_copy.read_bytes())),
        ("reader_source_copy", reader_source_copy, sha(reader_source_copy.read_bytes())),
        ("reader_init", reader_init, sha(reader_init.read_bytes())),
        ("kernel", out / "kernel.Image", sha(kernel)),
        ("dtb", out / "dtb-v3e.dtb", sha(dtb)),
        *(([("dtb_input", out / "dtb-v3e.original.dtb", dtb_input_hash)]
           if args.patch_pm8150b_smb5_compatible else [])),
        ("cmdline", out / "cmdline.txt", sha(cmdline)),
        ("pdc_module", pdc_out, sha(pdc_out.read_bytes())),
        *([("smb5_module_original", original_copy, sha(original_copy.read_bytes())),
           ("smb5_module_patched", smb5_out, sha(smb5_out.read_bytes()))]
          if smb5_out is not None else []),
        *([("spmi_gpio_source_original", spmi_gpio_build_dir / "pinctrl-spmi-gpio.original.c",
            sha((spmi_gpio_build_dir / "pinctrl-spmi-gpio.original.c").read_bytes())),
           ("spmi_gpio_source_patched", spmi_gpio_build_dir / "pinctrl-spmi-gpio.patched.c",
            sha((spmi_gpio_build_dir / "pinctrl-spmi-gpio.patched.c").read_bytes())),
           ("spmi_gpio_module", spmi_gpio_out, sha(spmi_gpio_out.read_bytes())),
           ("spmi_gpio_build_manifest", spmi_gpio_build_dir / "build-manifest.txt",
            sha((spmi_gpio_build_dir / "build-manifest.txt").read_bytes()))]
          if spmi_gpio_out is not None else []),
        ("pdc_patch_mode", pdc_mode_file, sha(pdc_mode_file.read_bytes())),
        *([("pdc_direct_store_proof", pdc_proof, sha(pdc_proof.read_bytes()))]
          if pdc_proof is not None else []),
        ("ramdisk_gz", cpio_dir / "initramfs-kcap.cpio.gz", sha((cpio_dir / "initramfs-kcap.cpio.gz").read_bytes())),
        ("boot_image", boot, sha(packed)),
        ("device_test_command", out / "device-test-command.txt", sha((out / "device-test-command.txt").read_bytes())),
        *script_manifest,
    ]
    (out / "SHA256SUMS.txt").write_text("".join(f"{label} {path} sha256={value}\n" for label, path, value in manifest_items))
    print(f"validated candidate: {boot}")
    print(f"sha256={sha(packed)}")
    print(f"cpio_entries={len(files)} modules={abi_report['module_count']} ABI-imports={abi_report['total_imports']} CRC-mismatches=0 qti-regmap-debugfs=present qpnp-smb5-main=present pinctrl-spmi-gpio={'present' if spmi_gpio_out is not None else 'absent'} PDC={sha(files['modules/qcom-pdc.ko'])}")


if __name__ == "__main__":
    main()
