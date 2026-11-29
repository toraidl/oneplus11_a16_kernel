#!/usr/bin/env python3
"""Add the driver-supported PM8150B compatible to the SMB5 DT node."""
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
TARGET_PARENT = "qcom,pm8150b@2"
TARGET_NODE = "qcom,qpnp-smb5"
SUPPORTED = b"qcom,pm8150-smb5"
GENERIC = b"qcom,qpnp-smb5"


def align4(value: int) -> int:
    return (value + 3) & ~3


def patch(data: bytes) -> tuple[bytes, bool]:
    if len(data) < 40:
        raise ValueError("DTB is shorter than the FDT header")
    fields = list(struct.unpack_from(">10I", data, 0))
    (magic, total, off_struct, off_strings, _off_rsv, _version, _last_comp,
     _boot_cpu, size_strings, size_struct) = fields
    if magic != FDT_MAGIC:
        raise ValueError(f"invalid FDT magic 0x{magic:08x}")
    if total > len(data) or off_struct + size_struct > total or off_strings + size_strings > total:
        raise ValueError("FDT header contains out-of-bounds block offsets")
    strings = data[off_strings:off_strings + size_strings]

    def string_at(offset: int) -> str:
        if offset >= len(strings):
            raise ValueError(f"FDT string offset {offset} is out of bounds")
        end = strings.find(b"\0", offset)
        if end < 0:
            raise ValueError("unterminated FDT property name")
        return strings[offset:end].decode("ascii", errors="strict")

    pos = off_struct
    struct_end = off_struct + size_struct
    nodes: list[str] = []
    found: list[tuple[int, int, bytes, list[str]]] = []
    while pos + 4 <= struct_end:
        token_pos = pos
        token = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        if token == FDT_BEGIN_NODE:
            end = data.find(b"\0", pos, struct_end)
            if end < 0:
                raise ValueError("unterminated FDT node name")
            nodes.append(data[pos:end].decode("ascii", errors="strict"))
            pos = align4(end + 1)
        elif token == FDT_END_NODE:
            if not nodes:
                raise ValueError("unbalanced FDT_END_NODE")
            nodes.pop()
        elif token == FDT_PROP:
            if pos + 8 > struct_end:
                raise ValueError("truncated FDT property header")
            length, name_offset = struct.unpack_from(">II", data, pos)
            value_pos = pos + 8
            value_end = value_pos + length
            padded_end = value_pos + align4(length)
            if value_end > struct_end or padded_end > struct_end:
                raise ValueError("FDT property exceeds structure block")
            prop_name = string_at(name_offset)
            if prop_name == "compatible" and nodes[-1:] == [TARGET_NODE] and TARGET_PARENT in nodes:
                values = data[value_pos:value_end].rstrip(b"\0").split(b"\0")
                found.append((token_pos, value_pos, data[value_pos:value_end], list(nodes)))
            pos = padded_end
        elif token == FDT_NOP:
            continue
        elif token == FDT_END:
            break
        else:
            raise ValueError(f"unknown FDT token 0x{token:08x} at {token_pos}")

    if len(found) != 1:
        raise ValueError(f"expected one PM8150B SMB5 compatible property, found {len(found)}")
    token_pos, value_pos, old_value, node_path = found[0]
    compat = old_value.rstrip(b"\0").split(b"\0")
    if "qcom,pm8150b@2" not in node_path:
        raise ValueError("target SMB5 node is not under the PM8150B PMIC")
    if SUPPORTED in compat:
        if GENERIC not in compat:
            raise ValueError("supported compatible exists but generic compatible was lost")
        return data, False
    if compat != [GENERIC]:
        raise ValueError(f"unexpected SMB5 compatible list: {compat!r}")

    new_value = SUPPORTED + b"\0" + GENERIC + b"\0"
    old_padded_end = value_pos + align4(len(old_value))
    new_block = bytearray(data[:value_pos] + new_value + bytes(align4(len(new_value)) - len(new_value))
                          + data[old_padded_end:])
    struct.pack_into(">I", new_block, token_pos + 4, len(new_value))
    delta = align4(len(new_value)) - align4(len(old_value))
    if delta < 0:
        raise ValueError("unexpected shrinking of compatible property")
    fields[1] += delta
    fields[3] += delta
    fields[9] += delta
    struct.pack_into(">10I", new_block, 0, *fields)
    if fields[1] > len(new_block):
        raise ValueError("patched DTB total size exceeds output")
    return bytes(new_block), True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    original = args.input.read_bytes()
    patched, changed = patch(original)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(patched)
    print(f"changed={int(changed)} input_sha256={hashlib.sha256(original).hexdigest()} "
          f"output_sha256={hashlib.sha256(patched).hexdigest()} bytes={len(patched)}")


if __name__ == "__main__":
    main()
