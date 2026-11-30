#!/usr/bin/env python3
"""Add one empty property to an FDT without decompiling/recompiling it.

The vendor DTB is edited structurally: a 12-byte FDT_PROP record with
len=0 is inserted immediately after the target node's BEGIN_NODE, and the
property name is appended to the strings block.  All other structure bytes
and string bytes are preserved bit-for-bit (shifted only by the insertion).
"""
from __future__ import annotations

import argparse
import hashlib
import struct
from pathlib import Path

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9


def u32(data: bytes, off: int) -> int:
    return struct.unpack_from(">I", data, off)[0]


def put_u32(buf: bytearray, off: int, value: int) -> None:
    struct.pack_into(">I", buf, off, value)


def read_cstr(data: bytes, off: int, end: int) -> tuple[str, int]:
    stop = data.find(b"\0", off, end)
    if stop < 0:
        raise ValueError(f"unterminated string at {off:#x}")
    return data[off:stop].decode("utf-8"), stop + 1


def header(data: bytes) -> dict[str, int]:
    if len(data) < 40 or u32(data, 0) != FDT_MAGIC:
        raise ValueError("not an FDT")
    vals = struct.unpack_from(">9I", data, 4)
    keys = ["totalsize", "off_dt_struct", "off_dt_strings", "off_mem_rsvmap",
            "version", "last_comp_version", "boot_cpuid_phys",
            "size_dt_strings", "size_dt_struct"]
    out = dict(zip(keys, vals))
    if out["totalsize"] != len(data):
        raise ValueError(f"totalsize {out['totalsize']} != file size {len(data)}")
    return out


def find_insert_pos(data: bytes, h: dict[str, int], target_path: str) -> int:
    pos = h["off_dt_struct"]
    end = pos + h["size_dt_struct"]
    stack: list[str] = []
    insert_at = None
    while pos + 4 <= end:
        token_pos = pos
        token = u32(data, pos)
        pos += 4
        if token == FDT_BEGIN_NODE:
            name, after = read_cstr(data, pos, end)
            pos = (after + 3) & ~3
            if not stack:
                path = "/"
            else:
                path = stack[-1].rstrip("/") + "/" + name
            stack.append(path)
            if path == target_path:
                insert_at = pos
        elif token == FDT_END_NODE:
            if not stack:
                raise ValueError("END_NODE with empty stack")
            stack.pop()
        elif token == FDT_PROP:
            length = u32(data, pos)
            pos += 8
            pos = (pos + length + 3) & ~3
        elif token == FDT_NOP:
            pass
        elif token == FDT_END:
            break
        else:
            raise ValueError(f"unknown FDT token {token:#x} at {token_pos:#x}")
    if insert_at is None:
        raise ValueError(f"node not found: {target_path}")
    if stack:
        raise ValueError("unbalanced FDT node stack")
    return insert_at


def add_empty_property(data: bytes, node_path: str, prop_name: str) -> tuple[bytes, dict]:
    h = header(data)
    insert_at = find_insert_pos(data, h, node_path)
    strings = data[h["off_dt_strings"]:h["off_dt_strings"] + h["size_dt_strings"]]
    needle = prop_name.encode() + b"\0"
    existing = strings.find(needle)
    if existing >= 0:
        nameoff = existing
        added_string = b""
    else:
        nameoff = len(strings)
        added_string = needle
    prop = struct.pack(">III", FDT_PROP, 0, nameoff)

    struct_start = h["off_dt_struct"]
    struct_end = struct_start + h["size_dt_struct"]
    strings_start = h["off_dt_strings"]
    strings_end = strings_start + h["size_dt_strings"]
    prefix = data[:insert_at]
    struct_tail = data[insert_at:struct_end]
    between = data[struct_end:strings_start]
    old_strings = data[strings_start:strings_end]
    tail = data[strings_end:]

    out = bytearray(prefix + prop + struct_tail + between + old_strings + added_string + tail)
    growth = len(prop) + len(added_string)
    put_u32(out, 4, h["totalsize"] + growth)
    put_u32(out, 12, h["off_dt_strings"] + len(prop))
    put_u32(out, 32, h["size_dt_strings"] + len(added_string))
    put_u32(out, 36, h["size_dt_struct"] + len(prop))
    result = bytes(out)
    meta = {
        "node": node_path,
        "property": prop_name,
        "insert_offset": insert_at,
        "property_record_bytes": len(prop),
        "string_added_bytes": len(added_string),
        "string_nameoff": nameoff,
        "old_sha256": hashlib.sha256(data).hexdigest(),
        "new_sha256": hashlib.sha256(result).hexdigest(),
        "old_totalsize": h["totalsize"],
        "new_totalsize": len(result),
    }
    nh = header(result)
    if nh["totalsize"] != len(result):
        raise AssertionError("new totalsize mismatch")
    return result, meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("node")
    ap.add_argument("property")
    args = ap.parse_args()
    data = args.input.read_bytes()
    out, meta = add_empty_property(data, args.node, args.property)
    args.output.write_bytes(out)
    print(hashlib.sha256(out).hexdigest(), str(args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
