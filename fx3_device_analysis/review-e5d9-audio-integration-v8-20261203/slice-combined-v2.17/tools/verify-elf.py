#!/usr/bin/env python3
"""Audit staged v2.17 wsa_macro_dlkm.ko in packed readback against v2.15 baseline."""
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
V215_KO = HERE.parent / "slice-combined-v2.15" / "ko" / "wsa_macro_dlkm.ko"
NEW_KO = HERE / "work" / "readback-wsa.ko"
KDIR = Path("/tmp/e5d9-v8-kernel-out")


def command(*args):
    return subprocess.check_output(args, text=True)


def crc_map(option, elf):
    return {name: int(crc, 16) for crc, name in
            (line.split() for line in command("modprobe", option, str(elf)).splitlines())}


def undefs(elf):
    return {line.split()[-1] for line in command("nm", "-u", str(elf)).splitlines()}


def vmlinux_symvers():
    symvers = {}
    for row in (KDIR / "Module.symvers").read_text().splitlines():
        crc, name, provider, *_ = row.split()
        if provider == "vmlinux":
            symvers[name] = int(crc, 16)
    return symvers


for field in ("name", "depends", "vermagic"):
    actual = command("modinfo", "-F", field, str(NEW_KO)).strip()
    expected = command("modinfo", "-F", field, str(V215_KO)).strip()
    assert actual == expected, (field, actual, expected)

params = command("modinfo", "-F", "parm", str(NEW_KO))
assert "fx3_wsa_swr:" in params, params

old_exports = crc_map("--show-exports", V215_KO)
new_exports = crc_map("--show-exports", NEW_KO)
assert new_exports == old_exports, "wsa_macro_dlkm export CRC drift"

old_imports = crc_map("--show-modversions", V215_KO)
new_imports = crc_map("--show-modversions", NEW_KO)
assert old_imports.items() <= new_imports.items(), "wsa_macro_dlkm import CRC drift"

added = new_imports.keys() - old_imports.keys()
allowed = {"of_find_node_with_property", "param_ops_charp", "sysfs_streq"}
assert added <= allowed, sorted(added)
assert added == undefs(NEW_KO) - undefs(V215_KO) and undefs(V215_KO) <= undefs(NEW_KO)

symvers = vmlinux_symvers()
for sym in sorted(added):
    assert new_imports[sym] == symvers[sym], sym

print(f"wsa_macro_dlkm.ko: {len(new_exports)} exports CRC-identical, "
      f"{len(added)} added vmlinux imports {sorted(added)} verified, parm fx3_wsa_swr present PASS")
print("v2.17 ABI/CRC GATE PASS")
