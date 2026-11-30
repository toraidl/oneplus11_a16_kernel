#!/usr/bin/env python3
"""Offline reproducibility check for M5: run build_m5_acm.py twice and
compare every deterministic artifact hash.

Writes evidence/repro-build.json.  No device operation.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
OUT = TASK / "m5_acm"
LOG = OUT / "logs"
EV = OUT / "evidence"
BUILD = TASK / "builder/build_m5_acm.py"

ARTIFACTS = [
    "m5-acm.img",
    "init_kexecfull",
    "init_kexecfull.c",
    "initramfs-kcap.cpio",
    "initramfs-kcap.cpio.gz",
    "dtb-v3e.dtb",
    "kernel.Image",
    "cmdline.txt",
    "m5_gadget_helpers.c",
    "build-provenance.json",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_once(tag: str) -> dict[str, str]:
    proc = subprocess.run(
        [sys.executable, str(BUILD)],
        capture_output=True, text=True,
    )
    (LOG / f"build-run-{tag}.log").write_text(proc.stdout + proc.stderr)
    if proc.returncode != 0:
        raise SystemExit(f"build run {tag} failed; see logs/build-run-{tag}.log")
    return {name: sha(OUT / name) for name in ARTIFACTS}


def main() -> int:
    OUT.mkdir(exist_ok=True)
    LOG.mkdir(exist_ok=True)
    EV.mkdir(exist_ok=True)
    first = run_once("1")
    second = run_once("2")
    diffs = {name: [first[name], second[name]]
             for name in ARTIFACTS if first[name] != second[name]}
    report = {
        "package": "msm-dwc3-m5-acm",
        "runs": 2,
        "artifacts": ARTIFACTS,
        "run1": first,
        "run2": second,
        "different": diffs,
        "deterministic": not diffs,
        "device_operations_performed": False,
    }
    (EV / "repro-build.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({
        "deterministic": report["deterministic"],
        "different": diffs,
        "m5_acm_img": first["m5-acm.img"],
        "init_binary": first["init_kexecfull"],
        "cpio_gz": first["initramfs-kcap.cpio.gz"],
    }, indent=2, sort_keys=True))
    return 0 if not diffs else 1


if __name__ == "__main__":
    raise SystemExit(main())
