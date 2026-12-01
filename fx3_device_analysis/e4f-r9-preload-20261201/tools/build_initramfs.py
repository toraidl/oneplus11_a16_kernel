#!/usr/bin/env python3
"""Build a deterministic newc archive from the pinned E4 archive.

Only the archive name `init` is changed to `init.stock`; its data and metadata
are retained. A new static wrapper is appended as `init`.
"""
import argparse
import gzip
import json
import struct
from pathlib import Path

HEADER_LEN = 110
FIELDS = 13
TRAILER = "TRAILER!!!"


def align4(n):
    return (n + 3) & ~3


def read_newc(blob):
    entries = []
    off = 0
    while True:
        if off + HEADER_LEN > len(blob):
            raise ValueError(f"truncated cpio header at {off}")
        hdr = blob[off:off + HEADER_LEN]
        if hdr[:6] != b"070701":
            raise ValueError(f"unsupported cpio magic at {off}: {hdr[:6]!r}")
        vals = [int(hdr[6 + i * 8:14 + i * 8], 16) for i in range(FIELDS)]
        namesize, filesize = vals[11], vals[6]
        name_start = off + HEADER_LEN
        name_end = name_start + namesize
        if namesize < 1 or name_end > len(blob):
            raise ValueError(f"bad name length at {off}")
        raw_name = blob[name_start:name_end]
        if raw_name[-1:] != b"\0":
            raise ValueError(f"unterminated name at {off}")
        name = raw_name[:-1].decode("utf-8", "surrogateescape")
        data_start = align4(name_end)
        data_end = data_start + filesize
        if data_end > len(blob):
            raise ValueError(f"truncated data for {name!r}")
        data = blob[data_start:data_end]
        entries.append({"name": name, "fields": vals, "data": data})
        off = align4(data_end)
        if name == TRAILER:
            if off != len(blob) and any(blob[off:]):
                raise ValueError("nonzero bytes after TRAILER!!!")
            return entries


def pack_entry(name, fields, data):
    nb = name.encode("utf-8", "surrogateescape") + b"\0"
    f = list(fields)
    f[6] = len(data)
    f[11] = len(nb)
    header = b"070701" + b"".join(f"{v & 0xffffffff:08x}".encode("ascii") for v in f)
    out = bytearray(header)
    out.extend(nb)
    out.extend(b"\0" * (align4(len(out)) - len(out)))
    out.extend(data)
    out.extend(b"\0" * (align4(len(out)) - len(out)))
    return bytes(out)


def build(stock_path, wrapper_path, out_cpio, out_gz):
    entries = read_newc(Path(stock_path).read_bytes())
    names = [e["name"] for e in entries]
    if names.count("init") != 1:
        raise ValueError(f"expected one `init` entry, found {names.count('init')}")
    if "init.stock" in names:
        raise ValueError("stock archive already contains init.stock")
    stock = next(e for e in entries if e["name"] == "init")
    stock_sha = __import__("hashlib").sha256(stock["data"]).hexdigest()
    max_ino = max(e["fields"][0] for e in entries)
    wrapper = Path(wrapper_path).read_bytes()

    result = bytearray()
    wrapper_fields = None
    for e in entries:
        if e["name"] == TRAILER:
            continue
        name = "init.stock" if e["name"] == "init" else e["name"]
        result.extend(pack_entry(name, e["fields"], e["data"]))
        if e["name"] == "init":
            wrapper_fields = list(e["fields"])
    if wrapper_fields is None:
        raise ValueError("could not locate stock init metadata")
    wrapper_fields[0] = max_ino + 1
    wrapper_fields[1] = (wrapper_fields[1] & 0o7777) | 0o100000
    wrapper_fields[2] = 0
    wrapper_fields[3] = 0
    wrapper_fields[4] = 1
    wrapper_fields[5] = 0
    wrapper_fields[7] = wrapper_fields[8] = 0
    wrapper_fields[9] = wrapper_fields[10] = 0
    result.extend(pack_entry("init", wrapper_fields, wrapper))
    trailer_fields = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(TRAILER) + 1, 0]
    result.extend(pack_entry(TRAILER, trailer_fields, b""))

    out_cpio = Path(out_cpio)
    out_gz = Path(out_gz)
    out_cpio.parent.mkdir(parents=True, exist_ok=True)
    out_gz.parent.mkdir(parents=True, exist_ok=True)
    out_cpio.write_bytes(result)
    out_gz.write_bytes(gzip.compress(bytes(result), compresslevel=9, mtime=0))

    # Read back the exact output bytes and assert the required entry changes.
    check = read_newc(out_cpio.read_bytes())
    by_name = {e["name"]: e for e in check}
    import hashlib
    if hashlib.sha256(by_name["init.stock"]["data"]).hexdigest() != stock_sha:
        raise AssertionError("renamed init payload changed")
    if by_name["init"]["data"] != wrapper:
        raise AssertionError("wrapper payload changed during archive build")
    return {
        "input": str(stock_path),
        "output_cpio": str(out_cpio),
        "output_gzip": str(out_gz),
        "stock_init_sha256": stock_sha,
        "wrapper_sha256": hashlib.sha256(wrapper).hexdigest(),
        "entries": len(check) - 1,
        "cpio_size": len(result),
        "gzip_size": out_gz.stat().st_size,
        "gzip_mtime": 0,
        "only_entry_additions_and_rename": True,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stock_cpio")
    ap.add_argument("wrapper")
    ap.add_argument("out_cpio")
    ap.add_argument("out_gz")
    ap.add_argument("--json", dest="json_path")
    args = ap.parse_args()
    result = build(args.stock_cpio, args.wrapper, args.out_cpio, args.out_gz)
    serialized = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.json_path:
        Path(args.json_path).write_text(serialized)
    print(serialized, end="")


if __name__ == "__main__":
    main()
