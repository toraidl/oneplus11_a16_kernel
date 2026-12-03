#!/usr/bin/env python3
"""Build E5BU from E5BT with one firmware search path supplied by bootconfig."""

import struct
import subprocess

from verify import (
    BASE, BASE_SHA, BUILD, CONFIG, D, IMAGE, OLD_FW_TOKEN, WORK,
    packed_image, require, verify,
)


def main():
    base = BUILD["checked"](BASE, BASE_SHA)
    payload = BUILD["unpack"](base)
    header = bytearray(base[:4096])
    primary = bytes(header[64:576]).rstrip()
    primary += b" bootconfig"
    require(len(primary) < 512, "no room for bootconfig in primary cmdline")
    header[64:576] = primary.ljust(512, b" ")

    extra = bytes(header[608:1632])
    require(extra.startswith(OLD_FW_TOKEN + b" "), "unexpected E5BT firmware token")
    header[608:1632] = b" " * len(OLD_FW_TOKEN) + extra[len(OLD_FW_TOKEN):]

    ramdisk = WORK / "initrd.gz"
    ramdisk.write_bytes(payload["ramdisk"])
    subprocess.run([WORK / "bootconfig", "-a", CONFIG, ramdisk], check=True)
    payload["ramdisk"] = ramdisk.read_bytes()
    struct.pack_into("<I", header, 16, len(payload["ramdisk"]))
    pending = WORK / IMAGE.name
    pending.write_bytes(packed_image(header, payload))
    proof, gate = verify(pending)
    (D / "payload-readback.txt").write_text(proof)
    (D / "offline-gate.txt").write_text(gate)
    pending.replace(IMAGE)

    files = [IMAGE, CONFIG, D / "build.sh", D / "pack.py", D / "verify.py",
             D / "stock-firmware-readonly.txt", D / "payload-readback.txt", D / "offline-gate.txt"]
    sums = [f"{BUILD['digest'](path.read_bytes())}  {path.name}" for path in files]
    (D / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    (D / "ALLOW_RUN").write_text(
        "E5BU offline-gated temporary Find X3 candidate for PEDM00/OP4E5D, USB serial 7f95dee9.\n"
        + sums[0] + "\n"
        "One temporary boot requires review and resolution of any active STOP_ALL_TESTS gate.\n"
        "Keep stop_stage=2 and wdt_sec=0. Preserve the first reserve5 result.\n"
        "Expected: stage 1 EXIT ret=0, stage 2 STOP, done_stage=1.\n"
    )
    print(proof, end="")


if __name__ == "__main__":
    main()
