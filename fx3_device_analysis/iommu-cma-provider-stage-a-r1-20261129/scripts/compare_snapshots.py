#!/usr/bin/env python3
"""Compare two JSONL tree snapshots exactly by path record."""
import json
import sys
from pathlib import Path

def load(path):
    records = {}
    summary = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            if rec.get("type") == "snapshot-summary":
                summary = rec
            else:
                records[rec["path"]] = rec
    return records, summary

def main():
    if len(sys.argv) != 4:
        print(f"usage: {sys.argv[0]} BEFORE.jsonl AFTER.jsonl RESULT.json", file=sys.stderr)
        return 2
    before, bs = load(sys.argv[1])
    after, asum = load(sys.argv[2])
    bkeys = set(before)
    akeys = set(after)
    changed = []
    for p in sorted(bkeys & akeys):
        if before[p] != after[p]:
            diff = {"path": p, "before": before[p], "after": after[p]}
            changed.append(diff)
    result = {
        "identical": not changed and not (bkeys - akeys) and not (akeys - bkeys),
        "before_entries": len(before),
        "after_entries": len(after),
        "missing_after": sorted(bkeys - akeys),
        "added_after": sorted(akeys - bkeys),
        "changed_count": len(changed),
        "changed": changed,
        "before_summary": bs,
        "after_summary": asum,
    }
    out = Path(sys.argv[3])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("identical","before_entries","after_entries","changed_count")}, sort_keys=True))
    return 0 if result["identical"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
