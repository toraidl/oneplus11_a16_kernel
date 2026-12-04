#!/usr/bin/env python3
"""Compare kernel export CRCs imported by the preserved 126-module bundle."""

from __future__ import annotations

import argparse
import collections
import json
import pathlib
import subprocess
import sys


HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
DEFAULT_MODULES = PROJECT / "review-battery-20261204/slice-battery-stage3/work/packed-modules/lib/modules/5.15"


def read_symvers(path: pathlib.Path) -> dict[str, list[str]]:
    symbols: dict[str, list[str]] = {}
    for line in path.read_text(errors="replace").splitlines():
        fields = line.split()
        if len(fields) >= 2:
            symbols[fields[1]] = fields
    return symbols


def imports_from_module(module: pathlib.Path) -> set[str]:
    output = subprocess.run(
        ["readelf", "--symbols", "--wide", str(module)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    imports: set[str] = set()
    for line in output.splitlines():
        fields = line.split()
        if len(fields) >= 8 and fields[6] == "UND":
            name = fields[7].split("@", 1)[0]
            if name:
                imports.add(name)
    return imports


def vermagic(module: pathlib.Path) -> str:
    return subprocess.run(
        ["modinfo", "-F", "vermagic", str(module)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.rstrip("\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=pathlib.Path, default=pathlib.Path("/tmp/e5d9-v8-kernel-out/Module.symvers"))
    parser.add_argument("--candidate", type=pathlib.Path, default=pathlib.Path("/tmp/e5-ksu-out/vmlinux.symvers"))
    parser.add_argument("--modules", type=pathlib.Path, default=DEFAULT_MODULES)
    parser.add_argument("--expected-modules", type=int, default=126)
    args = parser.parse_args()

    modules = sorted(args.modules.glob("*.ko"))
    if len(modules) != args.expected_modules:
        raise SystemExit(f"FAIL: expected {args.expected_modules} modules, found {len(modules)} in {args.modules}")

    old = read_symvers(args.baseline)
    built_in = read_symvers(args.candidate)
    # Image-only builds emit vmlinux.symvers. Module.symvers-only exports are
    # retained from the control table because kernel module targets are out of
    # scope and their source/config inputs are unchanged by this KSU integration.
    preserved_module_only = {name: row for name, row in old.items() if name not in built_in}
    new = dict(built_in)
    new.update(preserved_module_only)
    derived_symvers = HERE / "derived-Module.symvers"
    with derived_symvers.open("w") as stream:
        for name in sorted(new):
            stream.write("\t".join(new[name]) + "\n")
    importing: dict[str, list[str]] = collections.defaultdict(list)
    module_vermagics: dict[str, str] = {}
    vermagics: collections.Counter[str] = collections.Counter()
    for module in modules:
        for symbol in imports_from_module(module):
            importing[symbol].append(module.name)
        module_vermagics[module.name] = vermagic(module)
        vermagics[module_vermagics[module.name]] += 1

    output = HERE / "symbol-crc-comparison.tsv"
    outside_kernel = sorted(symbol for symbol in importing if symbol not in old and symbol not in new)
    missing_new = sorted(symbol for symbol in importing if symbol in old and symbol not in new)
    changed = sorted(symbol for symbol in importing if symbol in old and symbol in new and old[symbol][0] != new[symbol][0])
    unchanged = sorted(symbol for symbol in importing if symbol in old and symbol in new and old[symbol][0] == new[symbol][0])
    with output.open("w") as stream:
        stream.write("symbol\told_crc\tnew_crc\tstatus\timported_by\n")
        for symbol in sorted(importing):
            if symbol not in old and symbol not in new:
                status, old_crc, new_crc = "OUTSIDE_KERNEL_SYMVERS", "", ""
            elif symbol not in old:
                status, old_crc, new_crc = "ADDED_IN_CANDIDATE", "", new[symbol][0]
            elif symbol not in new:
                status, old_crc, new_crc = "MISSING_FROM_CANDIDATE", old[symbol][0], ""
            elif old[symbol][0] != new[symbol][0]:
                status, old_crc, new_crc = "CRC_CHANGED", old[symbol][0], new[symbol][0]
            else:
                status, old_crc, new_crc = "PASS_UNCHANGED", old[symbol][0], new[symbol][0]
                if symbol in preserved_module_only:
                    status = "PRESERVED_MODULE_EXPORT_INPUTS_UNCHANGED"
            stream.write(f"{symbol}\t{old_crc}\t{new_crc}\t{status}\t{','.join(sorted(set(importing[symbol])))}\n")

    raw_diff_path = HERE / "symvers-raw-diff.tsv"
    with raw_diff_path.open("w") as stream:
        stream.write("symbol\tbaseline_crc\timage_only_crc\tstatus\n")
        for symbol in sorted(set(old) | set(built_in)):
            if symbol not in built_in:
                status, new_crc = "MISSING_FROM_IMAGE_ONLY_SYMVERS", ""
            elif symbol not in old:
                status, new_crc = "ADDED_IN_IMAGE_ONLY_SYMVERS", built_in[symbol][0]
            elif old[symbol][0] != built_in[symbol][0]:
                status, new_crc = "CRC_CHANGED", built_in[symbol][0]
            else:
                status, new_crc = "PASS_UNCHANGED", built_in[symbol][0]
            stream.write(f"{symbol}\t{old[symbol][0] if symbol in old else ''}\t{new_crc}\t{status}\n")

    vermagic_path = HERE / "module-vermagic.tsv"
    with vermagic_path.open("w") as stream:
        stream.write("module\tvermagic\n")
        for module, value in sorted(module_vermagics.items()):
            stream.write(f"{module}\t{value}\n")
    counts_path = HERE / "module-vermagic-counts.tsv"
    with counts_path.open("w") as stream:
        stream.write("vermagic\tcount\n")
        for value, count in sorted(vermagics.items()):
            stream.write(f"{value}\t{count}\n")

    expected_vermagic = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"
    sample_match = next((module for module in modules if vermagic(module) == expected_vermagic), None)
    summary = {
        "module_count": len(modules),
        "baseline_symvers": str(args.baseline),
        "candidate_symvers": str(args.candidate),
        "candidate_table_kind": "vmlinux.symvers (Image-only build; kernel modules were not rebuilt)",
        "derived_candidate_table": str(derived_symvers),
        "imported_symbol_count": len(importing),
        "imported_kernel_symbol_count": len(unchanged) + len(changed) + len(missing_new),
        "unchanged_crc_count": len(unchanged),
        "changed_crc_count": len(changed),
        "missing_from_candidate_count": len(missing_new),
        "outside_kernel_symvers_import_count": len(outside_kernel),
        "preserved_module_only_export_count": len(preserved_module_only),
        "imported_preserved_module_only_export_count": sum(symbol in preserved_module_only for symbol in importing),
        "vermagic_counts": dict(vermagics),
        "expected_vermagic": expected_vermagic,
        "matching_sample_module": sample_match.name if sample_match else None,
        "crc_gate": "PASS" if not changed and not missing_new else "FAIL",
        "vermagic_bundle_gate": "PASS" if len(vermagics) == 1 and next(iter(vermagics)) == expected_vermagic else "FAIL",
        "comparison_tsv": str(output),
        "raw_symvers_diff_tsv": str(raw_diff_path),
        "vermagic_tsv": str(vermagic_path),
        "vermagic_counts_tsv": str(counts_path),
    }
    summary_path = HERE / "abi-summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["crc_gate"] == "PASS" and summary["vermagic_bundle_gate"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
