#!/usr/bin/env python3
"""Audit the staged ABI and SoundWire probe instructions in packed ELFs."""
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
BASE = HERE.parent / "slice-combined-v2.9" / "ko"
KDIR = Path("/tmp/e5d9-v8-kernel-out")
BOLERO = HERE / "work/readback-bolero.ko"
OBJDUMP = (HERE.parents[2] / "oneplus11_a16/kernel_platform/prebuilts/clang"
           / "host/linux-x86/clang-r450784e/bin/llvm-objdump")


def command(*args):
    return subprocess.check_output(args, text=True)


def crc_map(option, elf):
    return {name: int(crc, 16) for crc, name in
            (line.split() for line in command("modprobe", option, elf).splitlines())}


def undefs(elf):
    return {line.split()[-1] for line in command("nm", "-u", elf).splitlines()}


def verify_abi():
    old = BASE / "bolero_cdc_dlkm.ko"
    for field in ("name", "depends", "vermagic"):
        actual = command("modinfo", "-F", field, BOLERO).strip()
        assert actual == command("modinfo", "-F", field, old).strip(), field
        print(field, actual)
    exports = crc_map("--show-exports", BOLERO)
    assert exports == crc_map("--show-exports", old)
    print(f"{len(exports)} exported symbols and CRCs match v2.10")
    old_imports = crc_map("--show-modversions", old)
    new_imports = crc_map("--show-modversions", BOLERO)
    assert old_imports.items() <= new_imports.items()
    added = new_imports.keys() - old_imports.keys()
    assert added == undefs(BOLERO) - undefs(old) and undefs(old) <= undefs(BOLERO)
    symvers = {}
    for row in (KDIR / "Module.symvers").read_text().splitlines():
        crc, name, provider, *_ = row.split()
        if provider == "vmlinux":
            symvers[name] = int(crc, 16)
    assert added == {
        "arm64_const_caps_ready", "cancel_work_sync", "cpu_hwcap_keys",
        "of_node_name_eq", "register_kprobe", "register_kretprobe",
        "sysfs_streq", "unregister_kprobe", "unregister_kretprobe",
    }, sorted(added)
    for name in sorted(added):
        assert new_imports[name] == symvers[name], name
        print(f"added vmlinux import {name} 0x{new_imports[name]:08x}")
    print("Bolero ABI/CRC PASS")


def verify_swr():
    elf = HERE / "work/readback-swr.ko"
    o = command(str(OBJDUMP), "-dr", "-j", ".text", "--start-address=0x1fd8",
                "--stop-address=0x2bc0", elf)
    code = {}
    for row in o.splitlines():
        match = re.match(r"^\s*([0-9a-f]+):\s+((?:[0-9a-f]{2} ){3}[0-9a-f]{2})\s", row)
        if match:
            code[int(match[1], 16)] = match[2]
    instructions = {
        0x1ff8: "13 30 4f f9",  # callback field at +7776
        0x2050: "08 02 00 34",  # AHB device-up branch
        0x2074: "c0 01 00 34",  # AHB clock return in w0
        0x209c: "f6 03 1f 2a",  # AHB core vote return in w0
        0x20b8: "00 00 00 94",  # actual ioread call
        0x20bc: "88 9a 5e b9",  # returned register value in w0
        0x2ba0: "00 00 00 94",  # probe clock request call
        0x2ba4: "e0 03 13 aa",  # clock return before w0 is overwritten
        0x2ba8: "e1 03 1f 2a",  # version selector 0
        0x2bac: "00 00 00 94",  # probe version-read call
        0x2bb0: "63 9a 5e b9",  # version return in w0
    }
    for offset, opcode in instructions.items():
        assert code.get(offset) == opcode, f"{offset:#x}: {code.get(offset)}"
    for offset, target in ((0x20b8, 0x2224), (0x2ba0, 0x11dc), (0x2bac, 0x1fd8)):
        assert re.search(rf"\b0*{offset:x}:\s+R_AARCH64_CALL26\s+\.text\+0x{target:x}\b", o)
    symtab = command("readelf", "-sW", elf)
    for symbol, address in (("swrm_probe", 0x2448), ("swr_master_read", 0x1fd8),
                            ("swrm_clk_request", 0x11dc)):
        assert re.search(rf"\b0*{address:x}\s+\d+\s+FUNC\s+LOCAL\s+DEFAULT\s+\d+\s+{symbol}$",
                         symtab, re.M)
    source = (HERE / "work/source/asoc/codecs/bolero/fx3-phase.c").read_text()
    probes = {(sym, int(offset, 16)) for sym, offset in
              re.findall(r'FX3_SWR_PROBE\("(\w+)", (0x[0-9a-f]+), ', source)}
    assert probes == {
        ("swrm_probe", 0x758), ("swrm_probe", 0x75c), ("swrm_probe", 0x764),
        ("swrm_probe", 0x768), ("swr_master_read", 0x78), ("swr_master_read", 0x9c),
        ("swr_master_read", 0xc4), ("swr_master_read", 0xe0), ("swr_master_read", 0xe4),
    }
    print("SoundWire pinned call sites, AHB branches, entry symbols, and offsets PASS")


verify_abi()
verify_swr()
