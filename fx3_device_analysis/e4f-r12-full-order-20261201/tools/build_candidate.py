#!/usr/bin/env python3
"""Build E4f-r12 by changing only modules.load in the r11 newc archive."""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
TASK = ROOT / "fx3_device_analysis/e4f-r12-full-order-20261201"
R11 = ROOT / "fx3_device_analysis/e4f-r11-pinctrl-options-20261201/candidate"
E4 = ROOT / "fx3_device_analysis/phase2-ufs-e4-20261130/candidate"
E2C_SRC = ROOT / "fx3_device_analysis/phase2-ufs-e2c-20261130/candidate/init_kexecfull.c"
PACKER = ROOT / "fx3_device_analysis/phase2-ufs-e4-20261130/tools/pack_boot.py"

LOAD_PATH = "lib/modules/5.15/modules.load"
OPTIONS_PATH = "lib/modules/5.15/modules.options"
EXPECTED_OPTIONS = (
    "options arm_smmu disable_bypass=0\n"
    "options qcom-scm download_mode=0 diag_skip_dload_query=1 "
    "diag_skip_kexec_poweroff_actions=1\n"
    "options pinctrl-msm fx3_diag_skip_direction=-1 "
    "fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=1000000 "
    "fx3_diag_force_input_first=0 fx3_diag_force_input_last=-1 "
    "fx3_diag_skip_range_first=0 fx3_diag_skip_range_last=-1 "
    "fx3_diag_trace_direction=1\n"
)

ORDER = """\
qcom_ipc_logging.ko
regmap-spmi.ko
spmi-pmic-arb.ko
qti-regmap-debugfs.ko
qcom-spmi-pmic.ko
rtc-pm8xxx.ko
qcom-vadc-common.ko
qcom-spmi-adc5.ko
pinctrl-spmi-gpio.ko
qcom_hwspinlock.ko
smem.ko
cmd-db.ko
qcom_rpmh.ko
clk-rpmh.ko
gdsc-regulator.ko
rpmh-regulator.ko
clk-qcom.ko
qcom-scm.ko
secure_buffer.ko
iommu-logger.ko
qcom_iommu_util.ko
arm_smmu.ko
gcc-sm8250.ko
qcom-pdc.ko
device_info.ko
minidump.ko
crypto-qti-tz.ko
crypto-qti-common.ko
ufshcd-crypto-qti.ko
phy-qcom-ufs.ko
phy-qcom-ufs-qmp-v4.ko
phy-qcom-ufs-qmp-v4-kona.ko
ufs_qcom.ko
socinfo.ko
icc-debug.ko
icc-bcm-voter.ko
icc-rpmh.ko
qnoc-qos.ko
qnoc-kona.ko
pinctrl-msm.ko
pinctrl-kona.ko
phy-msm-snps-hs.ko
qpnp-smb5-main.ko
usbpd.ko
qpnp-pdphy.ko
phy-msm-ssusb-qmp.ko
phy-generic.ko
redriver.ko
eud.ko
dwc3-msm.ko
"""
ORDER_BYTES = ORDER.encode("ascii")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_newc(buf: bytes) -> dict[str, tuple[int, int, bytes]]:
    """Return name -> (data offset, data length, complete raw header)."""
    entries: dict[str, tuple[int, int, bytes]] = {}
    pos = 0
    while True:
        hdr = buf[pos : pos + 110]
        if len(hdr) != 110 or hdr[:6] not in (b"070701", b"070702"):
            raise ValueError(f"bad newc header at offset {pos}: {hdr[:12]!r}")
        namesize = int(hdr[94:102], 16)
        filesize = int(hdr[54:62], 16)
        name_start = pos + 110
        name = buf[name_start : name_start + namesize - 1].decode("utf-8")
        data_start = (name_start + namesize + 3) & ~3
        data_end = data_start + filesize
        next_pos = (data_end + 3) & ~3
        if next_pos > len(buf):
            raise ValueError(f"truncated newc entry {name!r}")
        if name == "TRAILER!!!":
            return entries
        if name in entries:
            raise ValueError(f"duplicate CPIO pathname: {name}")
        entries[name] = (data_start, filesize, hdr)
        pos = next_pos


def parse_modules(data: bytes) -> list[str]:
    text = data.decode("ascii")
    lines = text.splitlines()
    if any(not line or line.startswith("#") or re.search(r"\s", line) for line in lines):
        raise ValueError("modules.load must contain one bare module filename per line")
    return lines


def validate_options(data: bytes) -> list[str]:
    text = data.decode("ascii")
    if text != EXPECTED_OPTIONS:
        raise ValueError("r11 modules.options no longer matches the reviewed three-line set")
    lines = text.splitlines()
    for line in lines:
        fields = line.split()
        if len(fields) < 3 or fields[0] != "options":
            raise ValueError(f"invalid modules.options syntax: {line!r}")
        params = fields[2:]
        if not params or any("=" not in item or item.startswith("=") or item.endswith("=") for item in params):
            raise ValueError(f"invalid module option assignment: {line!r}")
    return lines


def main() -> None:
    TASK.joinpath("candidate").mkdir(parents=True, exist_ok=True)
    TASK.joinpath("evidence").mkdir(parents=True, exist_ok=True)
    source_gz = R11 / "initramfs-stock-e4f-r11.cpio.gz"
    source_cpio = gzip.decompress(source_gz.read_bytes())
    entries = parse_newc(source_cpio)
    if LOAD_PATH not in entries or OPTIONS_PATH not in entries:
        raise SystemExit("r11 CPIO is missing modules.load or modules.options")

    r11_order_bytes = source_cpio[entries[LOAD_PATH][0] : sum(entries[LOAD_PATH][:2])]
    source_options = source_cpio[entries[OPTIONS_PATH][0] : sum(entries[OPTIONS_PATH][:2])]
    r11_order = parse_modules(r11_order_bytes)
    new_order = ORDER_BYTES.decode("ascii").splitlines()
    if len(new_order) != 50 or len(set(new_order)) != 50:
        raise SystemExit("candidate order must contain 50 unique modules")
    if len(ORDER_BYTES) != len(r11_order_bytes):
        raise SystemExit(
            f"in-place CPIO edit requires equal modules.load length: "
            f"new={len(ORDER_BYTES)} r11={len(r11_order_bytes)}"
        )
    if sorted(new_order) != sorted(r11_order):
        raise SystemExit("candidate order module set differs from r11")
    source_text = E2C_SRC.read_text()
    start_marker = "void _start(void){"
    if start_marker not in source_text:
        raise SystemExit("could not locate E2c _start() source")
    start_body = source_text[source_text.index(start_marker) :]
    start_body = re.sub(r"/\*.*?\*/|//[^\n]*", "", start_body, flags=re.S)
    source_order = []
    for match in re.finditer(
        r'\b(?:loadrep(?:_params)?|load1)\("/modules/([^"/]+\.ko)"',
        start_body,
    ):
        name = match.group(1)
        if name not in source_order:
            source_order.append(name)
    # E2c optionally loads this terminal logger, but the E4 input corpus has
    # exactly 50 modules and does not contain fx3kmsg.ko.
    if source_order != new_order + ["fx3kmsg.ko"]:
        raise SystemExit("candidate order does not match unique E2c _start() module order")
    if any(name.endswith("/fx3kmsg.ko") for name in entries):
        raise SystemExit("unexpected fx3kmsg.ko in the fixed E4 module corpus")
    if source_options.decode("ascii") != EXPECTED_OPTIONS:
        raise SystemExit("r11 options payload changed unexpectedly")
    option_lines = validate_options(source_options)

    # Same-size payload replacement retains every CPIO byte outside modules.load.
    patched = bytearray(source_cpio)
    start, size, _ = entries[LOAD_PATH]
    patched[start : start + size] = ORDER_BYTES
    patched_bytes = bytes(patched)
    patched_entries = parse_newc(patched_bytes)
    changed = []
    for name, (off, length, header) in entries.items():
        new_off, new_len, new_header = patched_entries[name]
        if (length, header) != (new_len, new_header):
            raise SystemExit(f"CPIO metadata changed for {name}")
        if source_cpio[off : off + length] != patched_bytes[new_off : new_off + new_len]:
            changed.append(name)
    if changed != [LOAD_PATH]:
        raise SystemExit(f"unexpected CPIO payload changes: {changed}")

    candidate = TASK / "candidate"
    cpio_path = candidate / "initramfs-stock-e4f-r12.cpio"
    gzip_path = candidate / "initramfs-stock-e4f-r12.cpio.gz"
    image_path = candidate / "phase2-ufs-e4f-r12.img"
    cpio_path.write_bytes(patched_bytes)
    gzip_path.write_bytes(gzip.compress(patched_bytes, compresslevel=9, mtime=0))
    (candidate / "modules.load").write_bytes(ORDER_BYTES)
    (candidate / "modules.options").write_bytes(source_options)

    pack = subprocess.run(
        [
            sys.executable,
            str(PACKER),
            str(image_path),
            str(E4 / "kernel.Image"),
            str(gzip_path),
            str(E4 / "dtb-v3e-clockfix.dtb"),
            (E4 / "cmdline.txt").read_text().strip(),
        ],
        check=True,
        text=True,
        capture_output=True,
    )
    (TASK / "evidence/pack_boot.stdout.txt").write_text(pack.stdout)

    manifest = {
        "candidate": "E4f-r12 full E2c module order/params",
        "source_r11_gzip_sha256": sha256(source_gz.read_bytes()),
        "source_r11_cpio_sha256": sha256(source_cpio),
        "source_e2c_init_sha256": sha256(E2C_SRC.read_bytes()),
        "source_e4_modules_load_sha256": sha256((E4 / "modules.load").read_bytes()),
        "order_source": "phase2-ufs-e2c-20261130/candidate/init_kexecfull.c _start(), lines 3195-3416; conditional ssusb PHY at line 3367",
        "module_count": len(new_order),
        "source_unique_module_order_matches": True,
        "source_optional_module_absent_from_e4_corpus": "fx3kmsg.ko",
        "modules_load_sha256": sha256(ORDER_BYTES),
        "modules_options_sha256": sha256(source_options),
        "modules_options_lines": option_lines,
        "cpio_changed_payloads": changed,
        "cpio_sha256": sha256(patched_bytes),
        "gzip_sha256": sha256(gzip_path.read_bytes()),
        "image_sha256": sha256(image_path.read_bytes()),
        "image_size": image_path.stat().st_size,
        "boot_inputs": {
            "kernel_sha256": sha256((E4 / "kernel.Image").read_bytes()),
            "dtb_sha256": sha256((E4 / "dtb-v3e-clockfix.dtb").read_bytes()),
            "cmdline_sha256": sha256((E4 / "cmdline.txt").read_bytes()),
            "packer_sha256": sha256(PACKER.read_bytes()),
        },
        "notes": [
            "No init, wrapper, kernel, DTB, cmdline, module, dependency, alias, or softdep payload changed.",
            "modules.options is byte-identical to r11; its three entries exactly match E2c loadrep_params calls.",
        ],
    }
    (TASK / "evidence/static-audit.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
