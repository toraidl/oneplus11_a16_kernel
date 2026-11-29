#!/usr/bin/env python3
"""Read-only parser for the locally validated PEDM00 / OP4E5D reserve5 dumps."""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import re
import shlex
import sys
from pathlib import Path
from typing import Any


TOOL_VERSION = "1.0.0"
EXPECTED_SIZE = 64 * 1024 * 1024
LOG_AREA_START = 4 * 1024 * 1024 + 4096
SLOT_SIZE = 512 * 4096
SLOT_COUNT = 8
BLOCK_SIZE = 4096

KERNEL_RE = re.compile(rb"Linux version\s+([^\s]+)")
COUNT_RE = re.compile(
    rb"Now kernel boot count\s+(\d+).*?log number:\[(\d+)\s*/\s*(\d+)\]",
    re.DOTALL,
)
START_RE = re.compile(rb"Write back start offset\s+(\d+)")
FINISH_BLOCKS_RE = re.compile(rb"Finish![^\r\n]*?write_block_cnt:\s*(\d+)")
STOP_BLOCKS_RE = re.compile(rb"Stop record[^\r\n]*?write_block_cnt:\s*(\d+)")
STOP_MARKERS = (
    (b"system_server init ready, stop record", "normal_stop"),
    (b"FINDX3_INITPANIC_START", "panic_marker"),
    (b"Kernel panic - not syncing", "kernel_panic"),
    (b"Call trace:", "call_trace"),
    (b"Oops:", "oops"),
)
STALE_CANDIDATES = (
    (b"system_server init not ready before timeout", "system_server_timeout"),
    (b"FINDX3_INITPANIC_START", "panic_marker"),
    (b"Kernel panic - not syncing", "kernel_panic"),
    (b"Call trace:", "call_trace"),
    (b"Oops:", "oops"),
)


class AnalysisError(Exception):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _one_match(pattern: re.Pattern[bytes], data: bytes, label: str, slot: int) -> re.Match[bytes]:
    matches = list(pattern.finditer(data))
    if len(matches) != 1:
        raise AnalysisError(f"slot {slot}: expected exactly one {label} header, found {len(matches)}")
    return matches[0]


def _classify_kernel(release: str) -> str:
    if release == "4.19.325-perf+":
        return "target_stock_4.19"
    if release.startswith("5.15."):
        return "experimental_5.15_candidate"
    return "other_or_unknown_kernel"


def _read_extent_sidecar(path: Path | None, slot: int, bootcount: int, release: str,
                         slot_start: int) -> dict[str, Any] | None:
    if path is None:
        return None
    data = path.read_bytes()
    counts = list(COUNT_RE.finditer(data))
    if len(counts) != 1:
        raise AnalysisError(
            f"sidecar {path}: expected exactly one boot-count/log-number header to bind writer data; found {len(counts)}"
        )
    count, logged_slot, divisor = (int(v) for v in counts[0].groups())
    # A same-boot sidecar describes one ring record only; it is expected not to
    # match the other seven retained records in a full snapshot.
    if count != bootcount:
        return None
    if count != bootcount or logged_slot != slot or divisor != SLOT_COUNT:
        raise AnalysisError(
            f"sidecar {path}: identity mismatch for slot {slot}: got bootcount={count}, log_number={logged_slot}/{divisor}; "
            f"raw slot has bootcount={bootcount}"
        )
    kernels = [m.group(1).decode("ascii", "replace") for m in KERNEL_RE.finditer(data)]
    if len(kernels) != 1 or kernels[0] != release:
        raise AnalysisError(
            f"sidecar {path}: kernel identity mismatch/ambiguous: raw={release!r}, sidecar={kernels!r}"
        )
    starts = [int(m.group(1)) for m in START_RE.finditer(data)]
    if len(starts) != 1 or starts[0] != slot_start:
        raise AnalysisError(
            f"sidecar {path}: expected one writer start offset {slot_start} (0x{slot_start:x}), found {starts}"
        )
    finish = list(FINISH_BLOCKS_RE.finditer(data))
    stop = list(STOP_BLOCKS_RE.finditer(data))
    if len(finish) == 1:
        blocks = int(finish[0].group(1))
        evidence = "same-boot /proc/boot_dmesg Finish! write_block_cnt"
        completed = True
    elif len(finish) > 1:
        raise AnalysisError(f"sidecar {path}: multiple Finish! writer extents; refusing ambiguous extent")
    elif len(stop) == 1:
        blocks = int(stop[0].group(1))
        evidence = "same-boot /proc/boot_dmesg Stop record write_block_cnt (pre-finalization lower bound)"
        completed = False
    elif len(stop) > 1:
        raise AnalysisError(f"sidecar {path}: multiple Stop record extents; refusing ambiguous extent")
    else:
        return {
            "path": str(path.resolve()),
            "sha256": sha256_file(path),
            "binding": "bootcount/log_number/kernel/start offset all matched",
            "writer_extent": "unknown; no unique Finish!/Stop record block count",
        }
    if blocks <= 0 or blocks * BLOCK_SIZE > SLOT_SIZE:
        raise AnalysisError(f"sidecar {path}: implausible write_block_cnt={blocks} for {SLOT_SIZE}-byte slot")
    finished_extent = completed
    return {
        "path": str(path.resolve()),
        "sha256": sha256_file(path),
        "binding": "bootcount/log_number/kernel/start offset all matched",
        "writer_extent": {
            "basis": evidence,
            "completed": completed,
            "write_block_cnt": blocks,
            "block_size": BLOCK_SIZE,
            "start_absolute": slot_start,
            "completed_full_blocks_end": slot_start + blocks * BLOCK_SIZE,
            "end_exclusive_upper_bound": (slot_start + (blocks + 1) * BLOCK_SIZE) if finished_extent else slot_start + SLOT_SIZE,
            "upper_bound_is_final_writer_bound": finished_extent,
            "uncertainty": ("write_block_cnt advances on full blocks; a subsequent partial block may extend the active end up to this exclusive upper bound"
                            if finished_extent else "Stop record precedes the writer's finalization loop; it proves this completed-block lower bound only, so the upper bound remains the slot capacity"),
        },
    }


def _slot_candidates(slot_data: bytes, slot: int, absolute_base: int,
                     writer: dict[str, Any] | None) -> list[dict[str, Any]]:
    end = None
    authoritative_end = False
    if writer and isinstance(writer.get("writer_extent"), dict):
        end = writer["writer_extent"]["end_exclusive_upper_bound"]
        authoritative_end = writer["writer_extent"].get("upper_bound_is_final_writer_bound", False)
    candidates: list[dict[str, Any]] = []
    for marker, label in STALE_CANDIDATES:
        start = 0
        while True:
            pos = slot_data.find(marker, start)
            if pos < 0:
                break
            abs_pos = absolute_base + pos
            stale = authoritative_end and abs_pos >= end
            candidates.append({
                "kind": label,
                "absolute_offset": abs_pos,
                "relative_offset": pos,
                "boundary_relation": "beyond_same_boot_writer_upper_bound" if stale else (
                    "within_same_boot_writer_upper_bound" if authoritative_end else "unknown_without_final_writer_bound"
                ),
                "attribution": "stale-tail candidate; not attributed to this boot" if stale else (
                    "inside writer bound; message alone does not establish causal/terminal state" if authoritative_end else
                    ("same-boot writer count is only a lower bound; location relative to final end is unknown"
                     if writer and isinstance(writer.get("writer_extent"), dict) else
                     "unclassified: no same-boot writer extent")
                ),
            })
            start = pos + 1
    return candidates


def parse_image(path: Path, sidecar: Path | None) -> dict[str, Any]:
    if not path.is_file():
        raise AnalysisError(f"input does not exist or is not a file: {path}")
    size = path.stat().st_size
    if size != EXPECTED_SIZE:
        raise AnalysisError(
            f"{path}: geometry rejected: file size is {size} bytes; target evidence expects {EXPECTED_SIZE} bytes (64 MiB)"
        )
    data = path.read_bytes()
    slots: list[dict[str, Any]] = []
    errors: list[str] = []
    for slot in range(SLOT_COUNT):
        absolute_base = LOG_AREA_START + slot * SLOT_SIZE
        raw = data[absolute_base:absolute_base + SLOT_SIZE]
        if len(raw) != SLOT_SIZE:
            errors.append(f"slot {slot}: short read of candidate slot ({len(raw)} bytes)")
            continue
        try:
            kernel_match = _one_match(KERNEL_RE, raw, "Linux version", slot)
            count_match = _one_match(COUNT_RE, raw, "boot-count/log-number", slot)
            start_match = _one_match(START_RE, raw, "Write back start offset", slot)
            release = kernel_match.group(1).decode("ascii", "replace")
            bootcount, logged_slot, divisor = (int(v) for v in count_match.groups())
            writer_start = int(start_match.group(1))
            if divisor != SLOT_COUNT:
                raise AnalysisError(f"slot {slot}: header reports {divisor} slots; expected {SLOT_COUNT}")
            if logged_slot != slot:
                raise AnalysisError(f"slot {slot}: embedded log number is {logged_slot}, not physical slot {slot}")
            if bootcount % SLOT_COUNT != slot:
                raise AnalysisError(f"slot {slot}: bootcount {bootcount} % {SLOT_COUNT} = {bootcount % SLOT_COUNT}")
            if writer_start != absolute_base:
                raise AnalysisError(
                    f"slot {slot}: writer start {writer_start} (0x{writer_start:x}) != candidate slot base {absolute_base} (0x{absolute_base:x})"
                )
            sidecar_report = _read_extent_sidecar(sidecar, slot, bootcount, release, absolute_base) if sidecar else None
            stop_markers = []
            for marker, label in STOP_MARKERS:
                pos = raw.find(marker)
                if pos >= 0:
                    stop_markers.append({
                        "kind": label,
                        "absolute_offset": absolute_base + pos,
                        "relative_offset": pos,
                        "meaning": "message location only; not an end boundary by itself",
                    })
            if sidecar_report and isinstance(sidecar_report.get("writer_extent"), dict):
                extent = sidecar_report["writer_extent"]
                boundary = {
                    "status": ("bounded_by_same_boot_sidecar" if extent["upper_bound_is_final_writer_bound"] else "same_boot_lower_bound_only"),
                    "start_absolute": absolute_base,
                    "end_exclusive_lower_bound": extent["completed_full_blocks_end"],
                    "end_exclusive_upper_bound": extent["end_exclusive_upper_bound"],
                    "evidence": extent["basis"],
                    "upper_bound_is_final_writer_bound": extent["upper_bound_is_final_writer_bound"],
                    "caveat": extent["uncertainty"],
                }
            else:
                boundary = {
                    "status": "end_not_established",
                    "start_absolute": absolute_base,
                    "end_exclusive_lower_bound": None,
                    "end_exclusive_upper_bound": absolute_base + SLOT_SIZE,
                    "evidence": "slot header and writer start only; no uniquely bound block-count sidecar",
                    "caveat": "message markers and nonzero trailing bytes do not prove this boot's active end",
                }
            slots.append({
                "physical_slot": slot,
                "bootcount": bootcount,
                "kernel_release": release,
                "record_class": _classify_kernel(release),
                "log_number": logged_slot,
                "reported_slot_count": divisor,
                "bootcount_modulo_check": {"expression": f"{bootcount} % {SLOT_COUNT}", "result": bootcount % SLOT_COUNT, "matches": True},
                "slot_absolute_start": absolute_base,
                "slot_size": SLOT_SIZE,
                "header_offsets_relative": {
                    "linux_version": kernel_match.start(),
                    "boot_count_log_number": count_match.start(),
                    "writer_start": start_match.start(),
                },
                "writer_start_absolute": writer_start,
                "active_boundary": boundary,
                "stop_markers": stop_markers,
                "stale_tail_candidates": _slot_candidates(raw, slot, absolute_base, sidecar_report),
                "sidecar_writer_evidence": sidecar_report,
                "slot_sha256": hashlib.sha256(raw).hexdigest(),
            })
        except AnalysisError as exc:
            errors.append(str(exc))
    if errors:
        raise AnalysisError(
            f"{path}: target geometry/header validation failed; refusing to force slot layout:\n  - " + "\n  - ".join(errors)
        )
    if len(slots) != SLOT_COUNT:
        raise AnalysisError(f"{path}: expected {SLOT_COUNT} validated slot records, found {len(slots)}")
    if len({s["bootcount"] for s in slots}) != SLOT_COUNT:
        raise AnalysisError(f"{path}: duplicate bootcounts across physical slots; geometry/record identity is ambiguous")
    bound_slots = [s["physical_slot"] for s in slots if s["sidecar_writer_evidence"] is not None]
    if sidecar is not None and not bound_slots:
        raise AnalysisError(f"sidecar {sidecar}: bootcount does not match any validated slot in {path}; refusing unrelated sidecar")
    return {
        "path": str(path.resolve()),
        "size_bytes": size,
        "sha256": sha256_file(path),
        "geometry": {
            "status": "validated_from_size_and_all_slot_headers",
            "file_size_bytes": size,
            "log_area_start": LOG_AREA_START,
            "slot_count": SLOT_COUNT,
            "slot_size": SLOT_SIZE,
            "block_size": BLOCK_SIZE,
            "validation": "all 8 headers, log_number, reported /8, bootcount modulo, and writer start matched physical slot",
        },
        "sidecar": ({
            "path": str(sidecar.resolve()),
            "size_bytes": sidecar.stat().st_size,
            "sha256": sha256_file(sidecar),
            "bound_physical_slot": bound_slots[0],
        } if sidecar is not None else None),
        "slots": slots,
    }


def _load_identity(path: Path | None) -> dict[str, Any]:
    fields = ["serial", "model", "device", "soc", "build", "kernel", "capture_time", "source"]
    identity: dict[str, Any] = {field: "unknown" for field in fields}
    if path is None:
        return identity
    try:
        provided = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AnalysisError(f"identity JSON {path}: {exc}") from exc
    if not isinstance(provided, dict):
        raise AnalysisError(f"identity JSON {path}: expected an object")
    identity.update({key: provided.get(key, "unknown") for key in fields})
    identity["sidecar_path"] = str(path.resolve())
    identity["sidecar_sha256"] = sha256_file(path)
    return identity


def _compare(pre: dict[str, Any] | None, post: dict[str, Any] | None) -> dict[str, Any] | None:
    if pre is None or post is None:
        return None
    pslots = {s["physical_slot"]: s for s in pre["slots"]}
    qslots = {s["physical_slot"]: s for s in post["slots"]}
    per_slot = []
    with Path(pre["path"]).open("rb") as pre_stream, Path(post["path"]).open("rb") as post_stream:
        for i in range(SLOT_COUNT):
            a, b = pslots[i], qslots[i]
            absolute_base = LOG_AREA_START + i * SLOT_SIZE
            pre_stream.seek(absolute_base)
            post_stream.seek(absolute_base)
            pre_bytes = pre_stream.read(SLOT_SIZE)
            post_bytes = post_stream.read(SLOT_SIZE)
            if len(pre_bytes) != SLOT_SIZE or len(post_bytes) != SLOT_SIZE:
                raise AnalysisError(f"slot {i}: short read during byte-for-byte pre/post comparison")
            same_bytes = pre_bytes == post_bytes
            changed_count = None
            first_changed = None
            if not same_bytes:
                first_changed = next(j for j, (x, y) in enumerate(zip(pre_bytes, post_bytes)) if x != y)
                changed_count = sum(x != y for x, y in zip(pre_bytes, post_bytes))
            per_slot.append({
                "physical_slot": i,
                "pre_bootcount": a["bootcount"],
                "post_bootcount": b["bootcount"],
                "pre_kernel": a["kernel_release"],
                "post_kernel": b["kernel_release"],
                "same_slot_bytes": same_bytes,
                "changed_byte_count": changed_count,
                "first_changed_absolute_offset": (absolute_base + first_changed) if first_changed is not None else None,
                "classification": "unchanged_slot_bytes" if same_bytes else "slot_bytes_changed",
                "pre_sha256": a["slot_sha256"],
                "post_sha256": b["slot_sha256"],
            })
    return {
        "comparison": "same physical slot, exact byte-for-byte comparison over all 2 MiB; SHA-256 is also recorded",
        "changed_slots": [x["physical_slot"] for x in per_slot if not x["same_slot_bytes"]],
        "unchanged_slots": [x["physical_slot"] for x in per_slot if x["same_slot_bytes"]],
        "slots": per_slot,
    }


def _render_md(report: dict[str, Any]) -> str:
    lines = [
        "# reserve5 analysis report",
        "",
        f"Generated UTC: {report['generated_utc']}",
        f"Identity: serial={report['identity']['serial']}; model={report['identity']['model']}; device={report['identity']['device']}; SoC={report['identity']['soc']}; build={report['identity']['build']}",
        "",
        "## Inputs and geometry",
        "",
    ]
    for name in ("pre", "post", "single"):
        image = report["inputs"].get(name)
        if image:
            lines.append(f"- **{name}:** `{image['path']}` — {image['size_bytes']} bytes, SHA-256 `{image['sha256']}`; geometry `{image['geometry']['status']}`.")
    lines += ["", "## Slot chronology", "", "| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |", "|---:|---:|---|---|---:|---|---|---|"]
    # Use the post image if present; otherwise show the single/pre snapshot.
    chosen = report["inputs"].get("post") or report["inputs"].get("single") or report["inputs"].get("pre")
    for s in sorted(chosen["slots"], key=lambda x: x["bootcount"]):
        boundary = s["active_boundary"]
        active = (f"[{boundary['end_exclusive_lower_bound']:#x}, {boundary['end_exclusive_upper_bound']:#x})"
                  if boundary["end_exclusive_lower_bound"] is not None else f"unknown; <= {boundary['end_exclusive_upper_bound']:#x}")
        markers = ", ".join(f"{x['kind']}@{x['absolute_offset']:#x}" for x in s["stop_markers"]) or "none found"
        stale = ", ".join(f"{x['kind']}@{x['absolute_offset']:#x} ({x['boundary_relation']})" for x in s["stale_tail_candidates"]) or "none found"
        lines.append(f"| {s['physical_slot']} | {s['bootcount']} | `{s['kernel_release']}` | `{s['record_class']}` | {s['log_number']}/{s['reported_slot_count']} | `{active}`; {boundary['evidence']} | {markers} | {stale} |")
    lines += ["", "Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.", ""]
    if report["comparison"]:
        comp = report["comparison"]
        lines += ["## Pre/post comparison", "", f"Changed slots: {comp['changed_slots']}; byte-identical slots: {comp['unchanged_slots']}.", "", "| Slot | Pre count | Post count | 2 MiB byte delta |", "|---:|---:|---:|---|"]
        for slot in comp["slots"]:
            delta = "0" if slot["same_slot_bytes"] else f"{slot['changed_byte_count']} bytes, first at {slot['first_changed_absolute_offset']:#x}"
            lines.append(f"| {slot['physical_slot']} | {slot['pre_bootcount']} | {slot['post_bootcount']} | {delta} |")
        lines.append("")
    lines += ["## Interpretation limits", "", "- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.", "- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.", "- This tool reads input files only. It does not access a device or alter raw snapshots.", ""]
    return "\n".join(lines)


def analyze(args: argparse.Namespace) -> dict[str, Any]:
    pre_path = Path(args.pre).expanduser() if args.pre else None
    post_path = Path(args.post).expanduser() if args.post else None
    single_path = Path(args.raw).expanduser() if args.raw else None
    if bool(pre_path) != bool(post_path) and single_path:
        raise AnalysisError("use either --raw alone or the complete --pre/--post pair")
    if not single_path and not (pre_path and post_path):
        raise AnalysisError("provide --raw RAW or both --pre RAW --post RAW")
    if single_path and (args.pre_sidecar or args.post_sidecar):
        raise AnalysisError("with --raw, use --sidecar; --pre-sidecar/--post-sidecar require --pre/--post")
    if not args.out:
        raise AnalysisError("--out DIR is required")
    out = Path(args.out).expanduser().resolve()
    identity_path = Path(args.identity_json).expanduser() if args.identity_json else None
    identity = _load_identity(identity_path)
    inputs: dict[str, Any] = {"pre": None, "post": None, "single": None}
    if single_path:
        inputs["single"] = parse_image(single_path, Path(args.sidecar).expanduser() if args.sidecar else None)
    else:
        inputs["pre"] = parse_image(pre_path, Path(args.pre_sidecar).expanduser() if args.pre_sidecar else None)
        inputs["post"] = parse_image(post_path, Path(args.post_sidecar).expanduser() if args.post_sidecar else None)
    command = " ".join(shlex.quote(x) for x in sys.argv)
    report = {
        "schema_version": 1,
        "tool": {"name": "reserve5_analyze.py", "version": TOOL_VERSION},
        "generated_utc": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "read_only": True,
        "identity": identity,
        "geometry_policy": "hard reject unless 64 MiB size and all 8 physical-slot headers, log numbers, /8 counts, bootcount modulo values, and writer offsets agree",
        "inputs": inputs,
        "chronology": [
            {"input": label, "bootcount": slot["bootcount"], "physical_slot": slot["physical_slot"], "kernel_release": slot["kernel_release"], "record_class": slot["record_class"]}
            for label, image in inputs.items() if image for slot in sorted(image["slots"], key=lambda x: x["bootcount"])
        ],
        "comparison": _compare(inputs["pre"], inputs["post"]) if inputs["pre"] and inputs["post"] else None,
        "limitations": [
            "A raw marker outside a same-boot active writer bound is stale-tail evidence, not evidence about the current boot.",
            "No 5.15 writeback is inferred from source presence or unrelated text; only a parsed slot release is classified.",
        ],
    }
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "report.json"
    md_path = out / "report.md"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(_render_md(report), encoding="utf-8")
    this_script = Path(__file__).resolve()
    manifest = {
        "command": command,
        "tool_path": str(this_script),
        "tool_sha256": sha256_file(this_script),
        "tool_version": TOOL_VERSION,
        "identity_sidecar": ({"path": str(identity_path.resolve()), "sha256": sha256_file(identity_path)} if identity_path else None),
        "inputs": {
            name: {"path": image["path"], "size_bytes": image["size_bytes"], "sha256": image["sha256"],
            "sidecar": image["sidecar"]}
            for name, image in inputs.items() if image
        },
        "outputs": {"report.json": sha256_file(json_path), "report.md": sha256_file(md_path)},
    }
    manifest_path = out / "run-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    sums_path = out / "SHA256SUMS.txt"
    sums_path.write_text("".join(f"{sha256_file(p)}  {p.name}\n" for p in (json_path, md_path, manifest_path)), encoding="ascii")
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate and compare raw Oplus reserve5 snapshots (read-only).")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--raw", help="analyze one raw 64 MiB snapshot")
    group.add_argument("--pre", help="pre-test raw snapshot; pair with --post")
    parser.add_argument("--post", help="post-test raw snapshot (required with --pre)")
    parser.add_argument("--sidecar", help="same-boot /proc/boot_dmesg for --raw")
    parser.add_argument("--pre-sidecar", help="same-boot /proc/boot_dmesg corresponding to --pre")
    parser.add_argument("--post-sidecar", help="same-boot /proc/boot_dmesg corresponding to --post")
    parser.add_argument("--identity-json", help="optional JSON identity sidecar; omitted fields are reported as unknown")
    parser.add_argument("--out", required=True, help="directory for report.json, report.md, and hash manifest")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        report = analyze(args)
    except (AnalysisError, OSError) as exc:
        print(f"reserve5_analyze: error: {exc}", file=sys.stderr)
        return 2
    print(f"Wrote {Path(args.out).expanduser().resolve() / 'report.md'}")
    print(f"Inputs: {', '.join(name for name, value in report['inputs'].items() if value)}")
    if report["comparison"]:
        print(f"Changed slots: {report['comparison']['changed_slots']}; unchanged slots: {report['comparison']['unchanged_slots']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
