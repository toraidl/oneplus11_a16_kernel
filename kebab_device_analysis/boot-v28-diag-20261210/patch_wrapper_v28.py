#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Reproduce `wrapper_v28_diag_init` from the shipped v26-diag wrapper.

The v26 pure-bypass PID-1 wrapper is known-good on this device, and its
10-second `sh -c` snapshot command is a single NUL-terminated string
constant at file offset 933 (453 bytes). Recompiling is unnecessary: this
script overwrites that constant in place with the v28 capture list and
zero-pads the remainder, so the rest of the proven binary is untouched.

Usage:
    python3 patch_wrapper_v28.py <v26-diag.img> <out-init>
"""

import struct
import sys
import zlib
from pathlib import Path

PAGE = 4096
OLD_OFF = 933
OLD_LEN = 453
OLD_PREFIX = b"echo '---PROPS---'"

# 373 bytes (<= 453): every section is independently delimited so a
# missing file/debugfs mount cannot abort the rest of the probe.
NEW_CMD = (
    "mount -t debugfs none /sys/kernel/debug;"
    "echo ---D---;cat /sys/kernel/debug/devices_deferred;"
    "echo ---E---;ls /sys/class/extcon /sys/class/udc;"
    "cd /sys/bus/platform/drivers;ls | grep -Ei 'dwc3|ssphy|hsphy|smb5|pdphy|eud';"
    "echo ---S---;"
    "for p in $(pidof surfaceflinger) $(pidof vendor.qti.hardware.display.composer-service);"
    "do echo P=$p;cat /proc/$p/wchan;cat /proc/$p/stack;done"
).encode()


def align(val: int, page: int = PAGE) -> int:
    return (val + page - 1) & ~(page - 1)


def extract_init(image: Path) -> bytes:
    blob = image.read_bytes()
    ksize = struct.unpack("<I", blob[8:12])[0]
    rsize = struct.unpack("<I", blob[16:20])[0]
    off = PAGE + align(ksize, PAGE)
    dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
    cpio = dec.decompress(blob[off : off + rsize])
    pos = 0
    while pos + 110 <= len(cpio):
        fields = [int(cpio[pos + 6 + i * 8 : pos + 14 + i * 8], 16) for i in range(13)]
        size, nsize = fields[6], fields[11]
        name = cpio[pos + 110 : pos + 110 + nsize - 1]
        data_start = align(pos + 110 + nsize, 4)
        data = cpio[data_start : data_start + size]
        pos = align(data_start + size, 4)
        if name == b"TRAILER!!!":
            break
        if name == b"init":
            return data
    raise SystemExit("init not found in ramdisk")


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    src = extract_init(Path(sys.argv[1]))
    old = src[OLD_OFF : OLD_OFF + OLD_LEN]
    if not old.startswith(OLD_PREFIX):
        raise SystemExit(
            f"unexpected wrapper layout at {OLD_OFF}: {old[:24]!r}"
        )
    if len(NEW_CMD) > OLD_LEN:
        raise SystemExit(f"new command too long: {len(NEW_CMD)} > {OLD_LEN}")
    patched = bytearray(src)
    patched[OLD_OFF : OLD_OFF + OLD_LEN] = NEW_CMD + b"\x00" * (OLD_LEN - len(NEW_CMD))
    out = Path(sys.argv[2])
    out.write_bytes(bytes(patched))
    if NEW_CMD not in out.read_bytes() or OLD_PREFIX in out.read_bytes():
        raise SystemExit("patch verification failed")
    print(f"wrote {out} ({len(patched)} bytes) cmd_len={len(NEW_CMD)}")


if __name__ == "__main__":
    main()
