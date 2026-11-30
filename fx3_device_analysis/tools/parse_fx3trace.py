#!/usr/bin/env python3
"""Parse FX3TRACE lines from a ramoops/FFS capture.

Reads a binary or text capture, extracts lines prefixed with FX3TRACE and
summarizes icc_set_bw, bcm_voter_commit, rpmh_send_msg and rpmh_tx_done
events.  Read-only; no device access.

Usage:
  parse_fx3trace.py CAPTURE [--json OUT]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PREFIX = "FX3TRACE: "
EVENT_RE = re.compile(
    r"(?P<event>icc_set_bw|icc_set_bw_end|bcm_voter_commit|rpmh_send_msg|rpmh_tx_done):\s*(?P<body>.*)$"
)
KV_RE = re.compile(r"(\w+)=([^\s]+)")


def load_text(path: Path) -> str:
    data = path.read_bytes()
    return data.decode("ascii", errors="replace")


def parse_capture(path: Path) -> dict:
    text = load_text(path)
    events = []
    meta = {"start": [], "summary": [], "unavailable": []}
    for raw in text.splitlines():
        pos = raw.find(PREFIX)
        if pos < 0:
            continue
        line = raw[pos + len(PREFIX):].strip()
        if line.startswith("start "):
            meta["start"].append(line)
            continue
        if line.startswith(("lines=", "truncated", "unavailable", "dump rc=")):
            meta["summary"].append(line)
            continue
        m = EVENT_RE.search(line)
        if not m:
            continue
        body = m.group("body")
        kv = dict(KV_RE.findall(body))
        events.append({"event": m.group("event"), "fields": kv, "line": line})

    counts: dict[str, int] = {}
    for ev in events:
        counts[ev["event"]] = counts.get(ev["event"], 0) + 1

    icc_rows = []
    for ev in events:
        if ev["event"] == "icc_set_bw":
            f = ev["fields"]
            icc_rows.append({
                "dev": f.get("dev"),
                "path": f.get("path"),
                "node": f.get("node"),
                "avg_bw": f.get("avg_bw"),
                "peak_bw": f.get("peak_bw"),
                "agg_avg": f.get("agg_avg"),
                "agg_peak": f.get("agg_peak"),
            })

    bcm_rows = []
    for ev in events:
        if ev["event"] == "bcm_voter_commit":
            f = ev["fields"]
            bcm_rows.append({
                "state": f.get("state_name"),
                "addr": f.get("cmd_addr"),
                "data": f.get("cmd_data"),
                "wait": f.get("cmd_wait"),
            })

    rpmh_rows = []
    for ev in events:
        if ev["event"] == "rpmh_send_msg":
            f = ev["fields"]
            # Trace printk uses "addr: 0x... data: 0x..."; KV_RE catches
            # addr/data without '=' poorly, so keep the raw line as fallback.
            rpmh_rows.append({"raw": ev["line"]})

    return {
        "capture": str(path),
        "bytes": path.stat().st_size,
        "counts": counts,
        "meta": meta,
        "icc_set_bw": icc_rows,
        "bcm_voter_commit": bcm_rows,
        "rpmh_send_msg_raw": rpmh_rows,
        "expected_keepalive": {
            "amc_no_commit": "0x2FA03E80",
            "amc_commit": "0x6FA03E80",
        },
        "has_keepalive_amc": any(
            (r["data"] or "").lower() in ("0x2fa03e80", "0x6fa03e80")
            for r in bcm_rows
        ),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("capture", type=Path)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args()
    if not args.capture.is_file():
        print(f"missing capture: {args.capture}", file=sys.stderr)
        return 2
    result = parse_capture(args.capture)
    if args.json:
        args.json.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ("capture", "counts", "meta", "has_keepalive_amc")}, indent=2))
    for row in result["icc_set_bw"][:40]:
        print("icc", row)
    for row in result["bcm_voter_commit"][:20]:
        print("bcm", row)
    return 0 if result["counts"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
