#!/usr/bin/env python3
"""Patch the late-probe wakeup bus-token call in an AArch64 PDC module.

The default NOP mode is the validated USB diagnostic workaround. The
direct-store mode writes irq_domain::bus_token at its verified ABI offset,
preserving wakeup-domain lookup while avoiding the helper's lock, allocation,
and domain-name update. Both modes edit only this call-site
relocation/instruction and write a new output file. In the reviewed Image,
generic IRQ debugfs is disabled, so the helper has no debugfs rename calls.
"""
from __future__ import annotations

import argparse
import hashlib
import json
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
HIERARCHY_SYMBOL = "irq_domain_create_hierarchy"
DIRECT_STORE_SOURCE_SHA256 = "a0db04dbdb3a1d894b721f1a156489e08c209908abe971ba648f073ad4e12159"
DIRECT_STORE_KERNEL_IMAGE_SHA256 = "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d"
DIRECT_STORE_KERNEL_VMLINUX_SHA256 = "8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0"
DIRECT_STORE_BUS_TOKEN_OFFSET = 56


def cstr(buf: bytes, offset: int) -> str:
    end = buf.find(b"\0", offset)
    if end < 0:
        raise ValueError("unterminated ELF string")
    return buf[offset:end].decode("ascii")


def patch(raw: bytes, mode: str = "nop") -> tuple[bytes, str, dict[str, object] | None]:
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
    symbol_indices: dict[str, int] = {}
    for off in range(0, len(symdata), symtab[9]):
        if symtab[9] != ELF64_SYM.size:
            raise ValueError("unsupported symbol-table entry size")
        st_name = ELF64_SYM.unpack_from(symdata, off)[0]
        if st_name:
            symbol_name = cstr(strdata, st_name)
            symbol_indices[symbol_name] = off // symtab[9]
            if symbol_name == SYMBOL:
                symbol_index = off // symtab[9]
    if symbol_index is None:
        raise ValueError(f"symbol not found: {SYMBOL}")

    found: list[tuple[int, int, int]] = []
    hierarchy_calls: set[int] = set()
    for idx, name in enumerate(names):
        sh = sections[idx]
        if not name.startswith(".rela") or sh[7] != text_index:
            continue
        if sh[9] != ELF64_RELA.size:
            raise ValueError(f"unsupported relocation entry size in {name}")
        for rel_off in range(sh[4], sh[4] + sh[5], sh[9]):
            r_offset, r_info, _addend = ELF64_RELA.unpack_from(raw, rel_off)
            rel_symbol = r_info >> 32
            rel_type = r_info & 0xFFFFFFFF
            if (symbol_indices.get(HIERARCHY_SYMBOL) == rel_symbol
                    and rel_type == R_AARCH64_CALL26):
                hierarchy_calls.add(r_offset)
            if r_info >> 32 == symbol_index:
                found.append((rel_off, r_offset, rel_type))
    if len(found) != 1:
        raise ValueError(f"expected one {SYMBOL} relocation in .text, found {len(found)}")

    rela_file_off, text_off, rel_type = found[0]
    text = sections[text_index]
    insn_off = text[4] + text_off
    insn = struct.unpack_from("<I", raw, insn_off)[0]
    proof: dict[str, object] | None = None
    if mode == "direct-store":
        if hashlib.sha256(raw).hexdigest() != DIRECT_STORE_SOURCE_SHA256:
            raise ValueError("direct-store is pinned to the reviewed unpatched qcom-pdc.ko input")
        if text_off != 0x6AC or text_off - 12 not in hierarchy_calls:
            raise ValueError("direct-store call site no longer follows irq_domain_create_hierarchy")
        create_insn = struct.unpack_from("<I", raw, insn_off - 12)[0]
        null_check_insn = struct.unpack_from("<I", raw, insn_off - 8)[0]
        token_insn = struct.unpack_from("<I", raw, insn_off - 4)[0]
        if not (create_insn & BL_MASK == BL_OPCODE):
            raise ValueError("expected hierarchy call is not a BL instruction")
        if (null_check_insn & 0x7E00001F) != 0x34000000:
            raise ValueError("expected null check of x0 return value before token call")
        if token_insn != 0x52800121:
            raise ValueError("expected mov w1, #9 before token call")
        proof = {
            "pdc_source_sha256": hashlib.sha256(raw).hexdigest(),
            "kernel_image_sha256": None,
            "kernel_vmlinux_sha256": None,
            "callsite_text_offset": f"0x{text_off:x}",
            "preceding_hierarchy_call_text_offset": f"0x{text_off - 12:x}",
            "x0": "irq_domain_create_hierarchy return value; tested for null, not modified before store",
            "w1": 9,
            "bus_token_field_offset": DIRECT_STORE_BUS_TOKEN_OFFSET,
            "replacement": "str w1, [x0, #56]",
        }
    result = bytearray(raw)
    replacement = NOP if mode == "nop" else DIRECT_STORE_BUS_TOKEN
    if rel_type == R_AARCH64_CALL26 and insn & BL_MASK == BL_OPCODE:
        struct.pack_into("<I", result, insn_off, replacement)
        old_info = struct.unpack_from("<Q", result, rela_file_off + 8)[0]
        struct.pack_into("<Q", result, rela_file_off + 8, old_info & 0xFFFFFFFF00000000)
        return bytes(result), f"patched-{mode}", proof
    if rel_type == R_AARCH64_NONE and insn == replacement:
        return raw, f"already-{mode}", proof
    raise ValueError(f"unexpected call site state: relocation={rel_type}, instruction=0x{insn:08x}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--mode", choices=("nop", "direct-store"), default="nop")
    ap.add_argument("--kernel-image", type=Path,
                    help="exact booted Image whose irq_domain layout was audited")
    ap.add_argument("--kernel-vmlinux", type=Path,
                    help="exact linked vmlinux used to create --kernel-image")
    ap.add_argument("--image-command", type=Path,
                    help="Kbuild .Image.cmd recording the vmlinux-to-Image objcopy recipe")
    ap.add_argument("--proof-report", type=Path)
    args = ap.parse_args()
    source = args.input.read_bytes()
    proof = None
    if args.mode == "direct-store":
        if not args.kernel_image or not args.kernel_vmlinux or not args.image_command:
            raise SystemExit("direct-store requires the verified kernel Image, vmlinux, and .Image.cmd")
        kernel_sha = hashlib.sha256(args.kernel_image.read_bytes()).hexdigest()
        vmlinux_sha = hashlib.sha256(args.kernel_vmlinux.read_bytes()).hexdigest()
        if kernel_sha != DIRECT_STORE_KERNEL_IMAGE_SHA256:
            raise SystemExit(f"unreviewed kernel Image for direct-store: {kernel_sha}")
        if vmlinux_sha != DIRECT_STORE_KERNEL_VMLINUX_SHA256:
            raise SystemExit(f"unreviewed vmlinux for direct-store: {vmlinux_sha}")
        recipe = args.image_command.read_text(errors="replace")
        if "llvm-objcopy  -O binary -R .note -R .note.gnu.build-id -R .comment -S vmlinux arch/arm64/boot/Image" not in recipe:
            raise SystemExit(".Image.cmd does not record the reviewed vmlinux-to-Image recipe")
    output, state, proof = patch(source, args.mode)
    if proof is not None:
        proof["kernel_image_sha256"] = kernel_sha
        proof["kernel_vmlinux_sha256"] = vmlinux_sha
        proof["kernel_image_command_sha256"] = hashlib.sha256(args.image_command.read_bytes()).hexdigest()
        proof["kernel_build_id"] = "5831ffa9edc619388c9eb58453ed37039b99b189"
        proof["kernel_helper_disassembly"] = (
            "irq_domain_update_bus_token reads/writes bus_token at byte 56; "
            "CONFIG_GENERIC_IRQ_DEBUGFS=n so no debugfs remove/add call is emitted"
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(output)
    os.chmod(args.output, args.input.stat().st_mode & 0o777)
    if proof is not None and args.proof_report:
        args.proof_report.write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n")
    print(f"state={state} mode={args.mode} input_sha256={hashlib.sha256(source).hexdigest()}")
    if proof is not None:
        print(f"direct_store_proof kernel_image={proof['kernel_image_sha256']} vmlinux={proof['kernel_vmlinux_sha256']} x0=hierarchy_return w1=9 offset={proof['bus_token_field_offset']}")
    print(f"output={args.output} output_sha256={hashlib.sha256(output).hexdigest()}")


if __name__ == "__main__":
    main()
