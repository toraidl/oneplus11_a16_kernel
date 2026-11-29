#!/usr/bin/env python3
"""Patch the late-probe wakeup bus-token call in an AArch64 PDC module.

The default NOP mode is the validated USB diagnostic workaround. The
direct-store mode writes irq_domain::bus_token at its verified ABI offset,
preserving wakeup-domain lookup while avoiding the helper's debugfs rename
path. Both modes edit only this call-site relocation/instruction and write a
new output file.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import struct
from pathlib import Path

ELF64_EHDR = struct.Struct("<HHIQQQIHHHHHH")
ELF64_SHDR = struct.Struct("<IIQQQQIIQQ")
ELF64_SYM = struct.Struct("<IBBHQQ")
ELF64_RELA = struct.Struct("<QQq")
EM_AARCH64 = 183
ET_REL = 1
R_AARCH64_NONE = 0
R_AARCH64_CALL26 = 283
NOP = 0xD503201F
DIRECT_STORE_BUS_TOKEN = 0xB9003801  # str w1, [x0, #56]
BL_MASK = 0xFC000000
BL_OPCODE = 0x94000000
SYMBOL = "irq_domain_update_bus_token"


def cstr(buf: bytes, offset: int) -> str:
    end = buf.find(b"\0", offset)
    if end < 0:
        raise ValueError("unterminated ELF string")
    return buf[offset:end].decode("ascii")


def patch(raw: bytes, mode: str = "nop") -> tuple[bytes, str]:
    if mode not in ("nop", "direct-store"):
        raise ValueError(f"unsupported patch mode: {mode}")
    if raw[:4] != b"\x7fELF" or raw[4:6] != b"\x02\x01":
        raise ValueError("input must be a little-endian ELF64 module")
    eh = ELF64_EHDR.unpack_from(raw, 16)
    e_type, e_machine = eh[0], eh[1]
    e_shoff, e_shentsize, e_shnum, e_shstrndx = eh[5], eh[10], eh[11], eh[12]
    if e_type != ET_REL or e_machine != EM_AARCH64:
        raise ValueError(f"expected AArch64 ET_REL, got type={e_type} machine={e_machine}")
    if e_shentsize != ELF64_SHDR.size or e_shstrndx >= e_shnum:
        raise ValueError("unsupported section-header layout")

    sections = [ELF64_SHDR.unpack_from(raw, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    shstr = sections[e_shstrndx]
    shstr_data = raw[shstr[4]:shstr[4] + shstr[5]]
    names = [cstr(shstr_data, sh[0]) for sh in sections]
    symtab_index = next((i for i, n in enumerate(names) if n == ".symtab"), None)
    text_index = next((i for i, n in enumerate(names) if n == ".text"), None)
    if symtab_index is None or text_index is None:
        raise ValueError("module lacks .symtab or .text")

    symtab = sections[symtab_index]
    strings = sections[symtab[6]]
    strdata = raw[strings[4]:strings[4] + strings[5]]
    symdata = raw[symtab[4]:symtab[4] + symtab[5]]
    symbol_index = None
    for off in range(0, len(symdata), symtab[9]):
        if symtab[9] != ELF64_SYM.size:
            raise ValueError("unsupported symbol-table entry size")
        st_name = ELF64_SYM.unpack_from(symdata, off)[0]
        if st_name and cstr(strdata, st_name) == SYMBOL:
            symbol_index = off // symtab[9]
            break
    if symbol_index is None:
        raise ValueError(f"symbol not found: {SYMBOL}")

    found: list[tuple[int, int, int]] = []
    for idx, name in enumerate(names):
        sh = sections[idx]
        if not name.startswith(".rela") or sh[7] != text_index:
            continue
        if sh[9] != ELF64_RELA.size:
            raise ValueError(f"unsupported relocation entry size in {name}")
        for rel_off in range(sh[4], sh[4] + sh[5], sh[9]):
            r_offset, r_info, _addend = ELF64_RELA.unpack_from(raw, rel_off)
            if r_info >> 32 == symbol_index:
                found.append((rel_off, r_offset, r_info & 0xFFFFFFFF))
    if len(found) != 1:
        raise ValueError(f"expected one {SYMBOL} relocation in .text, found {len(found)}")

    rela_file_off, text_off, rel_type = found[0]
    text = sections[text_index]
    insn_off = text[4] + text_off
    insn = struct.unpack_from("<I", raw, insn_off)[0]
    result = bytearray(raw)
    replacement = NOP if mode == "nop" else DIRECT_STORE_BUS_TOKEN
    if rel_type == R_AARCH64_CALL26 and insn & BL_MASK == BL_OPCODE:
        struct.pack_into("<I", result, insn_off, replacement)
        old_info = struct.unpack_from("<Q", result, rela_file_off + 8)[0]
        struct.pack_into("<Q", result, rela_file_off + 8, old_info & 0xFFFFFFFF00000000)
        return bytes(result), f"patched-{mode}"
    if rel_type == R_AARCH64_NONE and insn == replacement:
        return raw, f"already-{mode}"
    raise ValueError(f"unexpected call site state: relocation={rel_type}, instruction=0x{insn:08x}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--mode", choices=("nop", "direct-store"), default="nop")
    args = ap.parse_args()
    source = args.input.read_bytes()
    output, state = patch(source, args.mode)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(output)
    os.chmod(args.output, args.input.stat().st_mode & 0o777)
    print(f"state={state} mode={args.mode} input_sha256={hashlib.sha256(source).hexdigest()}")
    print(f"output={args.output} output_sha256={hashlib.sha256(output).hexdigest()}")


if __name__ == "__main__":
    main()
