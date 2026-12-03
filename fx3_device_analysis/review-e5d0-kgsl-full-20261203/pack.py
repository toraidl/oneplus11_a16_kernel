#!/usr/bin/env python3
"""Pack E5D0 from E5BU with only msm_kgsl.ko replaced."""

import json
import runpy
import struct
import subprocess
from pathlib import Path

D = Path(__file__).resolve().parent
R = D.parent
WORK = D / "work"
E5BU_DIR = R / "review-e5bu-gpu-fw-20261203"
E5BU_CHECK = runpy.run_path(str(E5BU_DIR / "verify.py"))
E5BT_CHECK = E5BU_CHECK["BT_CHECK"]
BUILD = E5BU_CHECK["BUILD"]
IMAGE = D / "E5D0-kona-kgsl-full.img"
BASE = E5BU_DIR / "E5BU-kona-gpu-fw.img"
BASE_SHA = "6e60464271b9f5db01e47e4ecda5fa7058ebde33aaec27e1151044185fae440c"
E5BT_IMAGE_SHA = "828bd2d8011e3cb97cdb1ed148ff8683c29e5833a3a95a7489485c67e2affb0d"
CONFIG = D / "gpu-firmware.bootconfig"
KGSL = E5BT_CHECK["KGSL"]
TOOLS = E5BT_CHECK["TOOLS"]


def packed_image(header, payload):
    def pad(data):
        return data + bytes(-len(data) % 4096)

    return bytes(header) + b"".join(
        pad(payload[name]) for name in ("kernel", "ramdisk", "dtb")
    )


def main():
    base = BUILD["checked"](BASE, BASE_SHA)
    sections = BUILD["unpack"](base)
    e5bt_base = BUILD["checked"](E5BT_CHECK["IMAGE"], E5BT_IMAGE_SHA)
    original_archive = BUILD["unpack"](e5bt_base)["ramdisk"]
    archive, _, _ = E5BU_CHECK["checked_ramdisk"](
        sections["ramdisk"], original_archive
    )

    source_archive = WORK / "e5bu-base.cpio.gz"
    output_archive = WORK / "e5d0-base.cpio.gz"
    output_archive.unlink(missing_ok=True)
    source_archive.write_bytes(archive)
    spec = WORK / "replace-kgsl.json"
    spec.write_text(json.dumps({
        "replace": {KGSL.decode(): str(WORK / "msm_kgsl.ko")},
        "add_template": "fx3-early-adb",
    }, indent=2) + "\n")
    subprocess.run([
        "python3", TOOLS / "edit-initramfs.py", source_archive, output_archive, spec
    ], check=True)

    compressed = output_archive.read_bytes()
    compressed += bytes(-len(compressed) % 4)
    output_archive.write_bytes(compressed)

    ramdisk = WORK / "e5d0-initrd.gz"
    ramdisk.write_bytes(output_archive.read_bytes())
    subprocess.run([WORK / "bootconfig", "-a", CONFIG, ramdisk], check=True)

    header = bytearray(base[:4096])
    sections["ramdisk"] = ramdisk.read_bytes()
    struct.pack_into("<I", header, 16, len(sections["ramdisk"]))
    pending = WORK / IMAGE.name
    pending.write_bytes(packed_image(header, sections))

    proof, gate = runpy.run_path(str(D / "verify.py"))["verify"](pending)
    (D / "payload-readback.txt").write_text(proof)
    (D / "offline-gate.txt").write_text(gate)
    pending.replace(IMAGE)

    image_hash = BUILD["digest"](IMAGE.read_bytes())
    (D / "ALLOW_RUN").write_text(
        "E5D0 offline-gated temporary Find X3 candidate for PEDM00/OP4E5D, USB serial 7f95dee9.\n"
        f"{image_hash}  {IMAGE.name}\n"
        "One temporary boot after the operator reviews the package and resolves any active STOP_ALL_TESTS gate.\n"
        "No partition writes. No compiled stop (all 11 stages run) and disabled watchdog. Preserve the live reserve5 capture if a root path is available.\n"
        "Expected all 11 stages EXIT ret=0, full GMU boot, last_stage=11 and done_stage=11.\n"
    )

    files = [
        IMAGE, D / "ALLOW_RUN", D / "REPORT.md", D / "RUN-ONE-SHOT.md",
        D / "build.sh", D / "build-modules.sh", D / "pack.py", D / "verify.py",
        D / "patches/0006-kgsl-e5d0-stop0.patch", D / "stock-readonly.txt",
        D / "payload-readback.txt", D / "offline-gate.txt", CONFIG,
    ]
    sums = [
        f"{BUILD['digest'](path.read_bytes())}  {path.relative_to(D)}"
        for path in files
    ]
    (D / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    print(proof, end="")


if __name__ == "__main__":
    main()
