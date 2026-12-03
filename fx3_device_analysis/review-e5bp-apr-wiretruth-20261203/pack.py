#!/usr/bin/env python3
"""Replace the APR, FastRPC and Q6 modules in the frozen E5BN boot image."""

import argparse
import json
from pathlib import Path
import runpy
import struct
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = ROOT / "review-e5bn-fastrpc-pd-20261203"
BASE_SHA = "c9310cc759d13a26b3cbc3a2713b81e3e3943599746f5b0530150de3ca772a7e"
IMAGE = "E5BP-kona-apr-wiretruth.img"
ADDITIONAL_IMPORTS = {"frpc-adsprpc.ko": {"param_ops_bool"}, "q6core.ko": {"param_ops_bool"}, "qcom_apr.ko": set()}

E5BI = runpy.run_path(str(BASE / "pack.py"))["E5BI"]
BUILD = E5BI["BUILD"]
GATE = BUILD["GATE"]
TOOLS = BUILD["TOOLS"]
K = BUILD["K"]
SHA = BUILD["digest"]


def verify_abi(module, old_bytes, added):
    name = module.name
    old = HERE / "work" / ("e5bn-" + name)
    old.write_bytes(old_bytes)
    new_bytes = module.read_bytes()
    before, after = (GATE["modinfo"](blob) for blob in (old_bytes, new_bytes))
    old_scm, new_scm = before.pop("scmversion", []), after.pop("scmversion", [])
    # The two intentional diagnostic controls are module parameters; verify their
    # implementation by marker/import below rather than treating their metadata as drift.
    before.pop("parm", []), after.pop("parm", [])
    before.pop("parmtype", []), after.pop("parmtype", [])
    if before != after or after["vermagic"] != [E5BI["VERMAGIC"]]:
        raise ValueError(f"{name}: unexpected module metadata")
    if GATE["symbols"](old) != GATE["symbols"](module):
        raise ValueError(f"{name}: export ABI changed")
    old_imports, new_imports = ({row[-1] for row in GATE["nm"](p, "-u")} for p in (old, module))
    if new_imports - old_imports != added or old_imports - new_imports:
        raise ValueError(f"{name}: unexpected import delta")
    before, after = (dict(GATE["versions"](blob)) for blob in (old_bytes, new_bytes))
    if not before.items() <= after.items() or after.keys() - before.keys() != added:
        raise ValueError(f"{name}: unexpected import CRC delta")
    markers = (b"FX3E5BP cb_probe", b"FX3E5BP static_init_done", b"FX3E5BP servloc_nonfatal",
               b"FX3E5BP parent_probe") if name == "frpc-adsprpc.ko" else (b"FX3E5BK q6core_retry", b"FX3E5BP q6core_rx", b"FX3E5BP q6core_probe") if name == "q6core.ko" else (b"FX3E5BP apr_tx", b"FX3E5BP apr_rx", b"FX3E5BP apr_rx_dispatch")
    if not all(marker in new_bytes for marker in markers):
        raise ValueError(f"{name}: diagnostics missing")
    if name == "q6core.ko":
        section = GATE["elf_sections"](new_bytes)[".rodata"]
        rodata = new_bytes[section[4]:section[4] + section[5]]
        if struct.pack("<7I", 0, 10, 20, 30, 45, 55, 80) not in rodata:
            raise ValueError("q6core retry offsets missing from .rodata")
    return [f"{name} vermagic={E5BI['VERMAGIC']}",
            f"{name} scmversion {old_scm} -> {new_scm}",
            f"{name} __versions {len(before)} -> {len(after)}",
            f"{name} PASS exports, existing imports and their CRCs match E5BN",
            f"{name} E5BN {SHA(old_bytes)}", f"{name} E5BP {SHA(new_bytes)}",
            *(f"{name} new import {s} 0x{after[s]:08x}" for s in sorted(added))]


def verify_payload(baseline, packed_path, replacements):
    packed = packed_path.read_bytes()
    before, after = (BUILD["unpack"](image) for image in (baseline, packed))
    header = bytearray(packed[:4096])
    header[16:20] = baseline[16:20]
    if (after["kernel"] != before["kernel"] or after["dtb"] != before["dtb"]
            or header != baseline[:4096] or len(packed) >= 96 * 1024**2):
        raise ValueError("unexpected boot-v2 header or payload delta")
    nrecords, nmodules = E5BI["verify_cpio"](before["ramdisk"], after["ramdisk"], replacements)
    members = BUILD["blob_map"](before["ramdisk"])
    abi = []
    for key, module in replacements.items():
        if module.read_bytes() == members[key]:
            raise ValueError(f"{module.name}: unchanged")
        abi.extend(verify_abi(module, members[key], ADDITIONAL_IMPORTS[module.name]))
    (HERE / "module-abi.txt").write_text("\n".join(abi) + "\n")
    BUILD["run_to_file"](["python3", TOOLS / "offline-gate.py", K / "vmlinux",
                          K / "modules.builtin", packed_path], HERE / "offline-gate.txt")
    digest = SHA(packed)
    lines = [f"image {digest} {len(packed)} bytes", f"E5BN input {BASE_SHA}",
             *(f"{name} {SHA(blob)} {len(blob)} bytes" for name, blob in after.items()),
             f"CPIO {nrecords} records, {nmodules} modules, metadata and order preserved",
             f"CPIO replaced only {' '.join(key.decode() for key in replacements)}",
             f"ADSP helper including watchdog {SHA(members[b'fx3-drm-test'])}",
             f"PASS exact E5BN Image, DTB, boot command fields and other {nmodules - 3} modules"]
    (HERE / "payload-readback.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines), flush=True)
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="revalidate the existing image")
    args = parser.parse_args()
    work, logs = HERE / "work", HERE / "logs"
    baseline = BUILD["checked"](BASE / "E5BN-kona-fastrpc-pd.img", BASE_SHA)
    before = BUILD["unpack"](baseline)
    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != before["kernel"]:
        raise ValueError("E5BN kernel Image mismatch")
    replacements = {BUILD["path_key"](name): HERE / "modules" / name
                    for name in ADDITIONAL_IMPORTS}
    image = HERE / IMAGE
    runner = work / "run-e5bp-8t.sh"
    subprocess.run(["sh", "-n", runner], check=True)
    if rb"\b" in runner.read_bytes():
        raise ValueError("unsupported runner word-boundary escape")
    if args.verify:
        verify_payload(baseline, image, replacements)
        return

    base_cpio = work / "base.cpio.gz"
    base_cpio.write_bytes(before["ramdisk"])
    spec = work / "spec.json"
    spec.write_text(json.dumps({"replace": {k.decode(): str(v) for k, v in replacements.items()},
                                "add_template": next(iter(replacements)).decode()}, indent=2) + "\n")
    ramdisk = work / "e5bp.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", base_cpio, ramdisk, spec],
                         logs / "ramdisk.log")
    dtb = work / "e5bp.dtb"
    dtb.write_bytes(before["dtb"])
    cmdline = BUILD["cmdline_fields"](baseline)
    staged = work / IMAGE
    BUILD["run_to_file"](["python3", ROOT / "exp-boot1/pack_boot.py", staged, kernel,
                          ramdisk, dtb, b"".join(cmdline).decode("ascii")],
                         logs / "pack.log")
    digest = verify_payload(baseline, staged, replacements)
    image_bytes = BUILD["unpack"](staged.read_bytes())
    if image_bytes["ramdisk"] != ramdisk.read_bytes():
        raise ValueError("packed ramdisk differs from staged CPIO")
    staged.replace(image)
    files = (image, dtb, ramdisk, *replacements.values(), runner)
    (HERE / "SHA256SUMS").write_text("".join(
        f"{SHA(path.read_bytes())}  {path.relative_to(HERE)}\n" for path in files))
    (HERE / "ALLOW_RUN").write_text(
        "One reviewed temporary E5BP APR wire-truth diagnostic boot on PEDM00/OP4E5D USB 7f95dee9.\n"
        f"{digest}  {IMAGE}\n"
        "Coordinator reviews STOP_ALL_TESTS and stock recovery before staging.\n")


if __name__ == "__main__":
    main()
