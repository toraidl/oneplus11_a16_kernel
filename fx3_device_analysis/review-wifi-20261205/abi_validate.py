#!/usr/bin/env python3
"""Check rebuilt WiFi module ABI and existing touch/audio module providers."""
import gzip
import json
import runpy
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
R = ROOT.parent
VMLINUX_SYMVERS = ROOT / "build/kernel-src/Module.symvers"
PLATFORM_SYMVERS = ROOT / "build/wlan-src/platform/Module.symvers"
QCA_SYMVERS = ROOT / "build/wlan-src/qcacld-3.0/Module.symvers"
STAGE6_SYMVERS = R / "review-wifi-20261204/stage1/work/stage6-extra.symvers"
WIFI_DIR = ROOT / "wifi-modules"
BASE_IMAGE = R / "review-touch-geni-20261205/touch-neon4/boot-stage13-touch-neon4.img"
BASE_SHA = "775f4250d68dc3707e9a390bf19d4a8a21b001e078e2bcae113217b17bee2209"
VERMAGIC = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"
LLVM_NM = Path("/home/bruce/ofox_14/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-nm")

BASE_BUILD = runpy.run_path(str(R / "review-e5d0-kgsl-full-20261203/pack.py"))["BUILD"]
SPLIT_FOOTER = runpy.run_path(
    str(R / "review-e5d9-audio-integration-v5-20261203/pack.py")
)["split_footer"]
CPIO_ENTRIES = runpy.run_path(
    str(R / "review-e5d9-audio-integration-v8-20261203/slice-combined-v2.21/tools/edit-initramfs-v2.py")
)["entries"]


def run(*args: str) -> str:
    return subprocess.check_output(args, text=True).strip()


def read_symvers(paths):
    result = {}
    for path in paths:
        for line in path.read_text(errors="replace").splitlines():
            fields = line.split("\t")
            if len(fields) >= 4:
                result[fields[1]] = {
                    "crc": fields[0].lower(), "module": fields[2], "source": str(path)
                }
    return result


def module_imports(path):
    result = []
    for line in run("modprobe", "--show-modversions", str(path)).splitlines():
        crc, symbol = line.split(None, 1)
        result.append((symbol, crc.lower()))
    return result


def module_exports(path):
    result = {}
    proc = subprocess.run(
        ["modprobe", "--show-exports", str(path)], text=True, capture_output=True
    )
    if proc.returncode:
        return result
    for line in proc.stdout.splitlines():
        crc, symbol = line.split(None, 1)
        result[symbol] = {"crc": crc.lower(), "module": path.name, "source": str(path)}
    return result


def merge_exports(dst, src):
    for symbol, info in src.items():
        dst.setdefault(symbol, info)


def main():
    module_symvers = [VMLINUX_SYMVERS, PLATFORM_SYMVERS, QCA_SYMVERS, STAGE6_SYMVERS]
    exports = read_symvers(module_symvers)
    wifi_modules = sorted(WIFI_DIR.glob("*.ko"))
    expected_names = [
        "00-cfg80211.ko", "10-qrtr-mhi.ko", "20-cnss_prealloc.ko",
        "30-cnss_utils.ko", "40-cnss_plat_ipc_qmi_svc.ko",
        "45-wlan_firmware_service.ko", "50-cnss_nl.ko", "60-cnss2.ko",
        "90-qca_cld3_wlan.ko",
    ]
    assert [m.name for m in wifi_modules] == expected_names

    wifi_result, providers, warnings = [], {}, []
    for module in wifi_modules:
        vermagic = run("modinfo", "-F", "vermagic", str(module))
        depends = [x for x in run("modinfo", "-F", "depends", str(module)).split(",") if x]
        assert vermagic == VERMAGIC, f"vermagic mismatch: {module.name}: {vermagic}"
        imports = module_imports(module)
        mismatch, missing = [], []
        for symbol, crc in imports:
            if symbol == "module_layout":
                continue
            provider = exports.get(symbol)
            if not provider:
                missing.append(symbol)
            elif provider["crc"] != crc:
                mismatch.append({"symbol": symbol, "module_crc": crc, "provider": provider})
            else:
                providers[symbol] = provider
        assert not mismatch, f"CRC mismatch in {module.name}: {mismatch[:5]}"
        assert not missing, f"unresolved CRC provider in {module.name}: {missing[:5]}"
        wifi_result.append({
            "file": module.name,
            "module_name": run("modinfo", "-F", "name", str(module)),
            "vermagic": vermagic,
            "depends": depends,
            "import_count": len(imports),
            "crc_mismatch_count_vs_new_symvers_and_pinned_provider": 0,
            "unresolved_count": 0,
        })

    # Verify each undefined ELF symbol has a provider in the new kernel,
    # freshly-built WiFi peers, or the pinned base pinctrl export.
    exported_names = set(exports)
    wifi_unresolved = {}
    for module in wifi_modules:
        undefined = {
            line.split()[-1]
            for line in run(str(LLVM_NM), "-u", str(module)).splitlines()
            if line.strip()
        }
        missing = sorted(undefined - exported_names)
        if missing:
            wifi_unresolved[module.name] = missing
    assert not wifi_unresolved, f"unresolved ELF symbols: {wifi_unresolved}"

    # Numeric filename order is the loader order. Shared Stage6 providers are
    # already loaded from the unchanged ramdisk modules.load.
    bundled = {run("modinfo", "-F", "name", str(m)): i for i, m in enumerate(wifi_modules)}
    base_preloaded = {"mhi", "qrtr", "qmi_helpers", "pinctrl-msm"}
    for i, module in enumerate(wifi_modules):
        for dep in wifi_result[i]["depends"]:
            assert dep in base_preloaded or (dep in bundled and bundled[dep] < i), (
                f"load order violation: {module.name} needs {dep}"
            )

    # Read existing ramdisk modules without changing the input image.
    base = BASE_BUILD["unpack"](BASE_BUILD["checked"](BASE_IMAGE, BASE_SHA))
    archive, _footer = SPLIT_FOOTER(base["ramdisk"])
    base_exports, base_module_names = {}, []
    with tempfile.TemporaryDirectory(prefix="wifi-base-modules-") as tmp:
        for entry in CPIO_ENTRIES(gzip.decompress(archive)):
            name = entry[0].decode(errors="replace")
            if not name.endswith(".ko"):
                continue
            path = Path(tmp) / name.rsplit("/", 1)[-1]
            path.write_bytes(entry[2])
            base_module_names.append(path.name)
            merge_exports(base_exports, module_exports(path))

    local_roots = [
        R / "review-touch-geni-20261205",
        R / "review-input-20261204/ko",
    ]
    local_exports = {}
    for local_root in local_roots:
        for path in local_root.rglob("*.ko"):
            merge_exports(local_exports, module_exports(path))

    wifi_base_provider_result = []
    for module in wifi_modules:
        matches, mismatches = 0, []
        for symbol, crc in module_imports(module):
            if symbol == "module_layout" or symbol not in base_exports:
                continue
            if base_exports[symbol]["crc"] == crc:
                matches += 1
            else:
                mismatches.append({
                    "symbol": symbol,
                    "module_crc": crc,
                    "unchanged_ramdisk_provider": base_exports[symbol],
                })
        wifi_base_provider_result.append({
            "file": module.name,
            "imports_with_base_ramdisk_provider": matches + len(mismatches),
            "crc_matches": matches,
            "crc_mismatches": len(mismatches),
            "mismatch_symbols": mismatches,
        })

    preserved_modules = [
        R / "review-touch-geni-20261205/touch-neon3/17-oplus_bsp_tp_comon.ko",
        *sorted((R / "review-touch-geni-20261205/audio-native/ko").glob("*.ko")),
    ]
    existing_result = []
    for module in preserved_modules:
        direct, external, mismatch, unresolved = 0, 0, [], []
        for symbol, crc in module_imports(module):
            if symbol == "module_layout":
                continue
            current = exports.get(symbol)
            if current and current["crc"] == crc:
                direct += 1
                continue
            # These modules are not repacked; the unchanged base modules and
            # previously validated companion modules must supply old-tree APIs.
            actual = base_exports.get(symbol) or local_exports.get(symbol)
            if actual and actual["crc"] == crc:
                external += 1
                continue
            if current or actual:
                mismatch.append({
                    "symbol": symbol,
                    "import_crc": crc,
                    "new_symvers_crc": current["crc"] if current else None,
                    "preserved_provider": actual,
                })
            else:
                unresolved.append(symbol)
        assert not mismatch, f"preserved module CRC/provider mismatch: {module.name}: {mismatch[:5]}"
        assert not unresolved, f"preserved module import has no local/preserved provider: {module.name}: {unresolved}"
        existing_result.append({
            "file": str(module),
            "import_count": len(module_imports(module)),
            "matched_new_symvers": direct,
            "matched_unchanged_ramdisk_or_local_companion_provider": external,
            "provider_crc_mismatch_count": 0,
            "unresolved_count": 0,
        })

    validation_path = ROOT / "validation.json"
    validation = json.loads(validation_path.read_text())
    validation["abi"] = {
        "release": run("cat", str(ROOT / "build/kernel-src/include/config/kernel.release")),
        "wifi_modules": wifi_result,
        "wifi_unresolved_symbols": 0,
        "wifi_crc_mismatches_vs_new_symvers_and_existing_pinctrl_provider": 0,
        "wifi_imports_against_unchanged_base_ramdisk_providers": wifi_base_provider_result,
        "load_order_valid": True,
        "base_ramdisk_modules_inspected": len(base_module_names),
        "preserved_touch_audio_modules": existing_result,
        "preserved_touch_audio_crc_mismatches_or_unresolved": 0,
        "known_stage6_cross_tree_provider_note": (
            "Touch/audio imports resolve to the unchanged ramdisk or local companion modules. "
            "Some WiFi dependencies use the existing cross-tree module-version bypass; "
            "their runtime ABI behavior remains untested."
        ),
    }
    validation_path.write_text(json.dumps(validation, indent=2) + "\n")

    lines = [
        "WiFi modules: 9/9 exact vermagic; zero CRC mismatches against the new kernel / peer Module.symvers.",
        "WiFi undefined symbols: zero after including pinned Stage6 pinctrl-msm export.",
        "Numeric load order: valid; base providers preloaded: mhi, qrtr, qmi_helpers, pinctrl-msm.",
        f"Base ramdisk modules checked for existing exports: {len(base_module_names)}.",
    ]
    base_mismatches = sum(row["crc_mismatches"] for row in wifi_base_provider_result)
    lines.append(
        f"WiFi imports compared with same-name exports in unchanged base ramdisk: "
        f"{base_mismatches} CRC differences (cross-tree provider set; details in validation.json)."
    )
    for row in existing_result:
        lines.append(
            f"{Path(row['file']).name}: {row['import_count']} imports, "
            f"{row['matched_new_symvers']} matched new symvers, "
            f"{row['matched_unchanged_ramdisk_or_local_companion_provider']} matched preserved providers, "
            "zero CRC mismatches/unresolved."
        )
    lines.append(
        "Runtime module-version bypass remains a cross-tree prerequisite for Stage6 provider modules; "
        "static ABI checks do not establish runtime behavior."
    )
    (ROOT / "abi-check.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
