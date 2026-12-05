#!/usr/bin/env python3
"""Validate the offline WiFi-8b module bundle and pinned symbol cohort."""
from __future__ import annotations

import hashlib
import json
import subprocess
from collections import defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parents[1]
ROOT = OUT.parents[1]
BASE = ROOT / "review-wifi-20261205"
KERNEL = Path("/home/bruce/kernel_build/.kernel-sources/e5-src")
HOST = BASE / "wifi-8/work/pci-msm"
PEER = OUT / "work/routeB-peer-providers.Module.symvers"
PLATFORM = OUT / "work/wlan-src/platform/Module.symvers"
WIFI = OUT / "wifi-modules"
VERMAGIC = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"


def run(*args: str) -> str:
    return subprocess.check_output(args, text=True).strip()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def module_versions(path: Path) -> dict[str, str]:
    return {
        symbol: crc.lower()
        for crc, symbol in (line.split(None, 1) for line in run("modprobe", "--show-modversions", str(path)).splitlines())
    }


def module_exports(path: Path) -> dict[str, str]:
    proc = subprocess.run(["modprobe", "--show-exports", str(path)], text=True, capture_output=True)
    if proc.returncode and "No data available" not in proc.stderr:
        raise RuntimeError(f"cannot inspect exports for {path}: {proc.stderr.strip()}")
    return {
        symbol: crc.lower()
        for crc, symbol in (line.split(None, 1) for line in proc.stdout.splitlines())
    }


def read_symvers(path: Path) -> dict[str, list[dict[str, str]]]:
    result: dict[str, list[dict[str, str]]] = defaultdict(list)
    for line in path.read_text(errors="replace").splitlines():
        fields = line.split("\t")
        if len(fields) >= 4:
            result[fields[1]].append({"crc": fields[0].lower(), "module": fields[2], "source": str(path)})
    return result


old_cnss = BASE / "wifi-7/wifi-modules/60-cnss2.ko"
new_cnss = WIFI / "60-cnss2.ko"
host_module = BASE / "wifi-8/wifi-modules/00-pci-msm-drv.ko"
host_symvers = HOST / "Module.symvers"
old_imports, new_imports = module_versions(old_cnss), module_versions(new_cnss)
old_exports, new_exports = module_exports(old_cnss), module_exports(new_cnss)
removed_imports = sorted(set(old_imports) - set(new_imports))
added_imports = {name: new_imports[name] for name in sorted(set(new_imports) - set(old_imports))}
changed_imports = {
    name: {"old": old_imports[name], "new": new_imports[name]}
    for name in sorted(set(old_imports) & set(new_imports))
    if old_imports[name] != new_imports[name]
}
export_changes = {
    "removed": sorted(set(old_exports) - set(new_exports)),
    "added": {name: new_exports[name] for name in sorted(set(new_exports) - set(old_exports))},
    "changed": {
        name: {"old": old_exports[name], "new": new_exports[name]}
        for name in sorted(set(old_exports) & set(new_exports))
        if old_exports[name] != new_exports[name]
    },
}

symvers_paths = [KERNEL / "Module.symvers", PLATFORM, PEER, host_symvers]
providers: dict[str, list[dict[str, str]]] = defaultdict(list)
for path in symvers_paths:
    for symbol, entries in read_symvers(path).items():
        providers[symbol].extend(entries)

unresolved, crc_mismatches = [], []
for symbol, imported_crc in new_imports.items():
    matches = providers.get(symbol, [])
    if not matches:
        unresolved.append(symbol)
    elif not any(entry["crc"] == imported_crc for entry in matches):
        crc_mismatches.append({"symbol": symbol, "import_crc": imported_crc, "providers": matches})

bundle_modules = sorted(WIFI.glob("*.ko"))
module_exports_by_file = {path.name: module_exports(path) for path in bundle_modules}
peer_modules = [
    BASE / "wifi-8/work/wifi4-replacements/pinctrl-msm.ko",
    BASE / "wifi-8/work/wifi4-replacements/qmi_helpers.ko",
    BASE / "wifi-8/work/wifi4-replacements/mhi.ko",
]
clang = Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang")
package_exports = dict(module_exports_by_file)
package_exports.update({path.name: module_exports(path) for path in peer_modules})
export_owners: dict[str, list[dict[str, str]]] = defaultdict(list)
for filename, symbol_map in package_exports.items():
    for symbol, crc in symbol_map.items():
        export_owners[symbol].append({"module": filename, "crc": crc})
export_collisions = {symbol: owners for symbol, owners in export_owners.items() if len(owners) > 1}

expected_bundle_names = [
    "00-pci-msm-drv.ko", "05-cfg80211.ko", "10-qrtr-mhi.ko", "20-cnss_prealloc.ko",
    "30-cnss_utils.ko", "40-cnss_plat_ipc_qmi_svc.ko", "45-wlan_firmware_service.ko",
    "50-cnss_nl.ko", "60-cnss2.ko", "90-qca_cld3_wlan.ko",
]
actual_bundle_names = [path.name for path in bundle_modules]
vermagic = run("modinfo", "-F", "vermagic", str(new_cnss))
host_exports = read_symvers(host_symvers)
module_layout_crc = new_imports.get("module_layout")
host_import_crc = new_imports.get("msm_pcie_enumerate")
host_export_entries = host_exports.get("msm_pcie_enumerate", [])
host_export_crc = host_export_entries[0]["crc"] if host_export_entries else None
patched_header = (OUT / "source/pci_platform.h.patched").read_text()
kernel_config = (OUT / "work/kernel-src/.config").read_text(errors="replace")

unchanged_wifi = {}
for name in expected_bundle_names:
    if name in {"00-pci-msm-drv.ko", "60-cnss2.ko"}:
        continue
    path = WIFI / name
    baseline = BASE / "wifi-7/wifi-modules" / name
    unchanged_wifi[name] = {"sha256": sha(path), "baseline_sha256": sha(baseline), "identical": sha(path) == sha(baseline)}

dt_overlay = OUT / "dt/wifi8-integrated.dtbo"
required_conditions = {
    "exact_vermagic": vermagic == VERMAGIC,
    "module_layout_crc": module_layout_crc == "0x0222dd63",
    "only_new_import_is_host_api": not removed_imports and not changed_imports and added_imports == {"msm_pcie_enumerate": "0x83a5a53a"},
    "exports_match_wifi7": not any(export_changes.values()),
    "host_import_crc_matches_host_export": host_import_crc == "0x83a5a53a" and host_export_crc == host_import_crc,
    "all_imports_resolved_with_exact_crc": not unresolved and not crc_mismatches,
    "no_package_export_collisions": not export_collisions,
    "bundle_names_exact": actual_bundle_names == expected_bundle_names,
    "helpers_and_qcacld_unchanged": all(item["identical"] for item in unchanged_wifi.values()),
    "integrated_dt_overlay_matches_wifi8": sha(dt_overlay) == "1b1ac00e55b58b6df042ec6954ee6c62482eb482b4200fe5f49d6d71c5ea7db5",
    "handoff_guard_and_existing_rescan_preserved": all(token in patched_header for token in (
        "extern int msm_pcie_enumerate(u32 rc_idx);",
        "plat_priv->device_id != QCA6390_DEVICE_ID || rc_num != 0",
        "ret = msm_pcie_enumerate(0);",
        "return ret;",
        "pci_lock_rescan_remove();",
        "pci_rescan_bus(bus);",
        "pci_unlock_rescan_remove();",
    )),
    "no_CONFIG_PCI_MSM_enabled": "CONFIG_PCI_MSM=y" not in kernel_config and "CONFIG_PCI_MSM=m" not in kernel_config,
    "recovered_pci_c_matches_source_checkpoint": sha(OUT / "source/recovered-cnss2-pci.c") == "4617a0c1eff231e823fb33f562a4fe6857f7864a19338f5dd1b695be85b13dc8",
}

result = {
    "status": "PASS" if all(required_conditions.values()) else "FAIL",
    "required_conditions": required_conditions,
    "kernel": {
        "release": run("make", "-s", "-C", str(KERNEL), "kernelrelease"),
        "Module.symvers_sha256": sha(KERNEL / "Module.symvers"),
        "vmlinux.symvers_sha256": sha(KERNEL / "vmlinux.symvers"),
        "module_layout_crc": module_layout_crc,
    },
    "build_inputs": {
        "toolchain": run(str(clang), "--version").splitlines()[0],
        "KBUILD_EXTRA_SYMBOLS": [
            {"path": str(host_symvers), "sha256": sha(host_symvers)},
            {"path": str(PEER), "sha256": sha(PEER)},
        ],
        "routeB_peer_provider_modules": [
            {"name": path.name, "sha256": sha(path)} for path in peer_modules
        ],
        "built_platform_Module.symvers_sha256": sha(PLATFORM),
        "CONFIG_PCI_MSM_enabled": "CONFIG_PCI_MSM=y" in kernel_config or "CONFIG_PCI_MSM=m" in kernel_config,
    },
    "host": {"module_sha256": sha(host_module), "enumerate_export_crc": host_export_crc, "Module.symvers_sha256": sha(host_symvers)},
    "source": {
        "baseline_source_commit": "fab0f1e42911a3463ea1f89ae826465bfa390969",
        "baseline_path": "fx3_device_analysis/review-wifi-20261204/stage1/work/wlan-src/platform/cnss2/pci.c",
        "recovered_cnss2_pci_sha256": sha(OUT / "source/recovered-cnss2-pci.c"),
        "baseline_pci_platform_header_sha256": sha(OUT / "source/pci_platform.h.baseline"),
        "patched_pci_platform_header_sha256": sha(OUT / "source/pci_platform.h.patched"),
        "routeB_build_tree_directly_recovered": False,
        "provenance_note": "Recovered from the staged WLAN tree named as the Route B source in wifi-2-routeB/REPORT.md; exact target source hash and shipped CNSS2 import/export ABI map match are checked below.",
    },
    "module": {
        "file": str(new_cnss.relative_to(OUT)),
        "sha256": sha(new_cnss),
        "size": new_cnss.stat().st_size,
        "vermagic": vermagic,
        "imports": len(new_imports),
        "exports": len(new_exports),
        "old_wifi7_imports": len(old_imports),
        "old_wifi7_exports": len(old_exports),
        "removed_imports": removed_imports,
        "added_imports": added_imports,
        "changed_imports": changed_imports,
        "export_changes": export_changes,
    },
    "closure": {"unresolved": unresolved, "crc_mismatches": crc_mismatches, "export_collisions": export_collisions},
    "unchanged_wifi_modules": unchanged_wifi,
    "bundle": {
        "files": [{"path": path.relative_to(OUT).as_posix(), "sha256": sha(path), "size": path.stat().st_size} for path in bundle_modules],
        "dt_overlay": {"path": str(dt_overlay.relative_to(OUT)), "sha256": sha(dt_overlay), "size": dt_overlay.stat().st_size},
        "audio_policy": "Inherited from the integrated package; WiFi-8b does not replace TFA, machine, audio-extend, or Q6 providers.",
    },
}
(OUT / "validation.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps({"status": result["status"], "required_conditions": required_conditions}, indent=2))
if result["status"] != "PASS":
    raise SystemExit(1)
