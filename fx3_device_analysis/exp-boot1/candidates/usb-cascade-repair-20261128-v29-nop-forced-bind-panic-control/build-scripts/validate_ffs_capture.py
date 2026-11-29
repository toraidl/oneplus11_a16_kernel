#!/usr/bin/env python3
"""Validate the FunctionFS capture wire format and extract 5.15 diagnostics."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import re
import struct
from pathlib import Path

HEADER = b"FX3CAP03" + bytes(8)
PAYLOAD_SIZE = 4 * 1024 * 1024
EXPECTED_SIZE = len(HEADER) + PAYLOAD_SIZE
RAW_MAGIC = b"DBGC" + bytes(8)
KMSG_PREFIX = re.compile(r"^\s*\[[^\]]+\]\s*\[[^\]]+\]\s*")
MODULE_PATH = re.compile(r"/modules/([A-Za-z0-9_.+-]+\.ko)")
PMIC_GPIO_CORE_EXPECTED = {
    "pm8150@0": 0xA00,
    "pm8150b@2": 0xC00,
    "pm8150l@4": 0xC00,
}
PMIC_GPIO_AUXILIARY_EXPECTED = {
    "pm8009@a": 0x400,
}
PMIC_GPIO_EXPECTED = {**PMIC_GPIO_CORE_EXPECTED, **PMIC_GPIO_AUXILIARY_EXPECTED}


def parse_load_rc(lines: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for i, line in enumerate(lines):
        if "FX3DIAG: load" not in line:
            continue
        block = lines[i:i + 8]
        path = next((m.group(1) for item in block if (m := MODULE_PATH.search(item))), None)
        if not path:
            continue
        rc: str | None = None
        for j, item in enumerate(block):
            if "OPENFAIL" in item:
                rc = "OPENFAIL"
                break
            marker = item.find("rc=")
            if marker < 0:
                continue
            tail = item[marker + 3:].strip()
            m = re.search(r"-?\d+", tail)
            if m:
                rc = m.group(0)
            else:
                for next_line in block[j + 1:]:
                    m = re.fullmatch(r"\s*(-?\d+)\s*", next_line)
                    if m:
                        rc = m.group(1)
                        break
            if rc is not None:
                break
        result[path] = rc if rc is not None else "MISSING_RC"
    return result


def validate(path: Path) -> dict[str, object]:
    data = path.read_bytes()
    fx3cap_header_ok = len(data) >= len(HEADER) and data[:len(HEADER)] == HEADER
    raw_dbgc_header_ok = len(data) >= len(RAW_MAGIC) and data[:len(RAW_MAGIC)] == RAW_MAGIC
    header_ok = fx3cap_header_ok or raw_dbgc_header_ok
    size_ok = ((fx3cap_header_ok and len(data) == EXPECTED_SIZE)
               or (raw_dbgc_header_ok and len(data) == PAYLOAD_SIZE))
    capture_format = ("fx3cap03" if fx3cap_header_ok else
                      "ramoops_dbgc_raw" if raw_dbgc_header_ok else "unknown")
    payload = data[len(HEADER):] if fx3cap_header_ok else data
    nonzero = sum(byte != 0 for byte in payload)
    text = payload.decode("utf-8", errors="replace")
    lines = [KMSG_PREFIX.sub("", line) for line in text.splitlines()]
    banner = bool(re.search(r"Linux version 5\.15\.197(?:[-\s]|$)", text))
    module_rc = parse_load_rc(lines)
    # The pre-TLMM isolator logs the PDC module return code with an FX3ISO tag
    # so it remains distinguishable from the ordinary module load sequence.
    # Older isolator builds wrote the value in the immediately following
    # /dev/kmsg record; newer ones emit the whole marker in one record.
    pdc_iso_rc: str | None = None
    iso_markers: dict[str, str] = {}
    for i, line in enumerate(lines):
        m = re.search(r"FX3ISO: pdc_after load_rc=\s*(-?\d+)", line)
        if not m and "FX3ISO: pdc_after load_rc=" in line:
            m = next((re.fullmatch(r"\s*(-?\d+)\s*", lines[j])
                      for j in range(i + 1, min(i + 4, len(lines)))
                      if re.fullmatch(r"\s*(-?\d+)\s*", lines[j])), None)
        if m:
            pdc_iso_rc = m.group(1)
        for key in ("pdc_before load_rc", "pdc_load_before rc", "pdc_after bound",
                    "kexec_file_load_rc", "kexec_file_load_failed rc",
                    "kona_child_before_load rc", "kona_child_fork_rc",
                    "kona_parent_wait_finished rc", "kona_child_return rc",
                    "pre_kona_kexec_stage_rc", "kona_bind_child_started rc",
                    "kona_bind_child_fork_rc", "kona_override_write_rc",
                    "kona_bind_before rc", "kona_bind_return rc",
                    "panic_on_oops_write_rc", "panic_timeout_write_rc"):
            marker = f"FX3ISO: {key}="
            if marker not in line:
                continue
            value = re.search(re.escape(marker) + r"\s*(-?\d+)", line)
            if not value:
                value = next((re.fullmatch(r"\s*(-?\d+)\s*", lines[j])
                              for j in range(i + 1, min(i + 4, len(lines)))
                              if re.fullmatch(r"\s*(-?\d+)\s*", lines[j])), None)
            if value:
                iso_markers[key] = value.group(1)
    if pdc_iso_rc is not None and "qcom-pdc.ko" not in module_rc:
        module_rc["qcom-pdc.ko"] = pdc_iso_rc
    bound = [line for line in lines if "FX3DIAG:" in line and
             ("BOUND" in line or "bound" in line or "deferred" in line or "UDC" in line)]
    spmi_devices: list[dict[str, str]] = []
    pending_spmi: dict[str, str] | None = None
    deferred_devices: list[str] = []
    in_deferred = False
    for line in lines:
        if "FX3DIAG: deferred-list:" in line:
            in_deferred = True
            continue
        if in_deferred:
            if "FX3DIAG:" in line:
                in_deferred = False
            elif line.strip():
                deferred_devices.append(line.strip())
        marker = "FX3DIAG: spmi-device"
        if marker in line:
            pending_spmi = {"name": line.split(marker, 1)[1].strip(), "state": "unknown"}
            continue
        if pending_spmi is None:
            continue
        item = line.strip()
        if item in ("BOUND", "not-bound"):
            pending_spmi["state"] = item
            spmi_devices.append(pending_spmi)
            pending_spmi = None
        elif not pending_spmi["name"] and item and "FX3DIAG:" not in item:
            pending_spmi["name"] = item
    spmi_peripherals = [item for item in spmi_devices if item["name"] != "spmi-0"]
    spmi_total = spmi_bound = None
    for i, line in enumerate(lines):
        if "FX3DIAG: SPMI devices total=" not in line:
            continue
        tail = line.split("total=", 1)[1].strip()
        mt = re.search(r"\d+", tail)
        if not mt:
            mt = next((re.search(r"\d+", lines[j]) for j in range(i + 1, min(i + 4, len(lines)))
                       if re.search(r"\d+", lines[j])), None)
        if mt:
            spmi_total = int(mt.group(0))
        for j in range(i + 1, min(i + 8, len(lines))):
            if "bound=" not in lines[j]:
                continue
            mb = re.search(r"bound=\s*(-?\d+)", lines[j])
            if not mb:
                mb = next((re.fullmatch(r"\s*(\d+)\s*", lines[k]) for k in range(j + 1, min(j + 4, len(lines)))
                           if re.fullmatch(r"\s*(\d+)\s*", lines[k])), None)
            if mb:
                spmi_bound = int(mb.group(1))
            break
        break
    required = {
        "qti-regmap-debugfs.ko": module_rc.get("qti-regmap-debugfs.ko", "MISSING"),
        "spmi-pmic-arb.ko": module_rc.get("spmi-pmic-arb.ko", "MISSING"),
        "qcom-spmi-pmic.ko": module_rc.get("qcom-spmi-pmic.ko", "MISSING"),
        "pinctrl-spmi-gpio.ko": module_rc.get("pinctrl-spmi-gpio.ko", "MISSING"),
        "qcom-pdc.ko": module_rc.get("qcom-pdc.ko", "MISSING"),
        "qpnp-smb5-main.ko": module_rc.get("qpnp-smb5-main.ko", "MISSING"),
        "qpnp-pdphy.ko": module_rc.get("qpnp-pdphy.ko", "MISSING"),
        "usbpd.ko": module_rc.get("usbpd.ko", "MISSING"),
    }
    pmic_stack_ok = (required["qti-regmap-debugfs.ko"] == "0"
                     and required["spmi-pmic-arb.ko"] == "0"
                     and required["qcom-spmi-pmic.ko"] == "0"
                     and spmi_bound is not None and spmi_bound > 0)
    pdc_bound = any("pdc-BOUND" in line for line in lines)
    pmic_pdc_chain_verified = pmic_stack_ok and required["qcom-pdc.ko"] == "0" and pdc_bound
    pmic_gpio_live: dict[str, dict[str, object]] = {}
    for line in lines:
        match = re.search(
            r"FX3DIAG: PMIC-GPIO-LIVE name=(\S+).*?compatible=(\S+)"
            r".*?reg_hex=([0-9a-f]+).*?driver=(bound|unbound)", line,
        )
        if not match:
            continue
        name, compatible, reg_hex, driver = match.groups()
        reg_bytes = bytes.fromhex(reg_hex)
        reg_values = struct.unpack(">" + "I" * (len(reg_bytes) // 4), reg_bytes) if reg_bytes and len(reg_bytes) % 4 == 0 else ()
        pmic_gpio_live[name] = {
            "compatible": compatible,
            "reg_hex": reg_hex,
            "reg_size": reg_values[1] if len(reg_values) > 1 else None,
            "driver": driver,
        }
    pmic_gpio_core_dt_mapping_ok = all(
        name in pmic_gpio_live
        and pmic_gpio_live[name]["compatible"] == "qcom,spmi-gpio"
        and pmic_gpio_live[name]["reg_size"] == expected_window
        and pmic_gpio_live[name]["driver"] == "bound"
        for name, expected_window in PMIC_GPIO_CORE_EXPECTED.items()
    )
    generic_gpio_mappings: list[dict[str, int]] = []
    for line in lines:
        match = re.search(r"PMIC_GPIO_GENERIC reg_size=0x([0-9a-fA-F]+) ngpios=(\d+)", line)
        if match:
            generic_gpio_mappings.append({"reg_size": int(match.group(1), 16), "ngpios": int(match.group(2))})
    expected_gpio_counts = Counter(
        (window, window // 0x100) for window in PMIC_GPIO_CORE_EXPECTED.values()
    )
    observed_gpio_counts = Counter(
        (item["reg_size"], item["ngpios"]) for item in generic_gpio_mappings
    )
    pmic_gpio_mapping_logs_ok = all(
        observed_gpio_counts[key] >= count for key, count in expected_gpio_counts.items()
    )
    pmic_gpio_provider_verified = (
        required["pinctrl-spmi-gpio.ko"] == "0"
        and pmic_gpio_core_dt_mapping_ok
        and pmic_gpio_mapping_logs_ok
    )
    pmic_gpio_auxiliary = {
        name: pmic_gpio_live.get(name)
        for name in PMIC_GPIO_AUXILIARY_EXPECTED
    }
    module_chain_verified = pmic_pdc_chain_verified and pmic_gpio_provider_verified
    smb5_bound = any("FX3DIAG: SMB5 BOUND" in line for line in lines)
    pdphy_bound = any("FX3DIAG: PDPHY BOUND" in line for line in lines)
    tlmm_live: dict[str, object] = {}
    for line in lines:
        match = re.search(
            r"FX3DIAG: TLMM-LIVE dt_compatible=(\S+).*?dt_status=(\S+)"
            r".*?dt_reg_hex=(\S+).*?wakeup_parent_hex=(\S+)"
            r".*?modalias=(\S+).*?driver_override=(\S+)"
            r".*?device_driver=(bound|unbound).*?driver_registered=(\d+)"
            r".*?uevent=(.*)$",
            line,
        )
        if match:
            compatible, status, reg_hex, wakeup_parent_hex, modalias, override, driver, registered, uevent = match.groups()
            tlmm_live = {
                "compatible": compatible,
                "status": status,
                "reg_hex": reg_hex,
                "wakeup_parent_hex": wakeup_parent_hex,
                "modalias": modalias,
                "driver_override": override,
                "driver": driver,
                "driver_registered": registered == "1",
                "uevent": uevent,
            }
            break
    tlmm_bound = tlmm_live.get("driver") == "bound"
    usb_supplier_chain_verified = (module_chain_verified and tlmm_bound
                                   and required["qpnp-smb5-main.ko"] == "0"
                                   and required["qpnp-pdphy.ko"] == "0"
                                   and required["usbpd.ko"] == "0"
                                   and smb5_bound and pdphy_bound)
    valid = header_ok and size_ok and nonzero > 0 and banner
    return {
        "file": str(path),
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "wire_header": data[:len(HEADER)].decode("ascii", errors="replace") if data else "",
        "capture_format": capture_format,
        "fx3cap_header_ok": fx3cap_header_ok,
        "raw_dbgc_header_ok": raw_dbgc_header_ok,
        "header_ok": header_ok,
        "expected_size": EXPECTED_SIZE,
        "accepted_sizes": {"fx3cap03": EXPECTED_SIZE, "ramoops_dbgc_raw": PAYLOAD_SIZE},
        "size_ok": size_ok,
        "payload_bytes": len(payload),
        "payload_nonzero_bytes": nonzero,
        "kernel_5_15_197_banner": banner,
        "capture_valid": valid,
        "module_load_rc": module_rc,
        "isolation_markers": iso_markers,
        "required_module_rc": required,
        "spmi_device_total": spmi_total,
        "spmi_device_bound": spmi_bound,
        "spmi_device_details": spmi_devices,
        "spmi_peripheral_total": len(spmi_peripherals),
        "spmi_peripheral_bound": sum(item["state"] == "BOUND" for item in spmi_peripherals),
        "pmic_stack_verified": pmic_stack_ok,
        "pdc_bound": pdc_bound,
        "pmic_pdc_chain_verified": pmic_pdc_chain_verified,
        "pmic_gpio_devices": pmic_gpio_live,
        "pmic_gpio_expected_windows": PMIC_GPIO_EXPECTED,
        "pmic_gpio_core_expected_windows": PMIC_GPIO_CORE_EXPECTED,
        "pmic_gpio_auxiliary_expected_windows": PMIC_GPIO_AUXILIARY_EXPECTED,
        "pmic_gpio_runtime_mappings": generic_gpio_mappings,
        "pmic_gpio_dt_mapping_verified": pmic_gpio_core_dt_mapping_ok,
        "pmic_gpio_mapping_logs_verified": pmic_gpio_mapping_logs_ok,
        "pmic_gpio_provider_verified": pmic_gpio_provider_verified,
        "pmic_gpio_auxiliary_devices": pmic_gpio_auxiliary,
        "diagnostic_chain_verified": module_chain_verified,
        "tlmm_device": tlmm_live,
        "tlmm_bound": tlmm_bound,
        "tlmm_driver_module_rc": {
            name: module_rc.get(name, "MISSING")
            for name in ("pinctrl-msm.ko", "pinctrl-kona.ko")
        },
        "smb5_bound": smb5_bound,
        "pdphy_bound": pdphy_bound,
        "usb_supplier_chain_verified": usb_supplier_chain_verified,
        "bound_and_deferred_diagnostics": bound,
        "deferred_devices": deferred_devices,
        "fx3diag_lines": [line for line in lines if "FX3DIAG:" in line],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("capture", type=Path)
    ap.add_argument("--report", type=Path)
    args = ap.parse_args()
    result = validate(args.capture)
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered)
    print(rendered, end="")
    return 0 if result["capture_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
