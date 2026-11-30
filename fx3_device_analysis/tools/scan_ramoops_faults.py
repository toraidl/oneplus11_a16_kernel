#!/usr/bin/env python3
"""Full-input ramoops/ffs-capture fault scanner.

The scanner accepts either a binary ramoops capture (for example the 4 MiB
ffs-capture.bin files produced by the FX3 runner) or a plain text log/stream.
It scans the complete input, extracts log-like printable lines, classifies
fatal SMMU/RPMh/kernel faults, and keeps the known display-RSC -22 probe
failure explicitly separate from real RPMh faults.

No device interaction and no writes to the input file are performed.
"""
from __future__ import annotations

import argparse
import datetime as _datetime
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

PRINTABLE_RUN_RE = re.compile(rb"[\x09\x20-\x7e]{4,}")
LOG_PREFIX_RE = re.compile(r"^\s*\[\s*\d+\.\d+\]")
RPMH_PROBE_RE = re.compile(
    r"\brpmh:\s+probe of\s+(?P<node>\S+)\s+failed with error\s+(?P<err>-?\d+)",
    re.IGNORECASE,
)
RPMH_PROBE_GENERIC_RE = re.compile(
    r"\brpmh\b.*\bprobe of\b.*\bfailed with error\b", re.IGNORECASE)
RPMH_SEND_RE = re.compile(
    r"Error sending\s+(?:AMC|WAKE|SLEEP)\s+RPMH requests", re.IGNORECASE)
RPMH_TRANSPORT_RE = re.compile(
    r"Error\(-?\d+\) sending RPMH message|RPMH TX fail", re.IGNORECASE)
RPMH_INCOMPLETE_RE = re.compile(r"Incomplete request:.*\baddr=", re.IGNORECASE)
SMMU_CONTEXT_RE = re.compile(
    r"Unhandled arm-smmu context fault|arm-smmu.*context fault|context fault.*arm-smmu",
    re.IGNORECASE,
)
SMMU_GLOBAL_RE = re.compile(
    r"Unexpected global fault|Blocked unknown Stream ID", re.IGNORECASE)
SMMU_REGISTER_RE = re.compile(
    r"arm-smmu.*\b(?:GFSR|GFSYNR\d|FSYNR0|FSYNR1|FAR|FSR)\b|\bGFSR\b.*\bGFSYNR",
    re.IGNORECASE,
)
SMCF_RE = re.compile(r"\bSMCF\b")
USF_RE = re.compile(r"\bUSF\b")
UNABLE_RE = re.compile(r"Unable to handle", re.IGNORECASE)
OOPS_RE = re.compile(r"\bOops\b")
EXPLICIT_PANIC_RE = re.compile(
    r"Kernel panic|end Kernel panic|panic - not syncing", re.IGNORECASE)
PANIC_TOKEN_RE = re.compile(r"\bpanic\b", re.IGNORECASE)
UNHANDLED_RE = re.compile(r"\bUnhandled\b")

# af20000.rsc is the display RSC.  In the reviewed FX3 captures it lacks
# qcom,drv-count and therefore probe fails with -EINVAL/-22 even on good boots.
# This is not the apps RSC at 18200000.rsc used by the USB/ICC path.
KNOWN_DISPLAY_RSC_NODE = "af20000.rsc"
KNOWN_DISPLAY_RSC_ERROR = "-22"


@dataclass
class ExtractedLine:
    line_number: int
    byte_offset: int | None
    text: str
    log_like: bool


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def printable_ratio(data: bytes) -> float:
    if not data:
        return 1.0
    good = 0
    for b in data:
        if b in (9, 10, 13) or 32 <= b <= 126:
            good += 1
    return good / len(data)


def extract_lines(data: bytes) -> tuple[list[ExtractedLine], dict[str, Any]]:
    """Extract scan lines.

    Plain text is split by lines.  Binary captures are scanned as printable ASCII
    runs; this avoids the DBGC/ramoops binary headers while retaining complete
    kernel log lines and their byte offsets.
    """
    sample = data[:65536]
    text_ratio = printable_ratio(sample)
    lines: list[ExtractedLine] = []
    if text_ratio >= 0.95:
        decoded = data.decode("utf-8", "replace")
        offset = 0
        for number, raw in enumerate(decoded.splitlines(keepends=True), 1):
            text = raw.rstrip("\r\n")
            if text.strip():
                lines.append(ExtractedLine(
                    line_number=number,
                    byte_offset=offset,
                    text=text,
                    log_like=bool(LOG_PREFIX_RE.search(text)),
                ))
            offset += len(raw.encode("utf-8", "replace"))
        mode = "plain-text-lines"
    else:
        for number, match in enumerate(PRINTABLE_RUN_RE.finditer(data), 1):
            text = match.group(0).decode("ascii", "replace").strip("\r")
            if not text.strip():
                continue
            lines.append(ExtractedLine(
                line_number=number,
                byte_offset=match.start(),
                text=text,
                log_like=bool(LOG_PREFIX_RE.search(text)),
            ))
        mode = "printable-ascii-runs-from-binary"
    meta = {
        "mode": mode,
        "line_count": len(lines),
        "log_like_line_count": sum(1 for x in lines if x.log_like),
        "plain_printable_ratio_sample": round(text_ratio, 6),
        "scan_covers_full_input": True,
    }
    return lines, meta


def smmu_context_words(line: str) -> bool:
    lower = line.lower()
    return any(token in lower for token in (
        "smmu", "gfsr", "gfsynr", "stream id", "context fault", "global fault"))


def benign_panic_context(line: str) -> bool:
    """True for configuration/token mentions rather than an actual panic."""
    lower = line.lower()
    benign_tokens = (
        "kernel command line:",
        "reboot=panic",
        "panic_on_",
        "panic_onwarn",
        "panic=",
        "hung_task_panic",
        "softlockup_panic",
        "hardlockup_panic",
    )
    return any(token in lower for token in benign_tokens) and not EXPLICIT_PANIC_RE.search(line)


def classify_line(line: str) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []

    def add(category: str, severity: str, pattern: str, rationale: str,
            event: bool = True) -> None:
        hits.append({
            "category": category,
            "severity": severity,
            "pattern": pattern,
            "event": event,
            "rationale": rationale,
        })

    # First classify the conditional RPMh probe failure: the display RSC -22 is
    # known noise in this project; every other rpmh probe failure is fatal.
    probe = RPMH_PROBE_RE.search(line)
    if probe:
        node = probe.group("node").rstrip(",;")
        err = probe.group("err")
        if node.lower() == KNOWN_DISPLAY_RSC_NODE and err == KNOWN_DISPLAY_RSC_ERROR:
            add(
                "known_display_rsc_probe_minus22",
                "known",
                "rpmh_probe_failed_conditional",
                "display RSC af20000.rsc 缺 qcom,drv-count 的已知 -22；与 USB/apps RSC 18200000.rsc 无关",
                event=False,
            )
        else:
            add(
                "rpmh_probe_failed",
                "fatal",
                "rpmh_probe_failed_conditional",
                f"RPMh probe failure node={node} error={err}; not the known display-RSC -22 case",
            )
    elif RPMH_PROBE_GENERIC_RE.search(line):
        add(
            "rpmh_probe_failed",
            "fatal",
            "rpmh_probe_failed_generic",
            "RPMh probe failure outside the known display-RSC -22 form",
        )

    if RPMH_SEND_RE.search(line):
        add(
            "rpmh_bcm_send_error",
            "fatal",
            "Error sending AMC/WAKE/SLEEP RPMH requests",
            "BCM voter RPMh submit failed",
        )
    if RPMH_TRANSPORT_RE.search(line):
        add(
            "rpmh_transport_error",
            "fatal",
            "Error(<ret>) sending RPMH message / RPMH TX fail",
            "low-level RPMh message transport failed",
        )
    if RPMH_INCOMPLETE_RE.search(line):
        add(
            "rpmh_incomplete_request",
            "fatal",
            "Incomplete request: ... addr=",
            "RPMh TCS request was issued without completion",
        )

    if SMMU_CONTEXT_RE.search(line):
        add(
            "smmu_context_fault",
            "fatal",
            "Unhandled/context fault in arm-smmu",
            "SMMU context fault",
        )
    if SMMU_GLOBAL_RE.search(line):
        add(
            "smmu_global_fault",
            "fatal",
            "Unexpected global fault / Blocked unknown Stream ID",
            "SMMU global fault or blocked stream",
        )
    if SMCF_RE.search(line):
        if smmu_context_words(line):
            add(
                "smmu_global_smcf",
                "fatal",
                "SMCF token",
                "SMMU global SMCF fault token",
            )
        else:
            add(
                "smcf_token_context_review",
                "review",
                "SMCF token without SMMU context",
                "SMCF token seen outside an obvious SMMU/fault context; manual review required",
                event=False,
            )
    if USF_RE.search(line):
        if smmu_context_words(line):
            add(
                "smmu_global_usf",
                "fatal",
                "USF token in SMMU/fault context",
                "SMMU global USF fault token",
            )
        else:
            add(
                "usf_token_context_review",
                "review",
                "USF token without SMMU context",
                "USF can also appear in non-SMMU clock names; no fault context was present",
                event=False,
            )
    if SMMU_REGISTER_RE.search(line):
        add(
            "smmu_fault_register_dump",
            "fatal",
            "arm-smmu GFSR/FSR/FAR/FSYNR register line",
            "SMMU fault register dump line; direct evidence of a fault even if the header line was lost",
            event=False,
        )

    if UNABLE_RE.search(line):
        add(
            "unable_to_handle_kernel_fault",
            "fatal",
            "Unable to handle",
            "kernel memory/paging fault",
        )
    if OOPS_RE.search(line):
        add(
            "kernel_oops",
            "fatal",
            "Oops token",
            "kernel Oops",
        )
    if EXPLICIT_PANIC_RE.search(line):
        add(
            "kernel_panic",
            "fatal",
            "Kernel panic / panic - not syncing",
            "kernel panic",
        )
    elif PANIC_TOKEN_RE.search(line):
        if benign_panic_context(line):
            add(
                "panic_token_in_boot_config",
                "info",
                "panic token in boot/config text",
                "panic appears as a command-line or configuration token, not as a panic event",
                event=False,
            )
        else:
            add(
                "panic_token",
                "fatal",
                "panic token outside boot config",
                "panic token outside a known configuration context",
            )

    if UNHANDLED_RE.search(line) and not any(x["category"] == "smmu_context_fault" for x in hits):
        add(
            "unhandled_fault_or_exception",
            "fatal",
            "Unhandled token",
            "unhandled fault/exception outside the more specific SMMU form",
        )
    return hits


def scan_data(data: bytes, input_name: str, max_hits: int = 1000) -> dict[str, Any]:
    lines, extraction = extract_lines(data)
    all_hits: list[dict[str, Any]] = []
    category_counts: dict[str, int] = {}
    severity_counts = {"fatal": 0, "known": 0, "review": 0, "info": 0}
    fatal_event_counts: dict[str, int] = {}
    affected_fatal_lines: set[int] = set()
    smmu_fatal_line_ids: set[int] = set()
    rpmh_fatal_line_ids: set[int] = set()
    truncated = False

    smmu_fault_categories = (
        "smmu_context_fault",
        "smmu_global_fault",
        "smmu_global_smcf",
        "smmu_global_usf",
        "smmu_fault_register_dump",
    )
    rpmh_fault_categories = (
        "rpmh_probe_failed",
        "rpmh_bcm_send_error",
        "rpmh_transport_error",
        "rpmh_incomplete_request",
    )

    for extracted in lines:
        classified = classify_line(extracted.text)
        for item in classified:
            category = item["category"]
            severity = item["severity"]
            category_counts[category] = category_counts.get(category, 0) + 1
            severity_counts[severity] = severity_counts.get(severity, 0) + 1
            if severity == "fatal":
                affected_fatal_lines.add(extracted.line_number)
                if category in smmu_fault_categories:
                    smmu_fatal_line_ids.add(extracted.line_number)
                if category in rpmh_fault_categories:
                    rpmh_fatal_line_ids.add(extracted.line_number)
                if item.get("event"):
                    fatal_event_counts[category] = fatal_event_counts.get(category, 0) + 1
            if max_hits and len(all_hits) >= max_hits:
                truncated = True
                continue
            all_hits.append({
                "line_number": extracted.line_number,
                "byte_offset": extracted.byte_offset,
                "log_like": extracted.log_like,
                **item,
                "line": extracted.text,
            })

    fatal_count = severity_counts.get("fatal", 0)
    known_count = severity_counts.get("known", 0)
    review_count = severity_counts.get("review", 0)
    if fatal_count:
        verdict = "FAULTS"
    elif known_count or review_count:
        verdict = "KNOWN_OR_REVIEW_ONLY"
    else:
        verdict = "CLEAN"

    smmu_fatal_lines = len(smmu_fatal_line_ids)
    rpmh_fatal_lines = len(rpmh_fatal_line_ids)

    return {
        "tool": "scan_ramoops_faults.py",
        "schema_version": 1,
        "generated_at": _datetime.datetime.now(_datetime.timezone.utc).isoformat(),
        "input": input_name,
        "input_size": len(data),
        "input_sha256": sha256_bytes(data),
        "extraction": extraction,
        "verdict": verdict,
        "ok": fatal_count == 0,
        "counts": {
            "hits_total": sum(category_counts.values()),
            "hits_emitted": len(all_hits),
            "hits_truncated": truncated,
            "fatal": fatal_count,
            "known": known_count,
            "review": review_count,
            "info": severity_counts.get("info", 0),
            "fatal_lines_unique": len(affected_fatal_lines),
            "fatal_events_total": sum(fatal_event_counts.values()),
            "smmu_fault_lines": smmu_fatal_lines,
            "smmu_fault_events": sum(fatal_event_counts.get(cat, 0) for cat in smmu_fault_categories),
            "rpmh_fault_lines": rpmh_fatal_lines,
            "rpmh_fault_events": sum(fatal_event_counts.get(cat, 0) for cat in rpmh_fault_categories),
        },
        "category_counts": dict(sorted(category_counts.items())),
        "fatal_event_counts": dict(sorted(fatal_event_counts.items())),
        "known_noise_policy": {
            "known_display_rsc_probe_minus22": (
                f"rpmh: probe of {KNOWN_DISPLAY_RSC_NODE} failed with error {KNOWN_DISPLAY_RSC_ERROR} "
                "is the known display-RSC qcom,drv-count absence; it is counted as known noise, "
                "not as an apps-RSC/USB RPMh fault"
            ),
            "true_rpmh_fault_examples": [
                "rpmh probe failure on 18200000.rsc or any error other than af20000.rsc/-22",
                "Error sending AMC/WAKE/SLEEP RPMH requests",
                "Error(<ret>) sending RPMH message / RPMH TX fail",
                "Incomplete request ... addr=",
            ],
        },
        "hits": all_hits,
    }


def format_human(result: dict[str, Any]) -> str:
    counts = result["counts"]
    lines = [
        f"ramoops fault 扫描 {result['verdict']}: fatal={counts['fatal']} known={counts['known']} review={counts['review']}",
        f"input: {result['input']} size={result['input_size']} sha256={result['input_sha256']}",
        f"extract: {result['extraction']['mode']} lines={result['extraction']['line_count']} log_like={result['extraction']['log_like_line_count']} full_input={result['extraction']['scan_covers_full_input']}",
        f"SMMU fault lines/events: {counts['smmu_fault_lines']}/{counts['smmu_fault_events']}; RPMh fault lines/events: {counts['rpmh_fault_lines']}/{counts['rpmh_fault_events']}",
    ]
    if result["category_counts"]:
        lines.append("分类计数:")
        for category, count in result["category_counts"].items():
            lines.append(f"  - {category}: {count}")
    fatal_hits = [x for x in result["hits"] if x["severity"] == "fatal"]
    known_hits = [x for x in result["hits"] if x["severity"] == "known"]
    review_hits = [x for x in result["hits"] if x["severity"] == "review"]
    if fatal_hits:
        lines.append("fatal 命中（前 10 条）:")
        for hit in fatal_hits[:10]:
            lines.append(f"  - line {hit['line_number']} {hit['category']}: {hit['line'][:220]}")
    if known_hits:
        lines.append("已知非 fatal 命中:")
        for hit in known_hits[:5]:
            lines.append(f"  - line {hit['line_number']} {hit['category']}: {hit['line'][:220]}")
    if review_hits:
        lines.append("需人工 review 的 token（默认不算 fatal）:")
        for hit in review_hits[:5]:
            lines.append(f"  - line {hit['line_number']} {hit['category']}: {hit['line'][:220]}")
    if counts["hits_truncated"]:
        lines.append("注意：hits 输出被 --max-hits 截断；计数仍覆盖完整输入")
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="完整扫描 ffs-capture.bin/ramoops/文本流中的 SMMU、RPMh、Oops、panic 等 fault")
    parser.add_argument("input", help="输入文件；'-' 表示 stdin")
    parser.add_argument("--json-output", help="把机器可读 JSON 额外写入该文件")
    parser.add_argument("--format", choices=("both", "human", "json"), default="both",
                        help="both: JSON 到 stdout、人类可读摘要到 stderr（默认）")
    parser.add_argument("--max-hits", type=int, default=1000,
                        help="JSON 中最多保留多少条命中明细；0 表示不截断（默认 1000）")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    try:
        if args.input == "-":
            data = sys.stdin.buffer.read()
            input_name = "<stdin>"
        else:
            path = Path(args.input).expanduser().resolve()
            data = path.read_bytes()
            input_name = str(path)
    except Exception as exc:
        print(f"ramoops fault 扫描 ERROR: 无法读取输入: {exc}", file=sys.stderr)
        return 2

    result = scan_data(data, input_name, max_hits=args.max_hits)
    json_text = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.json_output:
        Path(args.json_output).write_text(json_text, encoding="utf-8")
    human = format_human(result)
    if args.format == "json":
        sys.stdout.write(json_text)
    elif args.format == "human":
        sys.stdout.write(human)
    else:
        sys.stderr.write(human)
        sys.stdout.write(json_text)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
