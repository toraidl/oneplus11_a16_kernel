#!/usr/bin/env python3
"""Repack the touch candidate without oplus_project.ko (it BUGs in remove_proc_entry
and stock init abort()s on any module load failure)."""
import gzip, hashlib, runpy, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "review-battery-20261204/slice-battery-stage2/pack-battery-stage2.py"
B = runpy.run_path(str(BASE))
sha = B["sha"]; split_footer = B["split_footer"]
EDIT = B["EDIT"]
LOAD = B["LOAD_MEMBER"].encode()
DROP = sys.argv[1:] or ["oplus_project.ko"]
SRC = HERE / "boot.img"
OUT = HERE / ("boot-noglue.img" if len(DROP) > 1 else "boot-noproject.img")

raw = SRC.read_bytes()
checked = B["BUILD"]["checked"](SRC, hashlib.sha256(raw).hexdigest())
parts = B["BUILD"]["unpack"](checked)
archive, footer = split_footer(parts["ramdisk"])
entries = list(B["edit_entries"](gzip.decompress(archive)))
writer = runpy.run_path(str(EDIT))["record"]

out = []
removed = None
for name, fields, data, rec in entries:
    if name == LOAD:
        dropset = {d.encode() for d in DROP}
        lines = [l for l in data.split(b"\n") if l.strip() and l.strip() not in dropset]
        newdata = b"\n".join(lines) + b"\n"
        removed = len(data.split(b"\n")) - len(newdata.split(b"\n"))
        out.append(writer(fields, name, newdata))
    else:
        out.append(rec)

ram = gzip.compress(b"".join(out), compresslevel=9, mtime=0)
ram += bytes(-len(ram) % 4)
root = ram + footer
header = bytearray(raw[:4096])
struct.pack_into("<I", header, 16, len(root))
pad = lambda b: b + bytes(-len(b) % 4096)
packed = header + pad(parts["kernel"]) + pad(root) + pad(parts["dtb"])
OUT.write_bytes(packed)
(OUT.with_suffix(".sha256")).write_text(f"{sha(packed)}  {OUT.name}\n")
print(f"dropped {DROP} ({removed} row delta), {len(packed)} bytes, sha256 {sha(packed)}")
