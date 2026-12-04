#!/usr/bin/env python3
"""Replace one CPIO member inside the touch candidate, keeping everything else byte-identical."""
import gzip, hashlib, runpy, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
B = runpy.run_path(str(HERE.parent / "review-battery-20261204/slice-battery-stage2/pack-battery-stage2.py"))
sha = B["sha"]; split_footer = B["split_footer"]
writer = runpy.run_path(str(B["EDIT"]))["record"]

src, member, replacement, out = sys.argv[1:5]
SRC, OUT = Path(src), Path(out)
MEMBER = member.encode()
NEW = Path(replacement).read_bytes()

raw = SRC.read_bytes()
checked = B["BUILD"]["checked"](SRC, hashlib.sha256(raw).hexdigest())
parts = B["BUILD"]["unpack"](checked)
archive, footer = split_footer(parts["ramdisk"])
entries = list(B["edit_entries"](gzip.decompress(archive)))

recs, hit = [], 0
for name, fields, data, rec in entries:
    if name == MEMBER:
        hit += 1
        recs.append(writer(fields, name, NEW))
    else:
        recs.append(rec)
assert hit == 1, f"expected one {member}, found {hit}"

ram = gzip.compress(b"".join(recs), compresslevel=9, mtime=0)
ram += bytes(-len(ram) % 4)
root = ram + footer
header = bytearray(raw[:4096])
struct.pack_into("<I", header, 16, len(root))
pad = lambda b: b + bytes(-len(b) % 4096)
packed = header + pad(parts["kernel"]) + pad(root) + pad(parts["dtb"])
OUT.write_bytes(packed)
print(f"replaced {member} ({len(NEW)} bytes) -> {OUT.name} {len(packed)} bytes sha256 {sha(packed)}")
