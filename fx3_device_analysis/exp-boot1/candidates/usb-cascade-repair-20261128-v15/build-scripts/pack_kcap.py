#!/usr/bin/env python3
"""Build the kexec diagnostic initramfs with explicit, complete inputs.

Defaults preserve the historical output location, while --output-dir and the
module/input overrides let each experiment live in an isolated directory.
Missing modules are fatal: a partial initramfs is not a valid test artifact.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import os
import stat
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DIST = ROOT / "oneplus11_a16/kernel_platform/out/kona-thinlto/dist"
ANALYSIS = ROOT / "fx3_device_analysis"

D = stat.S_IFDIR | 0o755
F = stat.S_IFREG | 0o644


def p4(data: bytes) -> bytes:
    return data + b"\0" * ((4 - len(data) % 4) % 4)


def cpio_bytes(entries: list[tuple[str, int, bytes, int, int]]) -> bytes:
    records: list[bytes] = []
    ino = 1
    for name, mode, data, devmajor, devminor in entries:
        fields = [ino, mode, 0, 0, 1, 0, len(data), 0, 0,
                  devmajor, devminor, len(name.encode()) + 1, 0]
        header = ("070701" + "".join(f"{v:08x}" for v in fields)).encode()
        records.extend((p4(header + name.encode() + b"\0"), p4(data)))
        ino += 1

    name = "TRAILER!!!"
    fields = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name) + 1, 0]
    header = ("070701" + "".join(f"{v:08x}" for v in fields)).encode()
    records.append(p4(header + name.encode() + b"\0"))
    return b"".join(records)


def write_cpio(entries: list[tuple[str, int, bytes, int, int]], stem: Path) -> None:
    raw = cpio_bytes(entries)
    stem.parent.mkdir(parents=True, exist_ok=True)
    stem.with_suffix(".cpio").write_bytes(raw)
    # Fixed mtime makes byte-for-byte artifacts repeatable.
    stem.with_suffix(".cpio.gz").write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))


def read(path: Path) -> bytes:
    if not path.is_file():
        raise SystemExit(f"required input missing: {path}")
    return path.read_bytes()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output-dir", type=Path, default=HERE / "out")
    ap.add_argument("--init", type=Path, default=HERE / "init_kexecfull")
    ap.add_argument("--modules-dir", type=Path, default=DIST)
    ap.add_argument("--pdc-module", type=Path, default=None,
                     help="explicit qcom-pdc.ko input (use the validated nop variant for USB experiments)")
    ap.add_argument("--smb5-module", type=Path, default=None,
                     help="explicit qpnp-smb5-main.ko input for a pinned OF-match experiment")
    ap.add_argument("--spmi-gpio-module", type=Path, default=None,
                     help="explicit rebuilt pinctrl-spmi-gpio.ko for generic DTBO matches")
    ap.add_argument("--fx3kmsg-module", type=Path, default=None,
                     help="optional rebuilt fx3kmsg.ko; omitted unless supplied explicitly")
    ap.add_argument("--reader-init", type=Path, default=HERE / "init_ffsexfil")
    ap.add_argument("--reader-module", type=Path, default=ANALYSIS / "stockmod/fx3roops.ko")
    ap.add_argument("--kernel", type=Path, default=ANALYSIS / "boot-unpack/kernel")
    ap.add_argument("--reader-initrd", type=Path, default=None,
                     help="reader cpio.gz; defaults to <output-dir>/capture-initramfs.cpio.gz")
    args = ap.parse_args()

    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    init_data = read(args.reader_init)
    reader_mod = read(args.reader_module)
    reader_entries = [
        ("dev", D, b"", 0, 0), ("proc", D, b"", 0, 0),
        ("sys", D, b"", 0, 0), ("config", D, b"", 0, 0),
        ("tmp", stat.S_IFDIR | 0o777, b"", 0, 0),
        ("init", stat.S_IFREG | 0o755, init_data, 0, 0),
        ("fx3roops.ko", F, reader_mod, 0, 0),
        ("dev/console", stat.S_IFCHR | 0o600, b"", 5, 1),
        ("dev/null", stat.S_IFCHR | 0o666, b"", 1, 3),
    ]
    write_cpio(reader_entries, out / "capture-initramfs")

    pdc = args.pdc_module or (args.modules_dir / "qcom-pdc.ko")
    smb5 = args.smb5_module or (args.modules_dir / "qpnp-smb5-main.ko")
    module_names = [
        "qcom_ipc_logging.ko", "regmap-spmi.ko", "spmi-pmic-arb.ko",
        "qti-regmap-debugfs.ko", "qcom-spmi-pmic.ko",
    ]
    if args.spmi_gpio_module is not None:
        module_names.append("pinctrl-spmi-gpio.ko")
    module_names.extend([
        "qpnp-smb5-main.ko",
        "qcom_hwspinlock.ko",
        "smem.ko", "secure_buffer.ko", "cmd-db.ko", "qcom_rpmh.ko",
        "clk-rpmh.ko", "gdsc-regulator.ko", "rpmh-regulator.ko",
        "clk-qcom.ko", "gcc-sm8250.ko", "qcom-scm.ko", "qcom-pdc.ko",
        "socinfo.ko", "icc-debug.ko", "icc-bcm-voter.ko", "icc-rpmh.ko",
        "pinctrl-msm.ko", "pinctrl-kona.ko", "usbpd.ko", "qpnp-pdphy.ko",
        "phy-msm-snps-hs.ko", "phy-msm-ssusb-qmp.ko", "redriver.ko",
        "dwc3-msm.ko",
    ])
    entries: list[tuple[str, int, bytes, int, int]] = [
        ("dev", D, b"", 0, 0), ("proc", D, b"", 0, 0),
        ("sys", D, b"", 0, 0), ("modules", D, b"", 0, 0),
        ("init", stat.S_IFREG | 0o755, read(args.init), 0, 0),
    ]
    source_hashes: list[tuple[str, str]] = []
    for name in module_names:
        if name == "qcom-pdc.ko":
            source = pdc
        elif name == "qpnp-smb5-main.ko":
            source = smb5
        elif name == "pinctrl-spmi-gpio.ko" and args.spmi_gpio_module is not None:
            source = args.spmi_gpio_module
        else:
            source = args.modules_dir / name
        data = read(source)
        entries.append((f"modules/{name}", F, data, 0, 0))
        source_hashes.append((str(source), digest(data)))
    if args.fx3kmsg_module is not None:
        data = read(args.fx3kmsg_module)
        entries.append(("modules/fx3kmsg.ko", F, data, 0, 0))
        source_hashes.append((str(args.fx3kmsg_module), digest(data)))

    for name, path in (("rkernel", args.kernel),):
        data = read(path)
        entries.append((name, F, data, 0, 0))
        source_hashes.append((str(path), digest(data)))
    reader_initrd = args.reader_initrd or (out / "capture-initramfs.cpio.gz")
    data = read(reader_initrd)
    entries.append(("rinitrd", F, data, 0, 0))
    source_hashes.append((str(reader_initrd), digest(data)))
    entries.extend([
        ("dev/console", stat.S_IFCHR | 0o600, b"", 5, 1),
        ("dev/kmsg", stat.S_IFCHR | 0o600, b"", 1, 11),
        ("dev/null", stat.S_IFCHR | 0o666, b"", 1, 3),
    ])
    write_cpio(entries, out / "initramfs-kcap")

    manifest = [
        f"init={args.init.resolve()} sha256={digest(read(args.init))}",
        f"pdc={pdc.resolve()} sha256={digest(read(pdc))}",
        *[f"input={path} sha256={sha}" for path, sha in source_hashes],
        f"initramfs_cpio={out / 'initramfs-kcap.cpio'} sha256={digest((out / 'initramfs-kcap.cpio').read_bytes())}",
        f"initramfs_gz={out / 'initramfs-kcap.cpio.gz'} sha256={digest((out / 'initramfs-kcap.cpio.gz').read_bytes())}",
    ]
    (out / "pack-kcap.sha256").write_text("\n".join(manifest) + "\n")
    print(f"packed {len(module_names)} required modules into {out / 'initramfs-kcap.cpio.gz'}")
    if args.spmi_gpio_module is not None:
        print(f"pinctrl-spmi-gpio={args.spmi_gpio_module.resolve()} sha256={digest(read(args.spmi_gpio_module))}")
    print(f"manifest: {out / 'pack-kcap.sha256'}")


if __name__ == "__main__":
    main()
