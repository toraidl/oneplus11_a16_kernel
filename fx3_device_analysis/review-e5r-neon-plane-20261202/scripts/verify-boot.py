#!/usr/bin/env python3
"""Read back an Android boot v2 image and verify every payload byte-for-byte.

usage: verify-boot.py IMAGE KERNEL RAMDISK DTB CMDLINE_FILE REFERENCE_IMG
Header bytes must equal REFERENCE_IMG except the kernel/ramdisk/dtb size fields.
(Stage C copy: the dtb_size field at 1648 may differ because the DTB is patched.)
"""
import hashlib
import re
import struct
import sys
from pathlib import Path

image, kernel, ramdisk, dtb, cmdline, reference = map(Path, sys.argv[1:])
data, ref = image.read_bytes(), reference.read_bytes()
sha = lambda b: hashlib.sha256(b).hexdigest()

assert data[:8] == b"ANDROID!", "magic"
page, version = struct.unpack_from("<II", data, 36)
assert (page, version) == (4096, 2), (page, version)
want = cmdline.read_bytes().rstrip(b"\n")
got = (data[64:576] + data[608:1632]).split(b"\0", 1)[0]
assert got == want, "cmdline"
print(f"header: magic=ANDROID! page={page} version={version} cmdline_len={len(got)} cmdline_sha256={sha(got)}")
diff = [i for i in range(4096) if data[i] != ref[i] and not (8 <= i < 12 or 16 <= i < 20 or 1648 <= i < 1652)]
assert not diff, f"header differs from reference outside size fields at {diff[:8]}"
print(f"header: identical to {reference.name} except kernel/ramdisk/dtb size fields")

offset = page
for label, item, field in (("kernel", kernel, 8), ("ramdisk", ramdisk, 16), ("dtb", dtb, 1648)):
    size, = struct.unpack_from("<I", data, field)
    blob = item.read_bytes()
    payload = data[offset:offset + size]
    assert size == len(blob) and payload == blob, label
    pad = data[offset + size:offset + ((size + page - 1) & ~(page - 1))]
    assert not any(pad), f"{label} padding"
    print(f"{label}: offset={offset} size={size} sha256={sha(payload)} == {item.name} (byte-for-byte), padding zero")
    if label == "kernel":
        banner = lambda b: re.search(rb"Linux version [0-9][ -~]+", b).group(0).decode()
        assert banner(payload) == banner(blob)
        print(f"kernel banner: {banner(payload)}")
    offset += (size + page - 1) & ~(page - 1)
assert offset == len(data), (offset, len(data))
print(f"total: {len(data)} bytes, sha256={sha(data)}")
