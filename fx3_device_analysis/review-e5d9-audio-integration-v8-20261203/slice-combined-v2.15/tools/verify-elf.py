#!/usr/bin/env python3
"""Audit all 5 staged v2.15 .ko modules in packed readback against v2.14 baseline."""
import gzip
import runpy
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
V214_DIR = HERE.parent / "slice-combined-v2.14"
KDIR = Path("/tmp/e5d9-v8-kernel-out")
EDIT_INITRAMFS = HERE / "tools" / "edit-initramfs-v2.py"

TARGETS = {
    "wsa_macro_dlkm.ko": {
        "_dev_info", "cancel_delayed_work_sync", "delayed_work_timer_fn",
        "init_timer_key", "msleep", "queue_delayed_work_on", "system_wq",
    },
    "rx_macro_dlkm.ko": {
        "_dev_info", "cancel_delayed_work_sync", "delayed_work_timer_fn",
        "init_timer_key", "msleep", "queue_delayed_work_on", "system_wq",
    },
    "tx_macro_dlkm.ko": {
        "_dev_info", "cancel_delayed_work_sync", "delayed_work_timer_fn",
        "init_timer_key", "msleep", "queue_delayed_work_on", "system_wq",
    },
    "swr_ctrl_dlkm.ko": {"_dev_info", "msleep"},
    "wcd938x_dlkm.ko": {"_dev_info", "msleep"},
}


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


def extract_v214_kos():
    entries = runpy.run_path(str(EDIT_INITRAMFS))["entries"]
    out = HERE / "work" / "v214-ko"
    out.mkdir(exist_ok=True)
    wanted = {f"lib/modules/5.15/{k}".encode(): k for k in TARGETS}
    raw = gzip.decompress((V214_DIR / "work" / "readback.cpio.gz").read_bytes())
    for name, _, data, _ in entries(raw):
        if name in wanted:
            (out / wanted[name]).write_bytes(data)
    return out


base_dir = extract_v214_kos()
symvers = vmlinux_symvers()
for ko_name, allowed in TARGETS.items():
    old_elf = base_dir / ko_name
    new_elf = HERE / "work" / "readback-ko" / ko_name
    for field in ("name", "depends", "vermagic"):
        actual = command("modinfo", "-F", field, str(new_elf)).strip()
        expected = command("modinfo", "-F", field, str(old_elf)).strip()
        assert actual == expected, (ko_name, field, actual, expected)
    old_exports = crc_map("--show-exports", old_elf)
    new_exports = crc_map("--show-exports", new_elf)
    assert new_exports == old_exports, f"{ko_name} export CRC drift"
    old_imports = crc_map("--show-modversions", old_elf)
    new_imports = crc_map("--show-modversions", new_elf)
    assert old_imports.items() <= new_imports.items(), f"{ko_name} import CRC drift"
    added = new_imports.keys() - old_imports.keys()
    assert added <= allowed, (ko_name, sorted(added))
    assert added == undefs(new_elf) - undefs(old_elf) and undefs(old_elf) <= undefs(new_elf), ko_name
    for sym in sorted(added):
        assert new_imports[sym] == symvers[sym], (ko_name, sym)
    print(f"{ko_name}: {len(new_exports)} exports CRC-identical, "
          f"{len(added)} added vmlinux imports {sorted(added)} verified PASS")
print("v2.15 ABI/CRC GATE PASS")
