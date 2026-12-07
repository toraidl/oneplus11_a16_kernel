#!/usr/bin/env python3
"""Offline verification for fx3_reboot_mode.ko.

Checks the pinned kernel release/config, vermagic, CFI, debug-section
stripping, unresolved symbols and modversions CRCs against the exact
e5d9-v8 kernel output plus the boot/ramdisk export lists.
"""

from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path

from elftools.elf.elffile import ELFFile

IMPL = Path(__file__).resolve().parent
ROOT = IMPL.parents[2]
OUT = IMPL / "out/fx3_reboot_mode.ko"
SOURCE = IMPL / "src/fx3_reboot_mode.c"
KERNEL_OUT = ROOT / ".kernel-sources/e5d9-v8-kernel-out"
RAMDISK_EXPORTS = ROOT / "fx3_device_analysis/bringup-20261207/ramdisk-exports.symvers"
ALL_EXPORTS = ROOT / "fx3_device_analysis/bringup-20261207/all-exports.symvers"
EFFECTIVE_DTS = (
    ROOT
    / "fx3_device_analysis/bringup-20261207/boot19/work/pack/final-effective.dts"
)

EXPECTED_VERMAGIC = (
    "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload "
    "modversions aarch64"
)
EXPECTED_IMEM_ADDR = 0x146BF65C
EXPECTED_MAGICS = {
    "normal": 0x77665501,
    "bootloader": 0x77665500,
    "recovery": 0x77665502,
    "rtc": 0x77665503,
    "dmverity_corrupted": 0x77665508,
    "dmverity_enforce": 0x77665509,
    "keys_clear": 0x7766550A,
}


def need(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_symvers(paths: list[Path]) -> dict[str, set[int]]:
    result: dict[str, set[int]] = {}
    for path in paths:
        for line in path.read_text().splitlines():
            fields = line.split()
            if len(fields) < 3:
                continue
            crc, symbol = int(fields[0], 16), fields[1]
            result.setdefault(symbol, set()).add(crc)
    return result


def elf_data(path: Path):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        modinfo_section = elf.get_section_by_name(".modinfo")
        need(modinfo_section is not None, "module has no .modinfo section")
        modinfo: dict[str, str] = {}
        for entry in modinfo_section.data().split(b"\0"):
            if b"=" in entry:
                key, value = entry.split(b"=", 1)
                modinfo[key.decode(errors="replace")] = value.decode(errors="replace")

        symtab = elf.get_section_by_name(".symtab")
        need(symtab is not None, "stripped module has no symbol table")
        defined = {
            symbol.name
            for symbol in symtab.iter_symbols()
            if symbol.name and symbol["st_shndx"] != "SHN_UNDEF"
        }
        undefined = {
            symbol.name
            for symbol in symtab.iter_symbols()
            if symbol.name and symbol["st_shndx"] == "SHN_UNDEF"
        }

        versions_section = elf.get_section_by_name("__versions")
        need(versions_section is not None, "module has no __versions section")
        raw_versions = versions_section.data()
        need(len(raw_versions) % 64 == 0, "unexpected __versions entry size")
        versions: dict[str, int] = {}
        for offset in range(0, len(raw_versions), 64):
            crc = struct.unpack_from("<Q", raw_versions, offset)[0] & 0xFFFFFFFF
            name = raw_versions[offset + 8 : offset + 64].split(b"\0", 1)[0].decode()
            if name:
                need(name not in versions, f"duplicate __versions entry: {name}")
                versions[name] = crc

        debug_sections = {
            section.name
            for section in elf.iter_sections()
            if section.name.startswith(".debug")
        }
        return modinfo, defined, undefined, versions, debug_sections


def verify_dt() -> dict[str, int]:
    text = EFFECTIVE_DTS.read_text()
    need('restart_reason@65c {' in text, "DT has no restart_reason@65c node")
    need('compatible = "qcom,msm-imem-restart_reason";' in text,
         "restart_reason node has the wrong compatible")
    need("ranges = <0x00 0x146bf000 0x1000>;" in text,
         "IMEM range is not 0x146bf000+0x1000")
    addr = 0x146BF000 + 0x65C
    need(addr == EXPECTED_IMEM_ADDR, "IMEM restart_reason address changed")
    need('qcom,store-hard-reset-reason;' in text,
         "PON node no longer asks to store a hard-reset reason")
    need('qcom,system-reset;' in text, "PON node is not the system-reset PON")
    return {"imem_restart_reason": addr}


def verify_source() -> None:
    source = SOURCE.read_text()
    for name, magic in EXPECTED_MAGICS.items():
        literal = f"0x{magic:08x}"
        need(literal in source.lower(),
             f"magic {name}={literal} missing from source")
    for reason in ("0x01", "0x02", "0x03", "0x04", "0x05", "0x06", "0x3e"):
        need(reason in source, f"PON reason {reason} missing from source")
    need("0x8f" in source and "0x05" in source,
         "PON SOFT_RB_SPARE/PERPH_SUBTYPE offsets missing")


def main() -> None:
    need(OUT.is_file(), f"missing output module: {OUT}")
    need(KERNEL_OUT.joinpath("include/config/kernel.release").read_text().strip()
         == EXPECTED_VERMAGIC.split()[0], "pinned kernel release changed")
    config = (KERNEL_OUT / ".config").read_text()
    need("CONFIG_CFI_CLANG=y" in config and "CONFIG_LTO_CLANG_THIN=y" in config,
         "pinned kernel config is missing CFI or ThinLTO")
    need("CONFIG_MODVERSIONS=y" in config, "pinned kernel config lost MODVERSIONS")

    dt = verify_dt()
    verify_source()

    modinfo, defined, undefined, versions, debug_sections = elf_data(OUT)
    need(modinfo.get("name") == "fx3_reboot_mode", "wrong module name")
    need(modinfo.get("vermagic") == EXPECTED_VERMAGIC,
         f"unexpected vermagic: {modinfo.get('vermagic')}")
    need("__cfi_check" in defined, "__cfi_check is absent")
    need(not debug_sections,
         f"debug sections remain after strip: {sorted(debug_sections)}")

    available = read_symvers([
        KERNEL_OUT / "Module.symvers",
        RAMDISK_EXPORTS,
        ALL_EXPORTS,
    ])
    unresolved = sorted(symbol for symbol in undefined if symbol not in available)
    missing_versions = sorted(symbol for symbol in versions if symbol not in available)
    crc_mismatches = sorted(
        (symbol, hex(crc), [hex(value) for value in sorted(available.get(symbol, set()))])
        for symbol, crc in versions.items()
        if symbol in available and crc not in available[symbol]
    )
    need(not unresolved, f"unresolved symbols: {unresolved[:20]}")
    need(not missing_versions,
         f"version imports without providers: {missing_versions[:20]}")
    need(not crc_mismatches, f"CRC mismatches: {crc_mismatches[:20]}")

    summary = {
        "module": str(OUT),
        "module_sha256": sha256(OUT.read_bytes()),
        "module_bytes": OUT.stat().st_size,
        "vermagic": modinfo["vermagic"],
        "cfi_check": "__cfi_check" in defined,
        "undefined_symbols": len(undefined),
        "versioned_imports": len(versions),
        "crc_mismatches": 0,
        "unresolved_symbols": 0,
        "debug_sections": sorted(debug_sections),
        **dt,
    }
    (IMPL / "work/verify.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    print("PASS")


if __name__ == "__main__":
    main()
