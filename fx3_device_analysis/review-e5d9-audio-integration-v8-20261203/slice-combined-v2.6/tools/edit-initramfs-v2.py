#!/usr/bin/env python3
"""Rewrite selected entries of a newc initramfs, keeping every other record
byte-identical.

usage: edit-initramfs.py BASE.cpio.gz OUT.cpio.gz SPEC.json

SPEC: {"replace": {"lib/modules/5.15/x": "/abs/file", ...},
       "add":     {"lib/modules/5.15/y": "/abs/file", ...},
       "add_template": "lib/modules/5.15/<existing entry to clone metadata>"}
Added entries are inserted before TRAILER!!! with fresh inode numbers and the
template's mode/uid/gid/mtime/dev fields.
"""
import gzip
import json
import stat
import sys
from pathlib import Path


def align4(n):
    return (n + 3) & ~3


def entries(raw):
    pos = 0
    while True:
        if raw[pos:pos + 6] != b"070701":
            raise ValueError(f"expected newc at {pos}")
        fields = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        name_stop = pos + 110 + fields[11]
        name = raw[pos + 110:name_stop - 1]
        if raw[name_stop - 1] != 0 or not name:
            raise ValueError("bad name")
        content = align4(name_stop)
        end = align4(content + fields[6])
        if end > len(raw):
            raise ValueError("truncated entry")
        yield name, fields, raw[content:content + fields[6]], raw[pos:end]
        pos = end
        if name == b"TRAILER!!!":
            if any(raw[pos:]):
                raise ValueError("unexpected trailing data")
            return


def record(fields, name, data):
    fields = fields.copy()
    name += b"\0"
    fields[6], fields[11] = len(data), len(name)
    prefix = b"070701" + b"".join(f"{v:08x}".encode() for v in fields) + name
    prefix += b"\0" * (align4(len(prefix)) - len(prefix))
    return prefix + data + b"\0" * (align4(len(data)) - len(data))


def main():
    base, out, spec_path = map(Path, sys.argv[1:])
    spec = json.loads(spec_path.read_text())
    replace = {k.encode(): Path(v).read_bytes() for k, v in spec.get("replace", {}).items()}
    add = {k.encode(): Path(v).read_bytes() for k, v in spec.get("add", {}).items()}
    original = list(entries(gzip.decompress(base.read_bytes())))
    names = [n for n, *_ in original]
    for n in replace:
        if names.count(n) != 1:
            raise ValueError(f"replace target {n!r} not unique/present")
    for n in add:
        if n in names:
            raise ValueError(f"add target {n!r} already present")
    template = {n: f for n, f, _, _ in original}[spec["add_template"].encode()]
    add_mode = {name.encode(): int(mode) for name, mode in spec.get("add_mode", {}).items()}
    inode = 1 + max(f[0] for _, f, _, _ in original)
    out_records = []
    for name, fields, _, rec in original:
        if name in replace:
            if not stat.S_ISREG(fields[1]) or fields[4] != 1:
                raise ValueError(f"unsafe metadata for {name!r}")
            rec = record(fields, name, replace[name])
        elif name == b"TRAILER!!!":
            for an, data in add.items():
                f = template.copy()
                f[0] = inode
                if an in add_mode:
                    f[1] = stat.S_IFMT(f[1]) | (add_mode[an] & 0o7777)
                inode += 1
                out_records.append(record(f, an, data))
        out_records.append(rec)
    result = b"".join(out_records)
    parsed = list(entries(result))
    touched = set(replace) | set(add)
    if [x for x in original if x[0] not in touched] != [x for x in parsed if x[0] not in touched]:
        raise ValueError("unrelated CPIO entries changed")
    got = {n: d for n, _, d, _ in parsed}
    for n, data in {**replace, **add}.items():
        if got.get(n) != data:
            raise ValueError(f"readback failed for {n!r}")
    with out.open("xb") as output, gzip.GzipFile(fileobj=output, mode="wb", mtime=0, filename="") as gz:
        gz.write(result)
    print(f"entries {len(original)} -> {len(parsed)}; replaced {len(replace)}, added {len(add)}")


if __name__ == "__main__":
    main()
