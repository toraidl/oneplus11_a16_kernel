#!/usr/bin/env python3
"""Extract the TLMM direction-scan records from a raw DBGC capture."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path


AFTER_RE = re.compile(
    r"stage=get_direction_after gpio=(\d+).*?ctl_value=(0x[0-9a-fA-F]+).*?"
    r"(?:actual=(in|out)|direction=(in|out))"
    r"(?:.*?returned=(in|out))?(?:.*?force_input=(\d+))?"
)
BEFORE_RE = re.compile(r"stage=get_direction_before gpio=(\d+)")
SKIP_RE = re.compile(r"stage=get_direction_skipped gpio=(\d+)")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("image", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    strings = subprocess.run(
        ["strings", "-a", str(args.capture)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    tlmm = [line for line in strings if "FX3TLMM:" in line]

    before: list[int] = []
    skipped: list[int] = []
    reads: list[dict[str, object]] = []
    for line in tlmm:
        if match := BEFORE_RE.search(line):
            before.append(int(match.group(1)))
        if match := SKIP_RE.search(line):
            skipped.append(int(match.group(1)))
        if match := AFTER_RE.search(line):
            actual = match.group(3) or match.group(4)
            reads.append(
                {
                    "gpio": int(match.group(1)),
                    "ctl_value": match.group(2),
                    "actual_direction": actual,
                    "returned_direction": match.group(5) or actual,
                    "force_input": None if match.group(6) is None else bool(int(match.group(6))),
                }
            )

    summary = {
        "capture": str(args.capture.resolve()),
        "capture_sha256": digest(args.capture),
        "image": str(args.image.resolve()),
        "image_sha256": digest(args.image),
        "tlmm_line_count": len(tlmm),
        "get_direction_before_count": len(before),
        "get_direction_after_count": len(reads),
        "get_direction_skipped_count": len(skipped),
        "get_direction_before_offsets": before,
        "real_read_offsets": [row["gpio"] for row in reads],
        "skipped_offsets": skipped,
        "actual_output_offsets": [row["gpio"] for row in reads if row["actual_direction"] == "out"],
        "returned_output_offsets": [row["gpio"] for row in reads if row["returned_direction"] == "out"],
        "forced_input_offsets": [row["gpio"] for row in reads if row["force_input"] is True],
        "readbacks": reads,
        "stage_results": [
            line for line in tlmm
            if re.search(r"stage=[a-z0-9_]+_return", line)
        ],
    }
    (args.output_dir / "tlmm-direction-readbacks.txt").write_text("\n".join(tlmm) + "\n")
    (args.output_dir / "tlmm-window-summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps({k: v for k, v in summary.items() if k not in ("readbacks", "get_direction_before_offsets", "skipped_offsets")}, indent=2))


if __name__ == "__main__":
    main()
