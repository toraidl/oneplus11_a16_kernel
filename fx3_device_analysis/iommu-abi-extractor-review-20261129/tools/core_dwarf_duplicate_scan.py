#!/usr/bin/env python3
"""Optional one-pass common/vmlinux DWARF duplicate-layout scanner.

Not run by this review.  This exists only because the original abi-field-matrix.json
collapsed duplicate DWARF definitions, making post-hoc normalization impossible.
A single invocation is the minimal follow-up if exact-core DWARF duplicate rows must
be reconstructed; expect the same order of magnitude as the original one-pass scan
(64.5M readelf lines) because .debug_info cannot be randomly indexed by type name.
"""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_review_audit import parse_dwarf_targets, summarize_dwarf_results, sha256


def main() -> int:
    if len(sys.argv) != 3:
        print(f"usage: {Path(sys.argv[0]).name} /path/to/common/vmlinux /path/to/output.json", file=sys.stderr)
        return 2
    vmlinux = Path(sys.argv[1])
    output = Path(sys.argv[2])
    parse = parse_dwarf_targets(vmlinux, "common-vmlinux-duplicate-scan")
    summary = summarize_dwarf_results(parse)
    result = {
        "input": {"path": str(vmlinux), "sha256": sha256(vmlinux), "size": vmlinux.stat().st_size},
        "command": parse["command"],
        "lines_scanned": parse["lines_scanned"],
        "runtime_sec": parse["runtime_sec"],
        "normalization_rule": "layout-only duplicate comparison; ignores DIE offsets/depth/type references and retains size/member bit layout/enum values",
        "targets": {
            typ: {
                "root_count": rec["root_count"],
                "complete_definition_count": rec["complete_definition_count"],
                "layout_unique_count": rec["layout_unique_count"],
                "complete_die_offsets": rec["complete_die_offsets"],
                "incomplete_or_declaration_count": rec["incomplete_or_declaration_count"],
            }
            for typ, rec in sorted(summary.items())
            if rec["root_count"]
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"written": str(output), "lines_scanned": parse["lines_scanned"], "runtime_sec": parse["runtime_sec"]}, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
