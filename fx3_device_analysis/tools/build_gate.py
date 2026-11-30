#!/usr/bin/env python3
"""Reusable single-variable build hard gate for the FX3 5.15 images.

The gate compares a candidate package with a baseline package and proves that
only the initramfs /init payload changed.  It deliberately uses direct artifact
bytes whenever they are available; evidence.json/build-provenance.json are used
as consistency evidence and as a compatibility fallback for older packages.

No device interaction and no writes to the inspected packages are performed.
"""
from __future__ import annotations

import argparse
import datetime as _datetime
import gzip
import hashlib
import json
import os
import re
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 5


class GateInputError(Exception):
    pass


def sha256_bytes(data: bytes | memoryview) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json_file(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        obj = json.load(f)
    if not isinstance(obj, dict):
        raise ValueError(f"{path}: top-level JSON object expected")
    return obj


def align4(value: int) -> int:
    return (value + 3) & ~3


def normalize_cpio_name(name: str) -> str:
    while name.startswith("./"):
        name = name[2:]
    return name.lstrip("/")


def parse_int_auto(text: str) -> int:
    return int(text, 0)


@dataclass
class CpioEntry:
    name: str
    normalized_name: str
    fields: tuple[int, ...]
    data: memoryview
    offset: int
    data_offset: int

    @property
    def filesize(self) -> int:
        return self.fields[6]

    def metadata_except_filesize(self) -> tuple[int, ...]:
        fields = list(self.fields)
        fields[6] = 0
        return tuple(fields)


def parse_newc_cpio(data: bytes, source: str) -> list[CpioEntry]:
    """Parse a newc/crc ASCII cpio archive without extracting it."""
    entries: list[CpioEntry] = []
    view = memoryview(data)
    off = 0
    saw_trailer = False
    while off + 110 <= len(data):
        magic = data[off:off + 6]
        if magic not in (b"070701", b"070702"):
            raise ValueError(
                f"{source}: bad newc magic {magic!r} at offset {off}")
        try:
            fields = tuple(
                int(data[off + 6 + i * 8:off + 14 + i * 8], 16)
                for i in range(13)
            )
        except ValueError as exc:
            raise ValueError(f"{source}: non-hex newc header at offset {off}") from exc
        namesize = fields[11]
        filesize = fields[6]
        if namesize < 1:
            raise ValueError(f"{source}: invalid namesize {namesize} at offset {off}")
        name_off = off + 110
        name_end = name_off + namesize
        if name_end > len(data):
            raise ValueError(f"{source}: truncated name at offset {off}")
        if data[name_end - 1] != 0:
            raise ValueError(f"{source}: unterminated cpio name at offset {off}")
        name = data[name_off:name_end - 1].decode("utf-8", "replace")
        data_off = align4(name_end)
        data_end = data_off + filesize
        if data_end > len(data):
            raise ValueError(f"{source}: truncated payload for {name!r}")
        entries.append(CpioEntry(
            name=name,
            normalized_name=normalize_cpio_name(name),
            fields=fields,
            data=view[data_off:data_end],
            offset=off,
            data_offset=data_off,
        ))
        if name == "TRAILER!!!":
            saw_trailer = True
            break
        off = align4(data_end)
    if not entries:
        raise ValueError(f"{source}: empty or too-short cpio archive")
    if not saw_trailer:
        raise ValueError(f"{source}: TRAILER!!! entry not found")
    return entries


def load_cpio_archive(path: Path) -> tuple[list[CpioEntry], dict[str, Any]]:
    raw = path.read_bytes()
    compressed = raw.startswith(b"\x1f\x8b") or path.suffix == ".gz"
    payload = gzip.decompress(raw) if compressed else raw
    entries = parse_newc_cpio(payload, str(path))
    return entries, {
        "path": str(path),
        "compressed": compressed,
        "file_sha256": sha256_bytes(raw),
        "file_size": len(raw),
        "payload_sha256": sha256_bytes(payload),
        "payload_size": len(payload),
        "entry_count_including_trailer": len(entries),
    }


def module_hashes_from_cpio(entries: Iterable[CpioEntry]) -> dict[str, dict[str, Any]]:
    modules: dict[str, dict[str, Any]] = {}
    duplicates: list[str] = []
    for entry in entries:
        name = entry.normalized_name
        if not (name.startswith("modules/") and name.endswith(".ko")):
            continue
        basename = name.rsplit("/", 1)[-1]
        if basename in modules:
            duplicates.append(basename)
        modules[basename] = {
            "sha256": sha256_bytes(entry.data),
            "size": entry.filesize,
            "cpio_name": name,
        }
    if duplicates:
        for name in duplicates:
            modules[name]["duplicate_basename"] = True
    return modules


def compare_cpio_entries(
    baseline: list[CpioEntry],
    candidate: list[CpioEntry],
    allow_identical_init: bool = False,
) -> dict[str, Any]:
    base_names = [x.name for x in baseline]
    cand_names = [x.name for x in candidate]
    order_equal = base_names == cand_names
    result: dict[str, Any] = {
        "entry_order_equal": order_equal,
        "baseline_entry_count": len(baseline),
        "candidate_entry_count": len(candidate),
        "entries_only_in_baseline": sorted(set(base_names) - set(cand_names)),
        "entries_only_in_candidate": sorted(set(cand_names) - set(base_names)),
        "changed_payload_entries": [],
        "unauthorized_payload_changes": [],
        "metadata_changes": [],
        "init_payload_changed": False,
        "init_metadata_equal_except_size": True,
        "noninit_metadata_equal": True,
        "noninit_payloads_byte_equal": True,
    }
    if not order_equal:
        # Name-order divergence is itself fatal.  Still compare same-named entries
        # so the JSON explains whether the divergence is only ordering or also
        # includes unauthorized payload/metadata edits.
        base_by_name = {x.name: x for x in baseline}
        cand_by_name = {x.name: x for x in candidate}
        for name in sorted(set(base_names) & set(cand_names)):
            base = base_by_name[name]
            cand = cand_by_name[name]
            norm = base.normalized_name
            payload_diff = bytes(base.data) != bytes(cand.data)
            if norm == "init":
                if payload_diff:
                    result["init_payload_changed"] = True
                    result["changed_payload_entries"].append(name)
                if base.metadata_except_filesize() != cand.metadata_except_filesize():
                    result["init_metadata_equal_except_size"] = False
                    result["metadata_changes"].append(name)
            else:
                if payload_diff:
                    result["noninit_payloads_byte_equal"] = False
                    result["unauthorized_payload_changes"].append(name)
                    result["changed_payload_entries"].append(name)
                if base.fields != cand.fields:
                    result["noninit_metadata_equal"] = False
                    result["metadata_changes"].append(name)
        return result

    for base, cand in zip(baseline, candidate):
        name = base.name
        norm = base.normalized_name
        payload_diff = bytes(base.data) != bytes(cand.data)
        if norm == "init":
            if payload_diff:
                result["init_payload_changed"] = True
                result["changed_payload_entries"].append(name)
            if base.metadata_except_filesize() != cand.metadata_except_filesize():
                result["init_metadata_equal_except_size"] = False
                result["metadata_changes"].append(name)
            continue
        if payload_diff:
            result["noninit_payloads_byte_equal"] = False
            result["unauthorized_payload_changes"].append(name)
            result["changed_payload_entries"].append(name)
        if base.fields != cand.fields:
            result["noninit_metadata_equal"] = False
            result["metadata_changes"].append(name)

    only_allowed = (
        order_equal
        and not result["unauthorized_payload_changes"]
        and not result["metadata_changes"]
        and (result["init_payload_changed"] or allow_identical_init)
    )
    result["only_init_payload_changed"] = only_allowed
    return result


def u32be(data: bytes, off: int) -> int:
    return struct.unpack_from(">I", data, off)[0]


def _fdt_cstring(data: bytes, off: int, limit: int) -> bytes:
    end = data.find(b"\0", off, limit)
    if end < 0:
        raise ValueError(f"unterminated FDT string at offset {off}")
    return data[off:end]


def parse_fdt_phandles(path: Path) -> dict[str, Any]:
    """Parse enough of an FDT to enumerate phandle properties.

    The vendor v3e DTBs used by this project may contain a small non-token tail
    inside the declared structure block after the root node closes.  As in the
    existing fdt_probe.py, that tail is tolerated but recorded.
    """
    data = path.read_bytes()
    if len(data) < 40:
        raise ValueError("file too short for an FDT header")
    magic = u32be(data, 0)
    if magic != FDT_MAGIC:
        raise ValueError(f"bad FDT magic 0x{magic:08x}")
    (totalsize, off_struct, off_strings, off_rsvmap, version,
     last_comp, boot_cpuid, size_strings, size_struct) = struct.unpack_from(">9I", data, 4)
    if totalsize > len(data):
        raise ValueError(f"FDT totalsize {totalsize} exceeds file size {len(data)}")
    if off_struct + size_struct > len(data) or off_strings + size_strings > len(data):
        raise ValueError("FDT structure/string block outside file")

    pos = off_struct
    end = off_struct + size_struct
    depth = 0
    root_closed = False
    trailing_hex = None
    phandles: list[dict[str, Any]] = []
    node_count = 0
    property_count = 0
    stack: list[str] = []

    while pos < end:
        token_off = pos
        token = u32be(data, pos)
        pos += 4
        if token == FDT_BEGIN_NODE:
            name_b = _fdt_cstring(data, pos, end)
            pos = align4(pos + len(name_b) + 1)
            name = name_b.decode("utf-8", "replace")
            if not stack:
                path = "/"
            else:
                parent = stack[-1]
                path = (parent.rstrip("/") + "/" + name) if parent != "/" else "/" + name
            stack.append(path)
            depth += 1
            node_count += 1
        elif token == FDT_END_NODE:
            if not stack:
                raise ValueError(f"END_NODE with empty stack at {token_off}")
            stack.pop()
            depth -= 1
            if depth == 0:
                root_closed = True
        elif token == FDT_PROP:
            if pos + 8 > end:
                raise ValueError(f"truncated FDT_PROP header at {token_off}")
            length, nameoff = struct.unpack_from(">II", data, pos)
            pos += 8
            prop_name_b = _fdt_cstring(
                data, off_strings + nameoff, off_strings + size_strings)
            prop_name = prop_name_b.decode("utf-8", "replace")
            if pos + length > end:
                raise ValueError(f"truncated property {prop_name!r} at {token_off}")
            value = data[pos:pos + length]
            pos = align4(pos + length)
            if not stack:
                raise ValueError(f"property {prop_name!r} outside any node")
            property_count += 1
            if prop_name in ("phandle", "linux,phandle") and length >= 4:
                phandles.append({
                    "value": struct.unpack_from(">I", value, 0)[0],
                    "path": stack[-1],
                    "property": prop_name,
                })
        elif token == FDT_NOP:
            continue
        elif token == FDT_END:
            break
        else:
            if root_closed and not stack:
                trailing_hex = data[token_off:end].hex()
                break
            raise ValueError(f"unknown FDT token 0x{token:08x} at {token_off}")

    if node_count == 0:
        raise ValueError("no FDT root node")
    if stack:
        raise ValueError("unbalanced FDT node stack")

    values = [x["value"] for x in phandles]
    unique = sorted(set(values))
    value_counts: dict[int, int] = {}
    for value in values:
        value_counts[value] = value_counts.get(value, 0) + 1
    duplicates = sorted(x for x, count in value_counts.items() if count > 1)
    max_value = max(unique) if unique else 0
    used = set(unique)
    holes = [x for x in range(1, max_value + 1) if x not in used]
    return {
        "path": str(path),
        "sha256": sha256_bytes(data),
        "size": len(data),
        "header": {
            "totalsize": totalsize,
            "version": version,
            "last_comp_version": last_comp,
            "boot_cpuid_phys": boot_cpuid,
            "off_dt_struct": off_struct,
            "off_dt_strings": off_strings,
            "size_dt_struct": size_struct,
            "size_dt_strings": size_strings,
            "off_mem_rsvmap": off_rsvmap,
            "struct_trailing_bytes_hex": trailing_hex,
        },
        "node_count": node_count,
        "property_count": property_count,
        "phandle_property_count": len(values),
        "unique_phandle_count": len(unique),
        "duplicate_phandles": duplicates,
        "max_phandle": max_value,
        "holes_below_max": holes,
        "holes_below_max_count": len(holes),
    }


def parse_boot_image(path: Path) -> dict[str, Any]:
    blob = path.read_bytes()
    if len(blob) < 1660:
        raise ValueError("file too short for an Android boot v2 header")
    magic = blob[:8]
    (kernel_size, kernel_addr, ramdisk_size, ramdisk_addr,
     second_size, second_addr, tags_addr, page_size,
     header_version) = struct.unpack_from("<9I", blob, 8)
    dtb_size, dtb_addr = struct.unpack_from("<II", blob, 1648)
    if page_size == 0 or page_size > 65536:
        raise ValueError(f"implausible boot page size {page_size}")

    def pages(size: int) -> int:
        return (size + page_size - 1) // page_size

    kernel_off = page_size
    ramdisk_off = kernel_off + pages(kernel_size) * page_size
    second_off = ramdisk_off + pages(ramdisk_size) * page_size
    dtb_off = second_off + pages(second_size) * page_size
    segments = {
        "kernel": (kernel_off, kernel_size),
        "ramdisk": (ramdisk_off, ramdisk_size),
        "second": (second_off, second_size),
        "dtb": (dtb_off, dtb_size),
    }
    hashes: dict[str, str | None] = {}
    fits: dict[str, bool] = {}
    for name, (off, size) in segments.items():
        fits[name] = off + size <= len(blob)
        hashes[name] = sha256_bytes(blob[off:off + size]) if fits[name] else None
    return {
        "path": str(path),
        "sha256": sha256_bytes(blob),
        "size": len(blob),
        "magic": magic.decode("ascii", "replace"),
        "magic_ok": magic == b"ANDROID!",
        "header_version": header_version,
        "page_size": page_size,
        "kernel_size": kernel_size,
        "kernel_addr": kernel_addr,
        "ramdisk_size": ramdisk_size,
        "ramdisk_addr": ramdisk_addr,
        "second_size": second_size,
        "second_addr": second_addr,
        "tags_addr": tags_addr,
        "dtb_size": dtb_size,
        "dtb_addr": dtb_addr,
        "segment_offsets": {k: v[0] for k, v in segments.items()},
        "segment_fits": fits,
        "segment_sha256": hashes,
    }


def find_one_existing(candidates: Iterable[Path], description: str) -> Path:
    existing = [p for p in candidates if p.exists()]
    if not existing:
        raise GateInputError(f"missing {description}; tried: " + ", ".join(map(str, candidates)))
    return existing[0]


@dataclass
class Package:
    input_path: Path
    role: str
    input_kind: str
    root: Path
    candidate_dir: Path
    evidence_path: Path | None
    evidence: dict[str, Any]
    provenance_path: Path | None
    provenance: dict[str, Any]

    def artifact(self, name: str) -> Path:
        return self.candidate_dir / name


def _load_json_if_exists(path: Path | None) -> dict[str, Any]:
    if path is None or not path.exists():
        return {}
    return load_json_file(path)


def resolve_package(path_text: str, role: str, force_evidence: bool = False) -> Package:
    path = Path(path_text).expanduser().resolve()
    input_kind = "evidence" if force_evidence or path.is_file() else "directory"
    evidence_path: Path | None = None
    if input_kind == "evidence":
        if not path.exists():
            raise GateInputError(f"{role}: evidence file does not exist: {path}")
        evidence_path = path
        root = path.parent
        candidate_dir = root / "candidate" if (root / "candidate").is_dir() else root
    else:
        if not path.exists():
            raise GateInputError(f"{role}: package directory does not exist: {path}")
        if (path / "candidate").is_dir():
            root = path
            candidate_dir = path / "candidate"
        elif (path / "kernel.Image").exists() or (path / "dtb-v3e.dtb").exists():
            candidate_dir = path
            root = path.parent
        else:
            raise GateInputError(
                f"{role}: cannot identify package layout for {path}; "
                "pass the package root or its candidate/ directory")
        if (root / "evidence.json").exists():
            evidence_path = root / "evidence.json"

    provenance_path = candidate_dir / "build-provenance.json"
    return Package(
        input_path=path,
        role=role,
        input_kind=input_kind,
        root=root,
        candidate_dir=candidate_dir,
        evidence_path=evidence_path,
        evidence=_load_json_if_exists(evidence_path),
        provenance_path=provenance_path if provenance_path.exists() else None,
        provenance=_load_json_if_exists(provenance_path if provenance_path.exists() else None),
    )


def evidence_artifact(evidence: dict[str, Any], basename: str) -> tuple[str, dict[str, Any]] | None:
    artifacts = evidence.get("artifacts")
    if not isinstance(artifacts, dict):
        return None
    matches: list[tuple[str, dict[str, Any]]] = []
    for key, value in artifacts.items():
        norm = str(key).replace("\\", "/")
        if norm == basename or norm.endswith("/" + basename):
            if isinstance(value, dict):
                matches.append((str(key), value))
    return matches[0] if matches else None


def recorded_hash(pkg: Package, basename: str, provenance_key: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if provenance_key and isinstance(pkg.provenance.get(provenance_key), str):
        out["build_provenance_sha256"] = pkg.provenance[provenance_key]
    art = evidence_artifact(pkg.evidence, basename)
    if art:
        key, value = art
        out["evidence_artifact_key"] = key
        if isinstance(value.get("sha256"), str):
            out["evidence_sha256"] = value["sha256"]
        if isinstance(value.get("size"), int):
            out["evidence_size"] = value["size"]
    return out


def normalize_module_evidence(evidence: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw = evidence.get("module_hashes")
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for key, value in raw.items():
        name = str(key).replace("\\", "/").rsplit("/", 1)[-1]
        if isinstance(value, str):
            out[name] = {"sha256": value}
        elif isinstance(value, dict):
            out[name] = dict(value)
    return out


def find_initramfs(pkg: Package) -> Path:
    cdir = pkg.candidate_dir
    preferred = [
        cdir / "initramfs-kcap.cpio",
        cdir / "initramfs.cpio",
        cdir / "initramfs-kcap.cpio.gz",
        cdir / "initramfs.cpio.gz",
    ]
    existing = [p for p in preferred if p.exists()]
    if existing:
        return existing[0]
    matches = sorted(cdir.glob("*.cpio")) + sorted(cdir.glob("*.cpio.gz"))
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise GateInputError(f"{pkg.role}: ambiguous initramfs candidates: {matches}")
    raise GateInputError(f"{pkg.role}: no initramfs .cpio/.cpio.gz found in {cdir}")


def find_compressed_ramdisk(pkg: Package) -> Path | None:
    cdir = pkg.candidate_dir
    for name in ("initramfs-kcap.cpio.gz", "initramfs.cpio.gz"):
        p = cdir / name
        if p.exists():
            return p
    matches = sorted(cdir.glob("*.cpio.gz"))
    return matches[0] if len(matches) == 1 else None


def resolve_boot_image(pkg: Package) -> Path:
    image_info = pkg.evidence.get("image")
    candidates: list[Path] = []
    if isinstance(image_info, dict) and isinstance(image_info.get("path"), str):
        raw = Path(image_info["path"]).expanduser()
        candidates.append(raw)
        if not raw.is_absolute():
            candidates.extend([pkg.root / raw, pkg.candidate_dir / raw])
    matches = sorted(pkg.candidate_dir.glob("*.img"))
    candidates.extend(matches)
    existing: list[Path] = []
    seen: set[str] = set()
    for p in candidates:
        try:
            rp = p.resolve()
        except OSError:
            rp = p
        if rp.exists() and str(rp) not in seen:
            existing.append(rp)
            seen.add(str(rp))
    if len(existing) == 1:
        return existing[0]
    if not existing:
        raise GateInputError(f"{pkg.role}: no boot .img found")
    raise GateInputError(f"{pkg.role}: ambiguous boot images: {[str(x) for x in existing]}")


class GateResult:
    def __init__(self) -> None:
        self.checks: list[dict[str, Any]] = []
        self.warnings: list[str] = []
        self.notes: list[str] = []

    def check(self, check_id: str, ok: bool, detail: dict[str, Any] | None = None,
              fatal: bool = True) -> None:
        item = {
            "id": check_id,
            "ok": bool(ok),
            "fatal": bool(fatal),
        }
        if detail is not None:
            item["detail"] = detail
        self.checks.append(item)

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    def note(self, message: str) -> None:
        self.notes.append(message)

    @property
    def failures(self) -> list[str]:
        return [x["id"] for x in self.checks if x["fatal"] and not x["ok"]]

    @property
    def ok(self) -> bool:
        return not self.failures


def add_file_exact_check(
    gate: GateResult,
    check_id: str,
    label: str,
    cand_path: Path,
    base_path: Path | None,
    base_expected_hash: str | None,
) -> dict[str, Any]:
    cand_hash = sha256_file(cand_path)
    cand_size = cand_path.stat().st_size
    detail: dict[str, Any] = {
        "candidate_path": str(cand_path),
        "candidate_sha256": cand_hash,
        "candidate_size": cand_size,
    }
    if base_path is not None:
        base_hash = sha256_file(base_path)
        base_size = base_path.stat().st_size
        detail.update({
            "baseline_path": str(base_path),
            "baseline_sha256": base_hash,
            "baseline_size": base_size,
            "comparison": "direct-bytes",
        })
        ok = cand_hash == base_hash and cand_size == base_size
    else:
        detail.update({
            "baseline_evidence_sha256": base_expected_hash,
            "comparison": "candidate-file-vs-baseline-evidence-hash",
        })
        ok = bool(base_expected_hash) and cand_hash == base_expected_hash
    gate.check(check_id, ok, detail)
    return detail


def check_recorded_hash(
    gate: GateResult,
    pkg: Package,
    basename: str,
    actual_sha256: str,
    actual_size: int,
    provenance_key: str | None,
    required_for_candidate: bool = True,
) -> None:
    rec = recorded_hash(pkg, basename, provenance_key)
    comparisons: dict[str, bool] = {}
    for key in ("build_provenance_sha256", "evidence_sha256"):
        if key in rec:
            comparisons[key] = rec[key] == actual_sha256
    if "evidence_size" in rec:
        comparisons["evidence_size"] = rec["evidence_size"] == actual_size
    has_any = bool(comparisons)
    ok = has_any and all(comparisons.values())
    if not has_any and not (required_for_candidate and pkg.role == "candidate"):
        ok = True
    gate.check(
        f"{pkg.role}_{basename.replace('.', '_').replace('-', '_')}_recorded_hash_consistent",
        ok,
        {
            "path": str(pkg.artifact(basename)),
            "actual_sha256": actual_sha256,
            "actual_size": actual_size,
            "recorded": rec,
            "comparisons": comparisons,
            "required": bool(required_for_candidate and pkg.role == "candidate"),
        },
    )


def artifact_hash_from_evidence(pkg: Package, basename: str, provenance_key: str | None = None) -> str | None:
    if provenance_key and isinstance(pkg.provenance.get(provenance_key), str):
        return pkg.provenance[provenance_key]
    art = evidence_artifact(pkg.evidence, basename)
    if art and isinstance(art[1].get("sha256"), str):
        return art[1]["sha256"]
    return None


def humanize_hex(value: int) -> str:
    return f"0x{value:x}"


def build_gate(args: argparse.Namespace) -> dict[str, Any]:
    gate = GateResult()
    candidate = resolve_package(args.candidate, "candidate")
    if args.baseline_evidence:
        baseline = resolve_package(args.baseline_evidence, "baseline", force_evidence=True)
    else:
        baseline = resolve_package(args.baseline, "baseline")

    artifacts: dict[str, Any] = {
        "candidate": {
            "input": str(candidate.input_path),
            "root": str(candidate.root),
            "candidate_dir": str(candidate.candidate_dir),
            "evidence": str(candidate.evidence_path) if candidate.evidence_path else None,
            "build_provenance": str(candidate.provenance_path) if candidate.provenance_path else None,
        },
        "baseline": {
            "input": str(baseline.input_path),
            "input_kind": baseline.input_kind,
            "root": str(baseline.root),
            "candidate_dir": str(baseline.candidate_dir),
            "evidence": str(baseline.evidence_path) if baseline.evidence_path else None,
            "build_provenance": str(baseline.provenance_path) if baseline.provenance_path else None,
        },
    }

    gate.check("candidate_evidence_json_present", candidate.evidence_path is not None,
               {"path": str(candidate.evidence_path) if candidate.evidence_path else None})
    gate.check("candidate_build_provenance_present", candidate.provenance_path is not None,
               {"path": str(candidate.provenance_path) if candidate.provenance_path else None})
    gate.check("baseline_evidence_json_present", baseline.evidence_path is not None,
               {"path": str(baseline.evidence_path) if baseline.evidence_path else None})

    # Direct artifact locations.  For evidence-only baselines these may be absent;
    # in that case the evidence hash is the compatibility fallback.
    artifact_specs = [
        ("kernel.Image", "kernel_image_sha256", "kernel"),
        ("dtb-v3e.dtb", "dtb_sha256", "dtb"),
        ("cmdline.txt", "cmdline_sha256", "cmdline"),
    ]
    paths: dict[tuple[str, str], Path | None] = {}
    for pkg in (candidate, baseline):
        for basename, _prov, _label in artifact_specs:
            p = pkg.artifact(basename)
            paths[(pkg.role, basename)] = p if p.exists() else None

    for basename, _prov, _label in artifact_specs:
        gate.check(
            f"candidate_{basename.replace('.', '_').replace('-', '_')}_present",
            paths[("candidate", basename)] is not None,
            {"expected": str(candidate.artifact(basename))},
        )
    if baseline.input_kind == "directory":
        for basename, _prov, _label in artifact_specs:
            gate.check(
                f"baseline_{basename.replace('.', '_').replace('-', '_')}_present",
                paths[("baseline", basename)] is not None,
                {"expected": str(baseline.artifact(basename))},
            )

    file_details: dict[str, Any] = {}
    for basename, prov_key, label in artifact_specs:
        cp = paths[("candidate", basename)]
        if cp is None:
            continue
        bp = paths[("baseline", basename)]
        expected = artifact_hash_from_evidence(baseline, basename, prov_key)
        detail = add_file_exact_check(
            gate, f"{label}_exactly_matches_baseline", label, cp, bp, expected)
        file_details[label] = detail
        check_recorded_hash(gate, candidate, basename, detail["candidate_sha256"],
                            detail["candidate_size"], prov_key, required_for_candidate=True)
        if bp is not None:
            check_recorded_hash(gate, baseline, basename, detail["baseline_sha256"],
                                detail["baseline_size"], prov_key, required_for_candidate=False)

    # Static audit evidence: the candidate must have an explicit empty failed list.
    def static_audit_status(pkg: Package, required: bool) -> None:
        statuses: list[dict[str, Any]] = []
        ev_sc = pkg.evidence.get("static_checks")
        if isinstance(ev_sc, dict) and isinstance(ev_sc.get("failed"), list):
            statuses.append({
                "source": "evidence.json:static_checks",
                "failed": ev_sc.get("failed"),
                "passed": ev_sc.get("passed"),
                "total": ev_sc.get("total"),
            })
        sc_path = pkg.candidate_dir / "evidence" / "static-checks.json"
        if sc_path.exists():
            try:
                sc = load_json_file(sc_path)
                if isinstance(sc.get("failed"), list):
                    statuses.append({
                        "source": str(sc_path),
                        "failed": sc.get("failed"),
                        "passed": len([v for v in sc.get("checks", {}).values() if v is True]) if isinstance(sc.get("checks"), dict) else None,
                        "total": len(sc.get("checks", {})) if isinstance(sc.get("checks"), dict) else None,
                    })
            except Exception as exc:  # JSON corruption must not disappear.
                statuses.append({"source": str(sc_path), "parse_error": str(exc), "failed": ["parse_error"]})
        ok = bool(statuses) and all(x.get("failed") == [] for x in statuses)
        if not statuses and not required:
            ok = True
        gate.check(
            f"{pkg.role}_static_checks_failed_empty",
            ok,
            {"required": required, "statuses": statuses},
        )

    static_audit_status(candidate, required=True)
    static_audit_status(baseline, required=False)

    # Boot image header and segment binding.
    boot_info: dict[str, Any] | None = None
    try:
        boot_image = resolve_boot_image(candidate)
        boot_info = parse_boot_image(boot_image)
        artifacts["candidate"]["boot_image"] = str(boot_image)
        gate.check("boot_magic_android", boot_info["magic_ok"], {
            "path": str(boot_image), "magic": boot_info["magic"]})
        gate.check("boot_header_version_2", boot_info["header_version"] == 2, {
            "path": str(boot_image),
            "header_version": boot_info["header_version"],
            "page_size": boot_info["page_size"],
        })
        if args.expected_page_size is not None:
            gate.check("boot_page_size_expected", boot_info["page_size"] == args.expected_page_size, {
                "expected": args.expected_page_size,
                "actual": boot_info["page_size"],
            })
        gate.check("boot_segments_fit_image", all(boot_info["segment_fits"].values()),
                   {"segment_fits": boot_info["segment_fits"], "image_size": boot_info["size"]})
        if not args.skip_boot_segment_check:
            expected_segments: dict[str, tuple[str, Path | None]] = {
                "kernel": ("kernel.Image", paths[("candidate", "kernel.Image")]),
                "dtb": ("dtb-v3e.dtb", paths[("candidate", "dtb-v3e.dtb")]),
            }
            ramdisk_gz = find_compressed_ramdisk(candidate)
            expected_segments["ramdisk"] = ("initramfs compressed cpio.gz", ramdisk_gz)
            segment_detail: dict[str, Any] = {}
            segment_ok = True
            for seg, (label, path) in expected_segments.items():
                if path is None or not path.exists():
                    segment_ok = False
                    segment_detail[seg] = {"ok": False, "error": f"missing {label}"}
                    continue
                actual = sha256_file(path)
                embedded = boot_info["segment_sha256"].get(seg)
                size_match = path.stat().st_size == boot_info.get(seg + "_size")
                ok = actual == embedded and size_match
                segment_ok = segment_ok and ok
                segment_detail[seg] = {
                    "ok": ok,
                    "file": str(path),
                    "file_sha256": actual,
                    "embedded_sha256": embedded,
                    "file_size": path.stat().st_size,
                    "embedded_size": boot_info.get(seg + "_size"),
                }
            gate.check("boot_image_segments_match_input_artifacts", segment_ok, segment_detail)
    except Exception as exc:
        gate.check("boot_image_parseable", False, {"error": str(exc)})

    # DTB phandle ceiling and hole inventory.
    dtb_info: dict[str, Any] | None = None
    cand_dtb = paths[("candidate", "dtb-v3e.dtb")]
    if cand_dtb is not None:
        try:
            dtb_info = parse_fdt_phandles(cand_dtb)
            artifacts["dtb_phandles"] = {
                "max_phandle": humanize_hex(dtb_info["max_phandle"]),
                "expected_max_phandle": humanize_hex(args.expected_max_phandle),
                "holes_below_max_count": dtb_info["holes_below_max_count"],
                "holes_below_max": [humanize_hex(x) for x in dtb_info["holes_below_max"]],
                "unique_phandle_count": dtb_info["unique_phandle_count"],
                "phandle_property_count": dtb_info["phandle_property_count"],
                "duplicate_phandles": [humanize_hex(x) for x in dtb_info["duplicate_phandles"]],
            }
            gate.check(
                "dtb_max_phandle_expected",
                dtb_info["max_phandle"] == args.expected_max_phandle,
                {
                    "expected": humanize_hex(args.expected_max_phandle),
                    "actual": humanize_hex(dtb_info["max_phandle"]),
                    "holes_below_max_count": dtb_info["holes_below_max_count"],
                },
            )
            gate.check(
                "dtb_phandles_unique",
                not dtb_info["duplicate_phandles"],
                {"duplicates": [humanize_hex(x) for x in dtb_info["duplicate_phandles"]]},
            )
        except Exception as exc:
            gate.check("dtb_phandle_parse", False, {"error": str(exc), "path": str(cand_dtb)})

    # Initramfs comparison.  Direct comparison is the norm; evidence-only fallback
    # is explicit and marked as such.
    initramfs_info: dict[str, Any] = {"mode": None}
    cand_cpio_path: Path | None = None
    base_cpio_path: Path | None = None
    cand_entries: list[CpioEntry] | None = None
    base_entries: list[CpioEntry] | None = None
    cand_modules: dict[str, dict[str, Any]] = {}
    base_modules: dict[str, dict[str, Any]] = {}
    try:
        cand_cpio_path = find_initramfs(candidate)
        cand_entries, cand_cpio_meta = load_cpio_archive(cand_cpio_path)
        cand_modules = module_hashes_from_cpio(cand_entries)
        initramfs_info["candidate"] = cand_cpio_meta
    except Exception as exc:
        gate.check("candidate_initramfs_parseable", False, {"error": str(exc)})
    try:
        base_cpio_path = find_initramfs(baseline)
        base_entries, base_cpio_meta = load_cpio_archive(base_cpio_path)
        base_modules = module_hashes_from_cpio(base_entries)
        initramfs_info["baseline"] = base_cpio_meta
    except Exception as exc:
        if baseline.input_kind == "directory":
            gate.check("baseline_initramfs_parseable", False, {"error": str(exc)})
        else:
            initramfs_info["baseline_parse_error"] = str(exc)

    if cand_entries is not None and base_entries is not None:
        cpio_cmp = compare_cpio_entries(
            base_entries, cand_entries, allow_identical_init=args.allow_identical_init)
        initramfs_info["mode"] = "direct-cpio-entry-compare"
        initramfs_info["comparison"] = cpio_cmp
        gate.check(
            "initramfs_only_init_payload_changed",
            bool(cpio_cmp.get("only_init_payload_changed")),
            cpio_cmp,
        )
    elif cand_entries is not None and baseline.input_kind == "evidence":
        # Compatibility mode for a baseline supplied only as evidence.json.  The
        # candidate-side audit must explicitly assert the restricted cpio diff;
        # otherwise the gate fails closed because a whole-cpio hash cannot prove
        # entry-level invariance.
        sc_path = candidate.candidate_dir / "evidence" / "static-checks.json"
        static = load_json_file(sc_path) if sc_path.exists() else {}
        checks = static.get("checks", {}) if isinstance(static.get("checks"), dict) else {}
        evidence_keys = [k for k in checks if k.startswith("cpio_")]
        fallback_ok = bool(evidence_keys) and all(bool(checks[k]) for k in evidence_keys)
        initramfs_info["mode"] = "evidence-static-checks-fallback"
        initramfs_info["fallback_static_cpio_checks"] = {k: checks.get(k) for k in evidence_keys}
        gate.check(
            "initramfs_only_init_payload_changed",
            fallback_ok,
            {
                "reason": "baseline cpio bytes unavailable; relying on candidate static cpio checks",
                "static_cpio_checks": {k: checks.get(k) for k in evidence_keys},
            },
        )
        gate.warn("baseline evidence-only mode: initramfs comparison uses candidate static-check evidence, not direct baseline cpio bytes")

    # Module hashes: compute from cpio, enforce exact 41-entry equality, and use
    # evidence module_hashes as a consistency check when present.
    module_detail: dict[str, Any] = {
        "expected_count": args.expected_module_count,
        "candidate_count": len(cand_modules),
        "baseline_count": len(base_modules),
    }
    if cand_modules:
        gate.check("module_count_expected", len(cand_modules) == args.expected_module_count,
                   module_detail)
    if cand_modules and base_modules:
        cand_map = {k: v["sha256"] for k, v in cand_modules.items()}
        base_map = {k: v["sha256"] for k, v in base_modules.items()}
        missing_in_candidate = sorted(set(base_map) - set(cand_map))
        missing_in_baseline = sorted(set(cand_map) - set(base_map))
        mismatched = sorted(k for k in set(cand_map) & set(base_map) if cand_map[k] != base_map[k])
        gate.check("module_hashes_exactly_match_baseline", not missing_in_candidate and not missing_in_baseline and not mismatched, {
            "expected_count": args.expected_module_count,
            "candidate_count": len(cand_map),
            "baseline_count": len(base_map),
            "missing_in_candidate": missing_in_candidate,
            "missing_in_baseline": missing_in_baseline,
            "mismatched": mismatched,
        })
    elif baseline.input_kind == "evidence" and cand_modules:
        base_ev_modules = normalize_module_evidence(baseline.evidence)
        cand_map = {k: v["sha256"] for k, v in cand_modules.items()}
        base_map = {k: v.get("sha256") for k, v in base_ev_modules.items()}
        mismatched = sorted(k for k in set(cand_map) & set(base_map) if cand_map[k] != base_map[k])
        ok = bool(base_map) and set(cand_map) == set(base_map) and not mismatched
        gate.check("module_hashes_exactly_match_baseline", ok, {
            "comparison": "candidate-cpio-vs-baseline-evidence-module_hashes",
            "candidate_count": len(cand_map),
            "baseline_evidence_count": len(base_map),
            "mismatched": mismatched,
        })
    elif baseline.input_kind == "directory":
        gate.check("module_hashes_exactly_match_baseline", False,
                   {"error": "module extraction incomplete", **module_detail})

    def check_module_evidence(pkg: Package, actual: dict[str, dict[str, Any]], required: bool) -> None:
        ev_modules = normalize_module_evidence(pkg.evidence)
        if not ev_modules:
            if required:
                # R2 is the known legacy format: it has no top-level module_hashes.
                # Direct cpio extraction is stronger evidence, so this is a warning,
                # not a hard failure.
                gate.warn(f"{pkg.role}: evidence.json has no module_hashes; reconstructed hashes directly from initramfs cpio")
            return
        diffs: dict[str, Any] = {}
        all_names = sorted(set(ev_modules) | set(actual))
        for name in all_names:
            ev = ev_modules.get(name)
            act = actual.get(name)
            problem: dict[str, Any] = {}
            if ev is None:
                problem["error"] = "missing_in_evidence"
            elif act is None:
                problem["error"] = "missing_in_cpio"
            else:
                if ev.get("sha256") != act.get("sha256"):
                    problem["sha256"] = {"evidence": ev.get("sha256"), "actual": act.get("sha256")}
                if isinstance(ev.get("size"), int) and ev.get("size") != act.get("size"):
                    problem["size"] = {"evidence": ev.get("size"), "actual": act.get("size")}
            if problem:
                diffs[name] = problem
        gate.check(f"{pkg.role}_module_hashes_evidence_consistent", not diffs, {
            "evidence_count": len(ev_modules),
            "actual_count": len(actual),
            "differences": diffs,
        })

    if cand_modules:
        check_module_evidence(candidate, cand_modules, required=True)
    if base_modules:
        check_module_evidence(baseline, base_modules, required=True)
    elif baseline.input_kind == "evidence" and not normalize_module_evidence(baseline.evidence):
        gate.warn("baseline evidence-only input has no module_hashes and no resolvable cpio; module equality cannot be proven")

    artifacts["initramfs"] = initramfs_info
    artifacts["modules"] = {
        "expected_count": args.expected_module_count,
        "candidate_count": len(cand_modules),
        "baseline_count": len(base_modules),
        "candidate": {k: {"sha256": v["sha256"], "size": v["size"]} for k, v in sorted(cand_modules.items())},
        "baseline": {k: {"sha256": v["sha256"], "size": v["size"]} for k, v in sorted(base_modules.items())},
    }
    if boot_info is not None:
        artifacts["boot_header"] = {
            "path": boot_info["path"],
            "sha256": boot_info["sha256"],
            "size": boot_info["size"],
            "header_version": boot_info["header_version"],
            "page_size": boot_info["page_size"],
            "kernel_size": boot_info["kernel_size"],
            "ramdisk_size": boot_info["ramdisk_size"],
            "dtb_size": boot_info["dtb_size"],
        }

    passed = sum(1 for x in gate.checks if x["ok"])
    total = len(gate.checks)
    result = {
        "tool": "build_gate.py",
        "schema_version": 1,
        "generated_at": _datetime.datetime.now(_datetime.timezone.utc).isoformat(),
        "verdict": "PASS" if gate.ok else "FAIL",
        "ok": gate.ok,
        "checks_passed": passed,
        "checks_total": total,
        "failed_checks": gate.failures,
        "warnings": gate.warnings,
        "notes": gate.notes,
        "parameters": {
            "expected_max_phandle": humanize_hex(args.expected_max_phandle),
            "expected_module_count": args.expected_module_count,
            "allow_identical_init": args.allow_identical_init,
            "expected_page_size": args.expected_page_size,
            "skip_boot_segment_check": args.skip_boot_segment_check,
        },
        "artifacts": artifacts,
        "checks": gate.checks,
    }
    return result


def format_human(result: dict[str, Any]) -> str:
    lines: list[str] = []
    verdict = result["verdict"]
    lines.append(f"构建硬门 {verdict}: checks {result['checks_passed']}/{result['checks_total']}")
    lines.append(f"candidate: {result['artifacts']['candidate']['input']}")
    lines.append(f"baseline : {result['artifacts']['baseline']['input']} ({result['artifacts']['baseline']['input_kind']})")
    dtb = result["artifacts"].get("dtb_phandles")
    if dtb:
        holes = dtb.get("holes_below_max", [])
        preview = ",".join(holes[:6]) + (",..." if len(holes) > 6 else "")
        lines.append(
            f"DTB max phandle: {dtb['max_phandle']} (期望 {dtb['expected_max_phandle']}), "
            f"剩余空号 {dtb['holes_below_max_count']} 个 [{preview}]")
    boot = result["artifacts"].get("boot_header")
    if boot:
        lines.append(f"boot header: v{boot['header_version']}, page={boot['page_size']}, image={boot['path']}")
    initramfs = result["artifacts"].get("initramfs", {})
    cmp = initramfs.get("comparison") or {}
    if cmp:
        lines.append(
            "initramfs: changed_payload="
            + ",".join(cmp.get("changed_payload_entries") or ["<none>"])
            + f", order_equal={cmp.get('entry_order_equal')}, "
            + f"noninit_payload_equal={cmp.get('noninit_payloads_byte_equal')}")
    else:
        lines.append(f"initramfs: mode={initramfs.get('mode')}")
    mods = result["artifacts"].get("modules", {})
    lines.append(f"modules: candidate={mods.get('candidate_count')} baseline={mods.get('baseline_count')} expected={mods.get('expected_count')}")
    if result.get("warnings"):
        lines.append("警告:")
        for item in result["warnings"]:
            lines.append(f"  - {item}")
    if result.get("failed_checks"):
        lines.append("失败检查:")
        by_id = {x["id"]: x for x in result["checks"]}
        for check_id in result["failed_checks"]:
            detail = by_id.get(check_id, {}).get("detail")
            suffix = ""
            if isinstance(detail, dict):
                if "actual" in detail and "expected" in detail:
                    suffix = f" (actual={detail['actual']} expected={detail['expected']})"
                elif "error" in detail:
                    suffix = f" ({detail['error']})"
            lines.append(f"  - {check_id}{suffix}")
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="FX3 5.15 单变量构建硬门：除 initramfs /init payload 外，candidate 必须与 baseline 完全一致",
    )
    parser.add_argument("candidate_pos", nargs="?", help="candidate 包根目录或 candidate/ 目录")
    parser.add_argument("baseline_pos", nargs="?", help="baseline 包根目录或 candidate/ 目录")
    parser.add_argument("--candidate", help="candidate 包根目录或 candidate/ 目录")
    parser.add_argument("--baseline", help="baseline 包根目录或 candidate/ 目录")
    parser.add_argument("--baseline-evidence", help="显式 baseline evidence.json（无完整包时的兼容模式）")
    parser.add_argument("--expected-max-phandle", type=parse_int_auto, default=0x704,
                        help="candidate DTB 允许的最大 phandle（默认 0x704）")
    parser.add_argument("--expected-module-count", type=int, default=41,
                        help="期望模块数量（默认 41）")
    parser.add_argument("--expected-page-size", type=parse_int_auto,
                        help="可选：强制 boot image page size（例如 4096）")
    parser.add_argument("--allow-identical-init", action="store_true",
                        help="允许 init payload 未变化（默认要求单变量 init 确实变化）")
    parser.add_argument("--skip-boot-segment-check", action="store_true",
                        help="只检查 boot header v2，不校验 boot image 段哈希绑定")
    parser.add_argument("--json-output", help="把机器可读 JSON 额外写入该文件")
    parser.add_argument("--format", choices=("both", "human", "json"), default="both",
                        help="both: JSON 到 stdout、人类可读摘要到 stderr（默认）")
    args = parser.parse_args(argv)
    args.candidate = args.candidate or args.candidate_pos
    args.baseline = args.baseline or args.baseline_pos
    if not args.candidate:
        parser.error("缺少 candidate 包目录")
    if args.baseline_evidence and args.baseline:
        parser.error("--baseline 与 --baseline-evidence 只能选一个")
    if not args.baseline_evidence and not args.baseline:
        parser.error("缺少 baseline 包目录或 --baseline-evidence")
    return args


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    try:
        result = build_gate(args)
    except GateInputError as exc:
        print(f"构建硬门 ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"构建硬门 ERROR: 未处理异常: {exc}", file=sys.stderr)
        return 2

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
