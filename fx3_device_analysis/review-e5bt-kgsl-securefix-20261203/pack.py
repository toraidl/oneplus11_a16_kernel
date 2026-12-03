#!/usr/bin/env python3
"""Replace exactly the KGSL consumer and secure-buffer provider in E5BS."""

import json
import runpy
import subprocess
from pathlib import Path

D = Path(__file__).resolve().parent
CHECK = runpy.run_path(str(D / "scripts/verify-e5bt.py"))
BUILD = CHECK["BUILD"]


def main():
    work = D / "work"
    image = CHECK["IMAGE"]
    base = BUILD["checked"](CHECK["BASE"], CHECK["BASE_SHA"])
    payload = BUILD["unpack"](base)
    for key, data in payload.items():
        (work / f"base-{key}").write_bytes(data)

    ramdisk = work / "e5bt.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    spec = work / "e5bt-cpio.json"
    spec.write_text(json.dumps({
        "replace": {CHECK[key].decode(): str(work / name)
                    for key, name in (("KGSL", "msm_kgsl.ko"), ("SEC", "secure_buffer.ko"))},
        "add_template": "fx3-early-adb",
    }, indent=2) + "\n")
    subprocess.run(["python3", CHECK["TOOLS"] / "edit-initramfs.py",
                    work / "base-ramdisk", ramdisk, spec], check=True)
    cmdline = b"".join(BUILD["cmdline_fields"](base)).decode("ascii")
    pending = work / (image.name + ".pending")
    subprocess.run(["python3", D.parent / "exp-boot1/pack_boot.py", pending,
                    work / "base-kernel", ramdisk, work / "base-dtb", cmdline], check=True)

    proof, gate = CHECK["verify"](pending)
    (D / "offline-gate.txt").write_text(gate)
    (D / "payload-readback.txt").write_text(proof)
    pending.replace(image)
    listed = [image, work / "msm_kgsl.ko", work / "secure_buffer.ko", ramdisk,
              D / "offline-gate.txt", D / "payload-readback.txt", Path(__file__),
              D / "scripts/build-modules.sh", D / "scripts/verify-e5bt.py",
              *sorted((D / "patches").glob("*.patch"))]
    sums = [f"{BUILD['digest'](path.read_bytes())}  {path.relative_to(D)}" for path in listed]
    (D / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    (D / "ALLOW_RUN").write_text(
        "E5BT offline-gated temporary Find X3 candidate for PEDM00/OP4E5D, USB serial 7f95dee9.\n"
        + sums[0] + "\n"
        "One temporary boot after the operator reviews this package and resolves the active "
        "STOP_ALL_TESTS gate. The compiled stop_stage is 2 and wdt_sec is 0. "
        "No partition writes. Preserve the first reserve5 result.\n"
    )
    print(proof, end="")


if __name__ == "__main__":
    main()
