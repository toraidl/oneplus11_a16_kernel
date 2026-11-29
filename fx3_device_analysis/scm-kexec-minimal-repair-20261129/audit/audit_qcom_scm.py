#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
MODULE = TASK / "source/qcom-scm/qcom-scm.ko"
STOCK_MODULE = Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/drivers/firmware/qcom-scm.ko")
KERNEL_IMAGE = Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/arch/arm64/boot/Image")
VMLINUX = Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/vmlinux")
KERNEL_SYMVERS = Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/Module.symvers")
PEER_SYMVERS = Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/Module.symvers")
OUT = TASK / "audit/qcom-scm-abi-audit.json"

EXPECTED = {
    "kernel_image_sha256": "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d",
    "vmlinux_sha256": "8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0",
    "kernel_symvers_sha256": "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f",
    "peer_symvers_sha256": "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae",
    "stock_module_sha256": "7a6588626482ed11dd8475074febecec3fe304437d3cd26d0bc83f04494d34b1",
}

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def parse_symvers(path: Path) -> dict[str, dict[str, str | int]]:
    out: dict[str, dict[str, str | int]] = {}
    conflicts = []
    for lineno, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
        fields = line.split("\t")
        if len(fields) < 3 or not fields[0].startswith("0x"):
            continue
        crc, name, module = int(fields[0], 16), fields[1], fields[2]
        if name in out and out[name]["crc"] != crc:
            conflicts.append({"name": name, "line": lineno, "old": out[name]["crc_hex"], "new": hex(crc)})
        out[name] = {"crc": crc, "crc_hex": f"0x{crc:08x}", "module": module, "line": lineno}
    if conflicts:
        raise ValueError(f"conflicting duplicate CRCs in {path}: {conflicts[:5]}")
    return out

def run(args: list[str]) -> str:
    r = subprocess.run(args, capture_output=True, text=True, check=False)
    if r.returncode:
        raise RuntimeError(f"{args[0]} failed: {r.stderr.strip()}")
    return r.stdout

def modversions(path: Path) -> list[tuple[str, int]]:
    rows = []
    for line in run(["modprobe", "--show-modversions", str(path)]).splitlines():
        f = line.split()
        if len(f) >= 2 and f[0].startswith("0x"):
            rows.append((f[1], int(f[0], 16)))
    return rows

def undefined_nm(path: Path) -> set[str]:
    result = set()
    for line in run(["nm", "-u", str(path)]).splitlines():
        f = line.split()
        if f:
            result.add(f[-1])
    return result

def vmlinux_crcs(path: Path) -> dict[str, int]:
    out = {}
    for line in run(["nm", "-a", str(path)]).splitlines():
        f = line.split()
        if len(f) >= 3 and f[-1].startswith("__crc_"):
            try:
                out[f[-1][6:]] = int(f[0], 16)
            except ValueError:
                pass
    return out

def main() -> int:
    actual = {
        "kernel_image_sha256": sha256(KERNEL_IMAGE),
        "vmlinux_sha256": sha256(VMLINUX),
        "kernel_symvers_sha256": sha256(KERNEL_SYMVERS),
        "peer_symvers_sha256": sha256(PEER_SYMVERS),
        "stock_module_sha256": sha256(STOCK_MODULE),
    }
    mismatched_inputs = {k: {"expected": v, "actual": actual[k]} for k, v in EXPECTED.items() if actual[k] != v}

    kernel = parse_symvers(KERNEL_SYMVERS)
    peer = parse_symvers(PEER_SYMVERS)
    vm_crc = vmlinux_crcs(VMLINUX)
    mv = modversions(MODULE)
    stock_mv = modversions(STOCK_MODULE)
    und = undefined_nm(MODULE)
    mv_names = {n for n, _ in mv}
    stock_names = {n for n, _ in stock_mv}

    rows, mismatches, untracked, direct_crc_mismatches = [], [], [], []
    counts = {"kernel": 0, "peer": 0}
    conflicts = []
    for name, crc in sorted(mv):
        if name in kernel:
            source = "kernel-first"
            expected_crc = kernel[name]["crc"]
            counts["kernel"] += 1
            provider = kernel[name]
            if name in peer and peer[name]["crc"] != kernel[name]["crc"]:
                conflicts.append({"symbol": name, "kernel_crc": kernel[name]["crc_hex"], "peer_crc": peer[name]["crc_hex"]})
            if name in vm_crc and vm_crc[name] != expected_crc:
                direct_crc_mismatches.append({"symbol": name, "symvers_crc": f"0x{expected_crc:08x}", "vmlinux_crc": f"0x{vm_crc[name]:08x}"})
        elif name in peer:
            source = "peer-only"
            expected_crc = peer[name]["crc"]
            counts["peer"] += 1
            provider = peer[name]
        else:
            untracked.append({"symbol": name, "module_crc": f"0x{crc:08x}"})
            rows.append({"symbol": name, "module_crc": f"0x{crc:08x}", "source": "untracked"})
            continue
        row = {"symbol": name, "module_crc": f"0x{crc:08x}", "source": source, "target_crc": f"0x{expected_crc:08x}", "provider": provider["module"]}
        rows.append(row)
        if crc != expected_crc:
            mismatches.append(row)

    undefined_not_modversioned = sorted(und - mv_names)
    modversioned_not_undefined = sorted(mv_names - und)
    added_imports = sorted(mv_names - stock_names)
    removed_imports = sorted(stock_names - mv_names)

    readelf_sections = run(["readelf", "-S", str(MODULE)])
    report = {
        "module": str(MODULE),
        "module_sha256": sha256(MODULE),
        "stock_module": str(STOCK_MODULE),
        "input_hashes": actual,
        "input_hash_mismatches": mismatched_inputs,
        "modversion_import_count": len(mv),
        "stock_modversion_import_count": len(stock_mv),
        "kernel_first_imports": counts["kernel"],
        "peer_only_imports": counts["peer"],
        "crc_mismatches": mismatches,
        "untracked_imports": untracked,
        "kernel_vs_peer_conflicts_among_imports": conflicts,
        "direct_vmlinux_crc_mismatches": direct_crc_mismatches,
        "undefined_symbol_count": len(und),
        "undefined_not_modversioned": undefined_not_modversioned,
        "modversioned_not_undefined": modversioned_not_undefined,
        "added_imports_vs_stock": added_imports,
        "removed_imports_vs_stock": removed_imports,
        "has_btf_section": "\t.BTF" in readelf_sections or "] .BTF" in readelf_sections,
        "all_modversion_crcs_match": not mismatches and not untracked and not direct_crc_mismatches and not mismatched_inputs,
        "rows": rows,
    }
    OUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    summary = {
        "module_sha256": report["module_sha256"],
        "modversion_import_count": len(mv),
        "kernel_first_imports": counts["kernel"],
        "peer_only_imports": counts["peer"],
        "crc_mismatches": len(mismatches),
        "untracked_imports": len(untracked),
        "direct_vmlinux_crc_mismatches": len(direct_crc_mismatches),
        "undefined_not_modversioned": undefined_not_modversioned,
        "modversioned_not_undefined": modversioned_not_undefined,
        "added_imports_vs_stock": added_imports,
        "removed_imports_vs_stock": removed_imports,
        "has_btf_section": report["has_btf_section"],
        "input_hash_mismatches": mismatched_inputs,
        "all_modversion_crcs_match": report["all_modversion_crcs_match"],
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if report["all_modversion_crcs_match"] and not undefined_not_modversioned else 1

if __name__ == "__main__":
    raise SystemExit(main())
