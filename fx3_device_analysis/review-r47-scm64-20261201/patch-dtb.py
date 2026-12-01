#!/usr/bin/env python3
"""Apply the one-byte SCM opt-in to the hash-pinned Find X3 vendor DTB."""

from hashlib import sha256
from pathlib import Path
import sys

ORIGINAL = "f7686af17a972b6d91ce7e6ef84457fe879d3985b72184067c2c1f7e4ef05786"
PATCHED = "d4843adb956eb8880aa2e531429fe99f6a1adae2976eaead022d027b2b54ea9b"
OLD = b"qcom,scm\0"
NEW = b"qcom,scx\0"

if len(sys.argv) != 3:
    sys.exit("usage: patch-dtb.py INPUT OUTPUT")
source = Path(sys.argv[1]).read_bytes()
if sha256(source).hexdigest() != ORIGINAL or source.count(OLD) != 1:
    sys.exit("input does not match the expected original DTB")
patched = source.replace(OLD, NEW, 1)
if sha256(patched).hexdigest() != PATCHED:
    sys.exit("output does not match the tested no-match DTB")
with Path(sys.argv[2]).open("xb") as out:
    out.write(patched)
print(f"One byte changed at offset {source.index(OLD) + OLD.index(b'm'):#x}")
print(f"DTB readback target sha256 {PATCHED}")
