#!/usr/bin/env python3
"""Content/metadata snapshot of a tree, without modifying the tree."""
import hashlib
import json
import os
import sys
from pathlib import Path


def record(path: Path, rel: str):
    st = os.lstat(path)
    rec = {
        "path": rel,
        "mode": oct(st.st_mode & 0o7777),
        "mtime_ns": st.st_mtime_ns,
        "size": st.st_size,
    }
    if os.path.isfile(path):
        rec["type"] = "file"
        h = hashlib.sha256()
        with open(path, "rb", buffering=1024 * 1024) as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        rec["sha256"] = h.hexdigest()
    elif os.path.isdir(path):
        rec["type"] = "dir"
    elif os.path.islink(path):
        rec["type"] = "symlink"
        rec["target"] = os.readlink(path)
    else:
        rec["type"] = "other"
    return rec


def scan_one(path: Path, rel: str, out, errors):
    try:
        rec = record(path, rel)
    except OSError as e:
        errors.append({"path": rel, "error": repr(e)})
        return 0
    out.write(json.dumps(rec, sort_keys=True, separators=(",", ":")) + "\n")
    count = 1
    if rec["type"] != "dir":
        return count
    try:
        children = sorted(os.scandir(path), key=lambda e: e.name)
    except OSError as e:
        errors.append({"path": rel, "error": repr(e)})
        return count
    for child in children:
        child_rel = child.name if rel == "." else rel + "/" + child.name
        count += scan_one(Path(child.path), child_rel, out, errors)
    return count


def main():
    if len(sys.argv) != 3:
        print(f"usage: {sys.argv[0]} ROOT OUTPUT.jsonl", file=sys.stderr)
        return 2
    root = Path(sys.argv[1]).resolve()
    output = Path(sys.argv[2])
    output.parent.mkdir(parents=True, exist_ok=True)
    errors = []
    with output.open("w", encoding="utf-8") as out:
        count = scan_one(root, ".", out, errors)
        out.write(json.dumps({"path": ".", "type": "snapshot-summary", "entries": count, "errors": errors}, sort_keys=True) + "\n")
    print(f"entries={count} errors={len(errors)} output={output}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
