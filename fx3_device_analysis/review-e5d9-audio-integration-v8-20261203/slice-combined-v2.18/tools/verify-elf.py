#!/usr/bin/env python3
"""Audit staged v2.18 machine_dlkm.ko in packed readback against v2.17 baseline."""
import gzip
import runpy
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
V217_DIR = HERE.parent / "slice-combined-v2.17"
NEW_KO = HERE / "work" / "readback-machine.ko"
KDIR = Path("/tmp/e5d9-v8-kernel-out")
EDIT_INITRAMFS = HERE / "tools" / "edit-initramfs-v2.py"


def command(*args):
    return subprocess.check_output(args, text=True)


def crc_map(option, elf):
    p = subprocess.run(["modprobe", option, str(elf)], capture_output=True, text=True)
    if p.returncode != 0:
        if "No data available" in p.stderr:
            return {}
        raise subprocess.CalledProcessError(p.returncode, p.args, p.stdout, p.stderr)
    return {name: int(crc, 16) for crc, name in
            (line.split() for line in p.stdout.splitlines())}


def undefs(elf):
    return {line.split()[-1] for line in command("nm", "-u", str(elf)).splitlines()}


def vmlinux_symvers():
    symvers = {}
    for row in (KDIR / "Module.symvers").read_text().splitlines():
        crc, name, provider, *_ = row.split()
        if provider == "vmlinux":
            symvers[name] = int(crc, 16)
    return symvers


entries = runpy.run_path(str(EDIT_INITRAMFS))["entries"]
old_ko = HERE / "work" / "v217-machine.ko"
for name, _, data, _ in entries(gzip.decompress((V217_DIR / "work" / "readback.cpio.gz").read_bytes())):
    if name == b"lib/modules/5.15/machine_dlkm.ko":
        old_ko.write_bytes(data)
        break

for field in ("name", "depends", "vermagic"):
    actual = command("modinfo", "-F", field, str(NEW_KO)).strip()
    expected = command("modinfo", "-F", field, str(old_ko)).strip()
    assert actual == expected, (field, actual, expected)

params = command("modinfo", "-F", "parm", str(NEW_KO))
assert "fx3_skip_missing_codecs:" in params, params

old_exports = crc_map("--show-exports", old_ko)
new_exports = crc_map("--show-exports", NEW_KO)
assert new_exports == old_exports, "machine_dlkm export CRC drift"

old_imports = crc_map("--show-modversions", old_ko)
new_imports = crc_map("--show-modversions", NEW_KO)
assert old_imports.items() <= new_imports.items(), "machine_dlkm import CRC drift"

added = new_imports.keys() - old_imports.keys()
allowed = {"msleep", "param_ops_bool", "put_device"}
assert added <= allowed, sorted(added)
assert added == undefs(NEW_KO) - undefs(old_ko) and undefs(old_ko) <= undefs(NEW_KO)

symvers = vmlinux_symvers()
for sym in sorted(added):
    assert new_imports[sym] == symvers[sym], sym

print(f"machine_dlkm.ko: {len(new_exports)} exports CRC-identical, "
      f"{len(added)} added vmlinux imports {sorted(added)} verified, "
      f"parm fx3_skip_missing_codecs present PASS")
print("v2.18 ABI/CRC GATE PASS")
