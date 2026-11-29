#!/usr/bin/env python3
"""Precisely add the DTBO-compatible SMB5 OF match to a pinned module ELF."""
from __future__ import annotations

import argparse
import hashlib
import struct
from pathlib import Path

EXPECTED_INPUT_SHA256 = "3fa11abb11d65f17b7305a33d928c09d363e34eba0bcce1397947797b7cbf126"
TARGET_NAME = b"match_table"
ENTRY_SIZE = 200  # struct of_device_id: 32-byte name + 32-byte type + 128-byte compatible + 8-byte data
ENTRY_COUNT = 5  # four source entries and the zero sentinel
COMPAT_OFFSET = 64
COMPAT_SIZE = 128
DATA_OFFSET = 192
EXPECTED_COMPATIBLES = (
    b"qcom,pm8150-smb5",
    b"qcom,pm7250b-smb5",
    b"qcom,pm6150-smb5",
    b"qcom,pmi632-smb5",
)
NEW_COMPATIBLE = b"qcom,qpnp-smb5"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def c_string(buf: bytes) -> bytes:
    end = buf.find(b"\0")
    if end < 0:
        raise ValueError("expected NUL-terminated string in ELF table")
    if any(buf[end + 1:]):
        raise ValueError("unexpected nonzero bytes after string in fixed-width field")
    return buf[:end]


def locate_match_table(data: bytes) -> tuple[int, int, bytes]:
    if len(data) < 64 or data[:4] != b"\x7fELF":
        raise ValueError("input is not an ELF file")
    if data[4] != 2 or data[5] != 1:
        raise ValueError("expected ELF64 little-endian input")
    e_type, e_machine = struct.unpack_from("<HH", data, 16)
    if e_type != 1 or e_machine != 183:
        raise ValueError(f"expected AArch64 ET_REL module, got type={e_type} machine={e_machine}")
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 58)
    if e_shentsize != 64 or not e_shnum or e_shstrndx >= e_shnum:
        raise ValueError("unexpected ELF section-header geometry")
    if e_shoff + e_shentsize * e_shnum > len(data):
        raise ValueError("ELF section-header table exceeds input")

    sections = [struct.unpack_from("<IIQQQQIIQQ", data, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    shstr = sections[e_shstrndx]
    shstr_data = data[shstr[4]:shstr[4] + shstr[5]]

    def section_name(offset: int) -> bytes:
        end = shstr_data.find(b"\0", offset)
        if offset >= len(shstr_data) or end < 0:
            raise ValueError("invalid ELF section name offset")
        return shstr_data[offset:end]

    rodata_index = next((i for i, sec in enumerate(sections) if section_name(sec[0]) == b".rodata"), None)
    if rodata_index is None:
        raise ValueError("ELF has no .rodata section")
    rodata = sections[rodata_index]
    rodata_off, rodata_size, rodata_addr = rodata[4], rodata[5], rodata[3]

    matches: list[tuple[int, int]] = []
    for symsec in sections:
        if symsec[1] != 2:  # SHT_SYMTAB
            continue
        if symsec[9] != 24 or symsec[6] >= e_shnum:
            raise ValueError("unexpected ELF symbol-table geometry")
        strsec = sections[symsec[6]]
        strtab = data[strsec[4]:strsec[4] + strsec[5]]
        for off in range(symsec[4], symsec[4] + symsec[5], symsec[9]):
            st_name, st_info, _other, st_shndx, st_value, st_size = struct.unpack_from("<IBBHQQ", data, off)
            if st_name >= len(strtab):
                raise ValueError("ELF symbol name offset is out of bounds")
            end = strtab.find(b"\0", st_name)
            if end < 0:
                raise ValueError("unterminated ELF symbol name")
            if strtab[st_name:end] != TARGET_NAME:
                continue
            if (st_info & 0x0F) != 1 or st_shndx != rodata_index or st_size != ENTRY_SIZE * ENTRY_COUNT:
                raise ValueError("match_table symbol has unexpected type, section, or size")
            file_off = rodata_off + st_value - rodata_addr
            if file_off < rodata_off or file_off + st_size > rodata_off + rodata_size:
                raise ValueError("match_table symbol exceeds .rodata")
            matches.append((file_off, st_size))
    if len(matches) != 1:
        raise ValueError(f"expected one match_table symbol, found {len(matches)}")
    return matches[0][0], matches[0][1], bytes(data[rodata_off:rodata_off + rodata_size])


def validate_table(data: bytes, table_off: int) -> None:
    for i, expected in enumerate(EXPECTED_COMPATIBLES):
        entry = data[table_off + i * ENTRY_SIZE:table_off + (i + 1) * ENTRY_SIZE]
        if any(entry[:COMPAT_OFFSET]):
            raise ValueError(f"match_table[{i}] name/type fields are unexpectedly populated")
        actual = c_string(entry[COMPAT_OFFSET:COMPAT_OFFSET + COMPAT_SIZE])
        if actual != expected:
            raise ValueError(f"match_table[{i}] compatible mismatch: {actual!r} != {expected!r}")
    sentinel = data[table_off + ENTRY_SIZE * 4:table_off + ENTRY_SIZE * 5]
    if any(sentinel):
        raise ValueError("match_table sentinel is not zero")
    pm8150b_data = data[table_off + DATA_OFFSET:table_off + DATA_OFFSET + 8]
    if pm8150b_data != bytes(8):
        raise ValueError(f"PM8150B match data is not enum value 0: {pm8150b_data.hex()}")


def patch(data: bytes) -> tuple[bytes, int]:
    digest = sha(data)
    if digest != EXPECTED_INPUT_SHA256:
        raise ValueError(f"unrecognized SMB5 module SHA256 {digest}; expected {EXPECTED_INPUT_SHA256}")
    table_off, table_size, _rodata = locate_match_table(data)
    validate_table(data, table_off)
    field_off = table_off + COMPAT_OFFSET
    field = NEW_COMPATIBLE + b"\0" + bytes(COMPAT_SIZE - len(NEW_COMPATIBLE) - 1)
    out = bytearray(data)
    before_data = bytes(out[table_off + DATA_OFFSET:table_off + DATA_OFFSET + 8])
    out[field_off:field_off + COMPAT_SIZE] = field
    if bytes(out[table_off + DATA_OFFSET:table_off + DATA_OFFSET + 8]) != before_data:
        raise ValueError("PM8150B match data changed unexpectedly")
    out_off, out_size, _ = locate_match_table(bytes(out))
    if out_off != table_off or out_size != table_size:
        raise ValueError("output match_table geometry changed")
    out_entry = out[out_off:out_off + ENTRY_SIZE]
    if c_string(out_entry[COMPAT_OFFSET:COMPAT_OFFSET + COMPAT_SIZE]) != NEW_COMPATIBLE:
        raise ValueError("output compatible did not validate")
    if out_entry[DATA_OFFSET:DATA_OFFSET + 8] != before_data:
        raise ValueError("output PM8150B .data value does not match input")
    if out[:field_off] != data[:field_off] or out[field_off + COMPAT_SIZE:] != data[field_off + COMPAT_SIZE:]:
        raise ValueError("bytes outside the precise OF compatible field changed")
    return bytes(out), field_off


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    original = args.input.read_bytes()
    patched, field_off = patch(original)
    if args.output.exists():
        raise SystemExit(f"refusing to overwrite existing output: {args.output}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(patched)
    print(f"input_sha256={sha(original)} output_sha256={sha(patched)} "
          f"patched_elf_file_offset=0x{field_off:x} table_entry=0 pm8150b_data=0 bytes={len(patched)}")


if __name__ == "__main__":
    main()
