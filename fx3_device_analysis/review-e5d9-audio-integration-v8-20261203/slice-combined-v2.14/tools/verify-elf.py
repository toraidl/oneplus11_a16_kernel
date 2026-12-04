#!/usr/bin/env python3
"""Audit staged bolero_cdc_dlkm.ko ABI/CRCs in packed readback."""
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
V29_KO = HERE.parent / "slice-combined-v2.9" / "ko"
KDIR = Path("/tmp/e5d9-v8-kernel-out")


def command(*args):
    return subprocess.check_output(args, text=True)


def crc_map(option, elf):
    return {name: int(crc, 16) for crc, name in
            (line.split() for line in command("modprobe", option, elf).splitlines())}


def undefs(elf):
    return {line.split()[-1] for line in command("nm", "-u", elf).splitlines()}


def vmlinux_symvers():
    symvers = {}
    for row in (KDIR / "Module.symvers").read_text().splitlines():
        crc, name, provider, *_ = row.split()
        if provider == "vmlinux":
            symvers[name] = int(crc, 16)
    return symvers


old_elf = V29_KO / "bolero_cdc_dlkm.ko"
new_elf = HERE / "work/readback-bolero.ko"
for field in ("name", "depends", "vermagic"):
    actual = command("modinfo", "-F", field, new_elf).strip()
    assert actual == command("modinfo", "-F", field, old_elf).strip(), (field, actual)
exports = crc_map("--show-exports", new_elf)
assert exports == crc_map("--show-exports", old_elf), "bolero_cdc_dlkm export CRC drift"
old_imports = crc_map("--show-modversions", old_elf)
new_imports = crc_map("--show-modversions", new_elf)
assert old_imports.items() <= new_imports.items(), "bolero_cdc_dlkm import CRC drift"
added = new_imports.keys() - old_imports.keys()
allowed = {
    "arm64_const_caps_ready", "cancel_work_sync", "cpu_hwcap_keys",
    "msleep", "of_node_name_eq", "register_kretprobe", "sysfs_streq",
    "unregister_kretprobe",
}
assert added <= allowed, sorted(added)
assert added == undefs(new_elf) - undefs(old_elf) and undefs(old_elf) <= undefs(new_elf)
symvers = vmlinux_symvers()
for sym in sorted(added):
    assert new_imports[sym] == symvers[sym], sym
print(f"bolero_cdc_dlkm: {len(exports)} exports CRC-identical, {len(added)} added vmlinux imports verified PASS")
print("v2.14 ABI/CRC GATE PASS")
