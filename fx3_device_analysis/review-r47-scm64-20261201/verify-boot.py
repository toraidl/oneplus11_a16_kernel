#!/usr/bin/env python3
"""Check the r47 boot-v2 payloads and padding against their input files."""

from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import sys

if len(sys.argv) != 6:
    sys.exit("usage: verify-boot.py BOOT IMAGE RAMDISK DTB CMDLINE")

boot, kernel, ramdisk, dtb, cmdline = map(Path, sys.argv[1:])
image = boot.read_bytes()

def u32(offset):
    return unpack_from("<I", image, offset)[0]

def u64(offset):
    return unpack_from("<Q", image, offset)[0]

def require(condition, message):
    if not condition:
        sys.exit(message)

page = u32(36)
require(image[:8] == b"ANDROID!" and page == 4096 and u32(40) == 2,
        "bad Android boot v2 header")
require(u32(12) == 0x8000 and u32(20) == 0x01000000
        and u32(32) == 0x100 and u64(1652) == 0x1f00000,
        "bad boot load address")
require(u32(24) == 0 and u32(1632) == 0 and u64(1636) == 0 and u32(1644) == 1660,
        "unexpected second stage, recovery DTBO, or header size")
expected_cmdline = cmdline.read_bytes().rstrip(b"\n")
actual_cmdline = image[64:576] + image[608:1632]
require(actual_cmdline == expected_cmdline.ljust(1536, b"\0"), "command line mismatch")
require(not any(image[1660:page]), "nonzero header padding")
print(f"Android boot v2, page={page}, cmdline bytes={len(expected_cmdline)} "
      f"sha256={sha256(expected_cmdline).hexdigest()}")

offset = page
for size, path in ((u32(8), kernel), (u32(16), ramdisk), (u32(1648), dtb)):
    data = image[offset:offset + size]
    require(size == len(data) and data == path.read_bytes(), f"payload mismatch: {path.name}")
    print(f"{path.name}: offset={offset} size={size} sha256={sha256(data).hexdigest()}")
    end = offset + size
    offset = (end + page - 1) // page * page
    require(not any(image[end:offset]), f"nonzero padding: {path.name}")
require(offset == len(image), "incorrect total image length")
print(f"{boot.name}: size={len(image)} sha256={sha256(image).hexdigest()}")
