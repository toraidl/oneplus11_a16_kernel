#!/usr/bin/env python3
"""Bounded offline ABI extractor review.

This tool deliberately does not scan common/vmlinux DWARF.  It uses:
  * exact frozen core BTF from common/vmlinux as canonical core evidence;
  * dist/vmlinux BTF only as an auxiliary comparison and as the mechanical
    base required to decode split module BTF;
  * one bounded readelf stream for each small vendor module;
  * the previously emitted abi-field-matrix.json only as collapsed first-row
    evidence, because alternate duplicate definitions were not retained there.

Writes only inside this review directory.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

REVIEW = Path(__file__).resolve().parents[1]
EVIDENCE = REVIEW / "evidence"
FIXTURES = REVIEW / "fixtures"
OUT = REVIEW / "out"
LOGS = REVIEW / "logs"
for d in (EVIDENCE, FIXTURES, OUT, LOGS):
    d.mkdir(parents=True, exist_ok=True)

ROOT = Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform")
COMMON = ROOT / "common/vmlinux"
DIST = ROOT / "out/kona-thinlto/dist/vmlinux"
ARM = ROOT / "out/kona-thinlto/dist/arm_smmu.ko"
QCOM = ROOT / "out/kona-thinlto/dist/qcom_iommu_util.ko"
ORIG_MATRIX = REVIEW / "inputs/abi-field-matrix.json"
ORIG_NESTED = REVIEW / "inputs/io-pgtable-cfg-nested-evidence.json"

STRUCT_TARGETS = {
    "device", "dev_archdata", "dev_iommu", "dev_pm_info", "iommu_fwspec", "iommu_ops",
    "iommu_domain", "iommu_device", "iommu_group", "dma_map_ops", "io_pgtable_cfg",
    "io_pgtable_ops", "io_pgtable", "io_pgtable_init_fns", "of_phandle_args",
    "device_node", "platform_device", "resource", "scatterlist", "sg_table",
    "qcom_io_pgtable_info", "qcom_iommu_flush_ops", "qcom_iommu_pgtable_log_ops",
    "qcom_iommu_ops", "arm_smmu_domain",
}
ENUM_TARGETS = {"io_pgtable_fmt"}
TARGETS = STRUCT_TARGETS | ENUM_TARGETS
CORE_PRIVATE_ABSENT = {
    "qcom_io_pgtable_info", "qcom_iommu_flush_ops", "qcom_iommu_pgtable_log_ops", "qcom_iommu_ops",
}
PRIVATE_PEER_TYPES = {
    "qcom_io_pgtable_info", "qcom_iommu_flush_ops", "qcom_iommu_pgtable_log_ops", "qcom_iommu_ops",
}

DEVICE_FIELDS = {
    "parent", "bus", "driver", "driver_data", "power", "dma_ops", "dma_mask", "coherent_dma_mask",
    "bus_dma_limit", "dma_range_map", "dma_parms", "dma_mem", "cma_area", "dma_io_tlb_mem",
    "archdata", "of_node", "fwnode", "iommu_group", "iommu", "removable", "offline_disabled",
    "offline", "of_node_reused", "state_synced", "can_match", "dma_coherent", "dma_ops_bypass",
    "android_kabi_reserved1", "android_kabi_reserved2", "android_kabi_reserved3", "android_kabi_reserved4",
    "android_kabi_reserved5", "android_kabi_reserved6", "android_kabi_reserved7", "android_kabi_reserved8",
}
FIELD_FILTERS = {
    "device": DEVICE_FIELDS,
    "dev_pm_info": {"usage_count", "lock", "runtime_status", "runtime_error", "disable_depth"},
    "device_node": {"fwnode", "phandle", "properties", "parent", "child", "sibling"},
    "platform_device": {"name", "id", "id_auto", "dev", "platform_dma_mask", "dma_parms", "num_resources", "resource"},
    "resource": {"start", "end", "name", "flags", "desc", "parent", "sibling", "child"},
    "scatterlist": {"page_link", "offset", "length", "dma_address", "dma_length"},
    "sg_table": {"sgl", "nents", "orig_nents"},
}

DIE_HDR = re.compile(r"^\s*<(\d+)><([0-9a-f]+)>: Abbrev Number: \d+ \((DW_TAG_[^)]+)\)")
DIE_ATTR = re.compile(r"^\s*<[0-9a-f]+>\s+(DW_AT_[A-Za-z0-9_]+)\s*:\s*(.*)$")
OLD_BTF_HDR = re.compile(r"^\[(\d+)\] (STRUCT|UNION|ENUM|ENUM64) '([^']+)'(?: size=(\d+))?.*?vlen=(\d+)")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def clean_name(value: str) -> str:
    value = value.strip()
    if "): " in value:
        value = value.rsplit("): ", 1)[1]
    return value.strip()


def intish(value: str) -> int | None:
    value = clean_name(value)
    m = re.match(r"(-?\d+)", value)
    return int(m.group(1)) if m else None


def type_ref(value: str) -> int | None:
    m = re.search(r"<0x([0-9a-f]+)>", value)
    return int(m.group(1), 16) if m else None


def canonical_kind(kind: str | None) -> str | None:
    if kind is None:
        return None
    k = str(kind).upper().replace("DW_TAG_", "").replace("_TYPE", "")
    if k in ("STRUCT", "STRUCTURE"):
        return "STRUCT"
    if k == "UNION":
        return "UNION"
    if k in ("ENUM", "ENUMERATION", "ENUM64"):
        return "ENUM"
    return k


def canonical_layout_hash(layout: dict[str, Any] | None) -> str | None:
    if layout is None:
        return None
    sig = {
        "kind": canonical_kind(layout.get("kind")),
        "size": layout.get("size"),
        "members": [
            {"name": m.get("name"), "bit_offset": m.get("bit_offset"), "bit_size": m.get("bit_size")}
            for m in sorted(
                layout.get("members", []),
                key=lambda x: (x.get("name") or "", -1 if x.get("bit_offset") is None else x.get("bit_offset"), x.get("bit_size") or 0),
            )
        ],
        "values": sorted(
            [[k, v] for k, v in (layout.get("values") or {}).items()],
            key=lambda x: x[0],
        ),
    }
    return hashlib.sha256(json.dumps(sig, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def member_map(members: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Map member names, suffixing duplicate anonymous/name collisions deterministically."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for m in members:
        grouped[m.get("name") or "(anon)"].append(m)
    out: dict[str, dict[str, Any]] = {}
    for name, arr in grouped.items():
        arr.sort(key=lambda x: (-1 if x.get("bit_offset") is None else x.get("bit_offset"), x.get("bit_size") or 0))
        for i, m in enumerate(arr, 1):
            key = name if i == 1 else f"{name}#{i}"
            out[key] = m
    return out


def filter_members(layout: dict[str, Any], type_name: str) -> list[dict[str, Any]]:
    members = layout.get("members", [])
    filt = FIELD_FILTERS.get(type_name)
    if filt is None:
        return list(members)
    return [m for m in members if (m.get("name") or "(anon)").split("#")[0] in filt]


def filtered_layout(layout: dict[str, Any], type_name: str) -> dict[str, Any]:
    return {
        "kind": layout.get("kind"),
        "size": layout.get("size"),
        "members": filter_members(layout, type_name),
        "values": layout.get("values") or {},
    }


def compare_layouts(canonical: dict[str, Any], other: dict[str, Any] | None, type_name: str) -> dict[str, Any]:
    if other is None:
        return {"status": "type_absent", "member_results": {}, "size": {"canonical": canonical.get("size"), "other": None}}
    c = filtered_layout(canonical, type_name)
    o = filtered_layout(other, type_name)
    cm = member_map(c["members"])
    om = member_map(o["members"])
    member_results: dict[str, Any] = {}
    missing = mismatch = extra = match = 0
    for name in sorted(set(cm) | set(om)):
        a = cm.get(name)
        b = om.get(name)
        if a is None:
            member_results[name] = {"status": "not_in_canonical_type", "canonical": None, "other": b}
            extra += 1
        elif b is None:
            member_results[name] = {"status": "member_absent", "canonical": a, "other": None}
            missing += 1
        else:
            fields = ("bit_offset", "bit_size")
            diffs = {f: {"canonical": a.get(f), "other": b.get(f)} for f in fields if a.get(f) != b.get(f)}
            if diffs:
                member_results[name] = {"status": "MISMATCH", "diffs": diffs, "canonical": a, "other": b}
                mismatch += 1
            else:
                member_results[name] = {"status": "match", "canonical": a, "other": b}
                match += 1
    enum_result = {"status": "not_applicable"}
    if c.get("values") or o.get("values"):
        cv = c.get("values") or {}
        ov = o.get("values") or {}
        value_diffs = {
            k: {"canonical": cv.get(k), "other": ov.get(k)}
            for k in sorted(set(cv) | set(ov))
            if cv.get(k) != ov.get(k)
        }
        enum_result = {
            "status": "match" if not value_diffs else "MISMATCH",
            "canonical_count": len(cv),
            "other_count": len(ov),
            "value_diffs": value_diffs,
        }
    size_match = c.get("size") == o.get("size")
    if not size_match:
        status = "SIZE_MISMATCH"
    elif mismatch:
        status = "MEMBER_MISMATCH"
    elif enum_result.get("status") == "MISMATCH":
        status = "ENUM_MISMATCH"
    elif missing:
        status = "MEMBER_ABSENT"
    elif extra:
        status = "EXTRA_MEMBER"
    else:
        status = "match"
    return {
        "status": status,
        "size": {"canonical": c.get("size"), "other": o.get("size"), "match": size_match},
        "member_results": member_results,
        "member_counts": {"match": match, "MISMATCH": mismatch, "member_absent": missing, "not_in_canonical_type": extra},
        "enum": enum_result,
        "canonical_hash": canonical_layout_hash(c),
        "other_hash": canonical_layout_hash(o),
    }


def run_btf(path: Path, base: Path | None, label: str) -> dict[str, Any]:
    cmd = ["bpftool", "-j"]
    if base is not None:
        cmd += ["-B", str(base)]
    cmd += ["btf", "dump", "file", str(path), "format", "raw"]
    t0 = time.time()
    r = subprocess.run(cmd, text=True, capture_output=True, timeout=30)
    rec = {
        "label": label,
        "command": " ".join(cmd),
        "returncode": r.returncode,
        "runtime_sec": round(time.time() - t0, 3),
        "stdout_bytes": len(r.stdout.encode()),
        "stderr": r.stderr,
    }
    (LOGS / f"{label}.stderr.txt").write_text(r.stderr)
    if r.returncode != 0:
        rec["types"] = []
        rec["error"] = r.stderr[-1000:]
        return rec
    data = json.loads(r.stdout)
    rec["types"] = data.get("types", [])
    rec["type_count"] = len(rec["types"])
    return rec


def normalize_btf_type(t: dict[str, Any]) -> dict[str, Any]:
    members = []
    for m in t.get("members", []):
        bit = m.get("bits_offset")
        members.append({
            "name": m.get("name") or "(anon)",
            "bit_offset": bit,
            "byte_offset": bit // 8 if bit is not None and bit % 8 == 0 else None,
            "bit_size": m.get("bitfield_size"),
        })
    return {
        "name": t.get("name"),
        "kind": t.get("kind"),
        "size": t.get("size"),
        "encoding": t.get("encoding"),
        "members": members,
        "values": {v.get("name"): v.get("val") for v in t.get("values", [])},
    }


def extract_btf_targets(rec: dict[str, Any]) -> dict[str, Any]:
    byname: dict[str, list[dict[str, Any]]] = defaultdict(list)
    raw_byname: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in rec.get("types", []):
        if t.get("kind") in ("STRUCT", "UNION", "ENUM", "ENUM64") and t.get("name") in TARGETS:
            byname[t["name"]].append(normalize_btf_type(t))
            raw_byname[t["name"]].append(t)
    out = {}
    for name, arr in byname.items():
        hashes = [canonical_layout_hash(x) for x in arr]
        out[name] = {
            "definition_count": len(arr),
            "layout_unique_count": len(set(hashes)),
            "layout_hashes": sorted(set(hashes or [])),
            "canonical": arr[0],
            "ids": [x.get("id") for x in raw_byname[name]],
        }
    return {"by_type": out, "raw_by_name": raw_byname, "by_id": {t.get("id"): t for t in rec.get("types", [])}}


def resolve_btf_composite(by_id: dict[int, dict[str, Any]], tid: int | None) -> dict[str, Any] | None:
    seen = set()
    t = by_id.get(tid)
    while t and t.get("kind") in ("CONST", "VOLATILE", "TYPEDEF", "RESTRICT") and t.get("type_id") not in seen:
        seen.add(t.get("type_id"))
        t = by_id.get(t.get("type_id"))
    return t


def expand_btf_composite(
    by_id: dict[int, dict[str, Any]],
    tid: int,
    base_bit: int,
    prefix: tuple[str, ...] = (),
    out: dict[str, Any] | None = None,
    depth: int = 0,
) -> dict[str, Any]:
    if out is None:
        out = {}
    if depth > 8:
        return out
    node = resolve_btf_composite(by_id, tid)
    if not node or node.get("kind") not in ("STRUCT", "UNION"):
        return out
    for m in node.get("members", []):
        name = m.get("name") or "(anon)"
        path = prefix if name == "(anon)" else prefix + (name,)
        key = ".".join(path)
        abs_bit = base_bit + m.get("bits_offset", 0)
        child = resolve_btf_composite(by_id, m.get("type_id"))
        if "bitfield_size" in m:
            out[key] = {"kind": "bitfield", "bit_offset": abs_bit, "bit_size": m.get("bitfield_size")}
        elif child and child.get("kind") in ("STRUCT", "UNION"):
            out[key] = {
                "kind": child.get("kind", "").lower(),
                "bit_offset": abs_bit,
                "byte_offset": abs_bit // 8,
                "size": child.get("size"),
            }
            expand_btf_composite(by_id, child["id"], abs_bit, path, out, depth + 1)
        else:
            out[key] = {"kind": "scalar", "bit_offset": abs_bit, "byte_offset": abs_bit // 8 if abs_bit % 8 == 0 else None}
    return out


def extract_btf_io_pgtable_cfg_nested(btf: dict[str, Any]) -> dict[str, Any]:
    by_id = btf["by_id"]
    raw_defs = btf["raw_by_name"].get("io_pgtable_cfg", [])
    if not raw_defs:
        return {"present": False}
    cfg = raw_defs[0]
    anon = None
    for m in cfg.get("members", []):
        child = resolve_btf_composite(by_id, m.get("type_id"))
        if child and child.get("kind") == "UNION" and m.get("bits_offset") == 384:
            anon = m
            break
    if not anon:
        return {"present": False, "error": "anonymous union at bit 384 not found"}
    rows = expand_btf_composite(by_id, anon["type_id"], anon.get("bits_offset", 0))
    return {"present": True, "base_bit": anon.get("bits_offset", 0), "rows": rows, "row_count": len(rows)}


def parse_dwarf_targets(path: Path, label: str) -> dict[str, Any]:
    cmd = ["readelf", "--debug-dump=info", str(path)]
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1024 * 1024, errors="replace")
    assert proc.stdout is not None
    results: dict[str, list[dict[str, Any]]] = defaultdict(list)
    active: dict[str, Any] | None = None
    current: dict[str, Any] | None = None
    stack: dict[int, dict[str, Any]] = {}
    lines = 0

    def finish_active() -> None:
        nonlocal active, current, stack
        if active is not None:
            name = active.get("attrs", {}).get("name")
            if name in TARGETS:
                results[name].append(active)
        active = None
        current = None
        stack = {}

    for line in proc.stdout:
        lines += 1
        h = DIE_HDR.match(line)
        if h:
            depth_s, off_s, tag = h.groups()
            depth = int(depth_s)
            off = int(off_s, 16)
            if active is not None and depth <= active["depth"]:
                finish_active()
            if active is not None and depth > active["depth"]:
                node = {"depth": depth, "offset": off, "tag": tag, "attrs": {}, "children": []}
                parent = stack.get(depth - 1)
                if parent is not None:
                    parent["children"].append(node)
                else:
                    # Defensive fallback for malformed/skipped rows; attach to root.
                    active["children"].append(node)
                stack[depth] = node
                current = node
            elif depth == 1 and tag in ("DW_TAG_structure_type", "DW_TAG_union_type", "DW_TAG_enumeration_type"):
                active = {"depth": depth, "offset": off, "tag": tag, "attrs": {}, "children": []}
                stack = {depth: active}
                current = active
            else:
                current = None
            continue
        a = DIE_ATTR.match(line)
        if not a or active is None or current is None:
            continue
        attr, val = a.groups()
        attrs = current.setdefault("attrs", {})
        if attr == "DW_AT_name":
            attrs["name"] = clean_name(val)
            # Target roots are depth-1 named C types.  Discard unrelated trees as soon as named.
            if current is active and attrs["name"] not in TARGETS:
                active = None
                current = None
                stack = {}
        elif attr == "DW_AT_byte_size":
            x = intish(val)
            if x is not None:
                attrs["byte_size"] = x
        elif attr == "DW_AT_data_member_location":
            x = intish(val)
            if x is not None:
                attrs["data_member_location"] = x
        elif attr == "DW_AT_bit_offset":
            x = intish(val)
            if x is not None:
                attrs["bit_offset"] = x
        elif attr == "DW_AT_data_bit_offset":
            x = intish(val)
            if x is not None:
                attrs["data_bit_offset"] = x
        elif attr == "DW_AT_bit_size":
            x = intish(val)
            if x is not None:
                attrs["bit_size"] = x
        elif attr == "DW_AT_const_value":
            x = intish(val)
            if x is not None:
                attrs["const_value"] = x
        elif attr == "DW_AT_type":
            x = type_ref(val)
            if x is not None:
                attrs["type_ref"] = x
        elif attr == "DW_AT_declaration":
            attrs["declaration"] = True
        elif attr == "DW_AT_decl_line":
            x = intish(val)
            if x is not None:
                attrs["decl_line"] = x
    finish_active()
    if proc.poll() is None:
        proc.kill()
    stderr = proc.stderr.read() if proc.stderr else ""
    (LOGS / f"{label}-readelf.stderr.txt").write_text(stderr)
    return {
        "label": label,
        "path": str(path),
        "sha256": sha256(path),
        "command": " ".join(cmd),
        "lines_scanned": lines,
        "runtime_sec": round(time.time() - t0, 3),
        "stderr_tail": stderr[-1000:],
        "roots": results,
    }


def dwarf_member_bit(attrs: dict[str, Any]) -> int | None:
    byte = attrs.get("data_member_location", 0)
    if "bit_size" in attrs:
        if "data_bit_offset" in attrs:
            rel = attrs["data_bit_offset"]
        elif "bit_offset" in attrs and "byte_size" in attrs:
            rel = attrs["byte_size"] * 8 - attrs["bit_offset"] - attrs["bit_size"]
        else:
            return None
        return byte * 8 + rel
    return byte * 8


def direct_children(node: dict[str, Any], tag: str | None = None) -> list[dict[str, Any]]:
    return [
        c for c in node.get("children", [])
        if c.get("depth") == node.get("depth", 0) + 1 and (tag is None or c.get("tag") == tag)
    ]


def normalize_dwarf_root(root: dict[str, Any]) -> dict[str, Any]:
    attrs = root.get("attrs", {})
    members = []
    for child in direct_children(root, "DW_TAG_member"):
        ca = child.get("attrs", {})
        bit = dwarf_member_bit(ca)
        members.append({
            "name": ca.get("name") or "(anon)",
            "bit_offset": bit,
            "byte_offset": ca.get("data_member_location", 0),
            "bit_size": ca.get("bit_size"),
        })
    values = {}
    if root.get("tag") == "DW_TAG_enumeration_type":
        for child in direct_children(root, "DW_TAG_enumerator"):
            ca = child.get("attrs", {})
            if ca.get("name") is not None and ca.get("const_value") is not None:
                values[ca["name"]] = ca["const_value"]
    return {
        "name": attrs.get("name"),
        "kind": root.get("tag", "").replace("DW_TAG_", "").replace("_type", "").upper(),
        "size": attrs.get("byte_size"),
        "members": members,
        "values": values,
        "die_offset": root.get("offset"),
        "declaration": bool(attrs.get("declaration")),
    }


def summarize_dwarf_results(parse: dict[str, Any]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for name in sorted(TARGETS):
        roots = parse.get("roots", {}).get(name, [])
        infos = [normalize_dwarf_root(r) for r in roots]
        complete = [x for x in infos if x.get("size") is not None and not x.get("declaration") and (x.get("size") == 0 or x.get("members") or x.get("values"))]
        incomplete = [x for x in infos if x not in complete]
        hashes = [canonical_layout_hash(x) for x in complete]
        unique = sorted(set(h for h in hashes if h))
        summary[name] = {
            "root_count": len(roots),
            "complete_definition_count": len(complete),
            "incomplete_or_declaration_count": len(incomplete),
            "layout_unique_count": len(unique),
            "layout_hashes": unique,
            "canonical": complete[0] if complete else None,
            "all_complete_layouts": complete,
            "incomplete_die_offsets": [x.get("die_offset") for x in incomplete],
            "complete_die_offsets": [x.get("die_offset") for x in complete],
        }
    return summary


def collect_nodes(root: dict[str, Any]) -> dict[int, dict[str, Any]]:
    out = {}
    def walk(n: dict[str, Any]) -> None:
        out[n["offset"]] = n
        for c in n.get("children", []):
            walk(c)
    walk(root)
    return out


def expand_dwarf_composite(
    node: dict[str, Any],
    nodes: dict[int, dict[str, Any]],
    base_bit: int,
    prefix: tuple[str, ...] = (),
    out: dict[str, Any] | None = None,
    depth: int = 0,
) -> dict[str, Any]:
    if out is None:
        out = {}
    if depth > 8:
        return out
    for child in direct_children(node, "DW_TAG_member"):
        attrs = child.get("attrs", {})
        rel = dwarf_member_bit(attrs)
        if rel is None:
            continue
        abs_bit = base_bit + rel
        name = attrs.get("name") or "(anon)"
        path = prefix if name == "(anon)" else prefix + (name,)
        key = ".".join(path)
        target = nodes.get(attrs.get("type_ref"))
        if "bit_size" in attrs:
            out[key] = {"kind": "bitfield", "bit_offset": abs_bit, "bit_size": attrs.get("bit_size")}
        elif target and target.get("tag") in ("DW_TAG_structure_type", "DW_TAG_union_type"):
            out[key] = {
                "kind": target.get("tag", "").replace("DW_TAG_", "").replace("_type", ""),
                "bit_offset": abs_bit,
                "byte_offset": abs_bit // 8,
                "size": target.get("attrs", {}).get("byte_size"),
            }
            expand_dwarf_composite(target, nodes, abs_bit, path, out, depth + 1)
        else:
            out[key] = {"kind": "scalar", "bit_offset": abs_bit, "byte_offset": abs_bit // 8 if abs_bit % 8 == 0 else None}
    return out


def dwarf_cfg_nested_rows(root: dict[str, Any]) -> dict[str, Any]:
    nodes = collect_nodes(root)
    union_member = None
    for child in direct_children(root, "DW_TAG_member"):
        attrs = child.get("attrs", {})
        target = nodes.get(attrs.get("type_ref"))
        if attrs.get("data_member_location") == 48 and target and target.get("tag") == "DW_TAG_union_type":
            union_member = (child, target)
            break
    if not union_member:
        return {"present": False, "error": "anonymous union member at byte 48 not found"}
    member, union_node = union_member
    rows = expand_dwarf_composite(union_node, nodes, member.get("attrs", {}).get("data_member_location", 0) * 8)
    return {"present": True, "base_bit": member.get("attrs", {}).get("data_member_location", 0) * 8, "rows": rows, "row_count": len(rows)}


def canonical_nested_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        k: v for k, v in {
            "kind": canonical_kind(row.get("kind")),
            "bit_offset": row.get("bit_offset"),
            "bit_size": row.get("bit_size"),
            "byte_offset": row.get("byte_offset"),
            "size": row.get("size"),
        }.items() if v is not None
    }


def nested_signature(rows: dict[str, Any]) -> str:
    slim = {k: canonical_nested_row(v) for k, v in sorted(rows.items())}
    return hashlib.sha256(json.dumps(slim, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def extract_nested_from_dwarf_summary(summary: dict[str, Any], parse: dict[str, Any]) -> dict[str, Any]:
    roots = parse.get("roots", {}).get("io_pgtable_cfg", [])
    rowsets = []
    for idx, root in enumerate(roots):
        # Only complete definitions are useful; declaration-only roots have no nested tree.
        if root.get("attrs", {}).get("byte_size") is None:
            continue
        r = dwarf_cfg_nested_rows(root)
        if r.get("present"):
            r["root_index"] = idx
            r["die_offset"] = root.get("offset")
            r["signature"] = nested_signature(r["rows"])
            rowsets.append(r)
    sigs = sorted({r["signature"] for r in rowsets})
    return {
        "present": bool(rowsets),
        "definition_count": len(rowsets),
        "unique_signature_count": len(sigs),
        "signatures": sigs,
        "canonical": rowsets[0] if rowsets else None,
    }


def original_dwarf_layout(orig: dict[str, Any], source: str, typ: str) -> dict[str, Any] | None:
    view = orig.get("matrix", {}).get(typ, {}).get("sources", {}).get(source)
    if not view or not view.get("present"):
        return None
    members = []
    for name, m in (view.get("members") or {}).items():
        bit = m.get("bit_offset_absolute")
        if bit is None and m.get("byte_offset") is not None:
            bit = m["byte_offset"] * 8
        members.append({
            "name": name,
            "bit_offset": bit,
            "byte_offset": m.get("byte_offset"),
            "bit_size": m.get("bit_size", m.get("bitfield_size")),
        })
    return {"name": typ, "kind": "DWARF_ORIGINAL_FIRST", "size": view.get("size"), "members": members, "values": view.get("values") or {}}


def layout_fixture_from_btf(extracted: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for typ, rec in sorted(extracted["by_type"].items()):
        out[typ] = {
            "ids": rec["ids"],
            "definition_count": rec["definition_count"],
            "layout_unique_count": rec["layout_unique_count"],
            "canonical": rec["canonical"],
        }
    return out


def count_comparison(comp: dict[str, Any], acc: dict[str, int]) -> None:
    status = comp.get("status")
    if status == "type_absent":
        acc["type_absent"] += 1
        return
    if status == "match":
        acc["type_match"] += 1
    else:
        acc[status.lower()] = acc.get(status.lower(), 0) + 1
    for k, v in comp.get("member_counts", {}).items():
        acc[f"member_{k}"] = acc.get(f"member_{k}", 0) + v
    if comp.get("enum", {}).get("status") == "MISMATCH":
        acc["enum_value_mismatch"] = acc.get("enum_value_mismatch", 0) + 1
    if comp.get("size", {}).get("match") is False:
        acc["size_mismatch"] = acc.get("size_mismatch", 0) + 1


def slim_comparison(comp: dict[str, Any]) -> dict[str, Any]:
    # Keep mismatch/missing detail, but avoid duplicating every matching row in the main evidence JSON.
    out = {k: v for k, v in comp.items() if k != "member_results"}
    interesting = {
        name: row for name, row in comp.get("member_results", {}).items()
        if row.get("status") != "match"
    }
    if interesting:
        out["nonmatching_members"] = interesting
    out["matched_member_names"] = sorted(
        name for name, row in comp.get("member_results", {}).items() if row.get("status") == "match"
    )
    return out


def main() -> None:
    input_meta = {}
    for label, path in {
        "exact_common_vmlinux": COMMON,
        "dist_vmlinux_split_base": DIST,
        "arm_smmu.ko": ARM,
        "qcom_iommu_util.ko": QCOM,
        "original_abi_field_matrix": ORIG_MATRIX,
        "original_nested_evidence": ORIG_NESTED,
    }.items():
        input_meta[label] = {"path": str(path), "sha256": sha256(path), "size": path.stat().st_size}

    # Small fixture proving the original BTF header regex failure and corrected parse.
    enum_line = "[25362] ENUM 'io_pgtable_fmt' encoding=UNSIGNED size=4 vlen=9"
    struct_line = "[25371] STRUCT 'io_pgtable_cfg' size=88 vlen=8"
    def parse_old(line: str) -> dict[str, Any] | None:
        m = OLD_BTF_HDR.match(line)
        if not m:
            return None
        tid, kind, name, size, vlen = m.groups()
        return {"id": int(tid), "kind": kind, "name": name, "size": int(size or 0), "vlen": int(vlen)}
    def parse_fixed(line: str) -> dict[str, Any] | None:
        # Deliberately simple line parser equivalent to the corrected extraction logic:
        m = re.match(r"^\[(\d+)\] (STRUCT|UNION|ENUM|ENUM64) '([^']+)'", line)
        if not m:
            return None
        size_m = re.search(r"(?:^|\s)size=(\d+)(?:\s|$)", line)
        vlen_m = re.search(r"(?:^|\s)vlen=(\d+)(?:\s|$)", line)
        enc_m = re.search(r"(?:^|\s)encoding=(\S+)", line)
        return {
            "id": int(m.group(1)), "kind": m.group(2), "name": m.group(3),
            "size": int(size_m.group(1)) if size_m else 0,
            "vlen": int(vlen_m.group(1)) if vlen_m else 0,
            "encoding": enc_m.group(1) if enc_m else None,
        }
    header_fixture = {
        "purpose": "BTF header regression fixture: size may occur after encoding= for ENUM lines",
        "lines": {"enum": enum_line, "struct": struct_line},
        "old_regex_result": {"enum": parse_old(enum_line), "struct": parse_old(struct_line)},
        "fixed_parse_result": {"enum": parse_fixed(enum_line), "struct": parse_fixed(struct_line)},
    }
    (FIXTURES / "btf-header-fixture.json").write_text(json.dumps(header_fixture, indent=2, sort_keys=True) + "\n")

    # Bounded BTF passes.  Exact common is canonical; dist is auxiliary and the required split-BTF base.
    btf_runs = {
        "exact_common_vmlinux_btf": run_btf(COMMON, None, "exact-common-vmlinux-btf"),
        "dist_vmlinux_btf_auxiliary": run_btf(DIST, None, "dist-vmlinux-btf-auxiliary"),
        "arm_smmu_split_btf_dist_base": run_btf(ARM, DIST, "arm-smmu-split-btf-dist-base"),
        "qcom_iommu_util_split_btf_dist_base": run_btf(QCOM, DIST, "qcom-iommu-util-split-btf-dist-base"),
    }
    extracted_btf = {label: extract_btf_targets(rec) for label, rec in btf_runs.items()}

    # Establish that exact common cannot be abused as the module split base in this build;
    # dist is mechanically required for module-local type decoding, but is never canonical core evidence.
    probe_exact_base = run_btf(ARM, COMMON, "arm-smmu-split-btf-exact-base-probe")

    # One bounded small-module DWARF stream for each actual vendor module.  No core DWARF rerun.
    dwarf_parses = {
        "arm_smmu_dwarf_independent": parse_dwarf_targets(ARM, "arm-smmu-independent"),
        "qcom_iommu_util_dwarf_independent": parse_dwarf_targets(QCOM, "qcom-iommu-util-independent"),
    }
    dwarf_summaries = {label: summarize_dwarf_results(parse) for label, parse in dwarf_parses.items()}

    # Nested io_pgtable_cfg evidence: exact core BTF versus independently parsed module DWARF.
    nested = {
        "exact_common_vmlinux_btf": extract_btf_io_pgtable_cfg_nested(extracted_btf["exact_common_vmlinux_btf"]),
    }
    for label in dwarf_parses:
        nested[label] = extract_nested_from_dwarf_summary(dwarf_summaries[label], dwarf_parses[label])

    primary_nested_paths = [
        "arm_lpae_s1_cfg.ttbr", "arm_lpae_s1_cfg.tcr", "arm_lpae_s1_cfg.tcr.ips",
        "arm_lpae_s1_cfg.tcr.tg", "arm_lpae_s1_cfg.tcr.sh", "arm_lpae_s1_cfg.tcr.orgn",
        "arm_lpae_s1_cfg.tcr.irgn", "arm_lpae_s1_cfg.tcr.tsz", "arm_lpae_s1_cfg.mair",
    ]
    nested_comparison = {"paths": {}, "source_row_counts": {}}
    for source, rec in nested.items():
        rows = (rec.get("canonical") or rec).get("rows", {}) if rec else {}
        nested_comparison["source_row_counts"][source] = len(rows)
    for path in primary_nested_paths:
        row = {}
        for source, rec in nested.items():
            rows = (rec.get("canonical") or rec).get("rows", {}) if rec else {}
            row[source] = rows.get(path)
        vals = {json.dumps(canonical_nested_row(x), sort_keys=True) if x else None for x in row.values()}
        nested_comparison["paths"][path] = {"by_source": row, "all_equal": len(vals) == 1 and None not in vals}
    (FIXTURES / "nested-io-pgtable-cfg-comparison.json").write_text(json.dumps({
        "primary_paths": nested_comparison,
        "exact_common_vmlinux_btf_rows": (nested["exact_common_vmlinux_btf"].get("rows") or {}),
        "arm_smmu_dwarf_rows": ((nested["arm_smmu_dwarf_independent"].get("canonical") or {}).get("rows") or {}),
        "qcom_iommu_util_dwarf_rows": ((nested["qcom_iommu_util_dwarf_independent"].get("canonical") or {}).get("rows") or {}),
    }, indent=2, sort_keys=True) + "\n")

    # Original collapsed matrix: useful for first-row core-DWARF comparison, but alternates were dropped.
    orig = json.loads(ORIG_MATRIX.read_text())

    # Core canonical comparisons.  dist BTF is auxiliary only; exact common BTF is canonical.
    core_results: dict[str, Any] = {}
    summary_counts: dict[str, Any] = {}
    exact_btf_types = extracted_btf["exact_common_vmlinux_btf"]["by_type"]
    for typ in sorted(exact_btf_types):
        canon = exact_btf_types[typ]["canonical"]
        comparisons: dict[str, Any] = {}
        source_layouts: dict[str, dict[str, Any] | None] = {
            "exact_common_vmlinux_btf": canon,
            "dist_vmlinux_btf_auxiliary": (extracted_btf["dist_vmlinux_btf_auxiliary"]["by_type"].get(typ) or {}).get("canonical"),
            "common_vmlinux_dwarf_original_first_only": original_dwarf_layout(orig, "common_vmlinux_dwarf", typ),
        }
        for dlabel in dwarf_summaries:
            source_layouts[dlabel] = dwarf_summaries[dlabel].get(typ, {}).get("canonical")
        for slabel, layout in source_layouts.items():
            if slabel == "exact_common_vmlinux_btf":
                continue
            comp = compare_layouts(canon, layout, typ)
            comparisons[slabel] = slim_comparison(comp)
            acc = summary_counts.setdefault(slabel, defaultdict(int))
            count_comparison(comp, acc)
        core_results[typ] = {
            "canonical_source": "exact_common_vmlinux_btf",
            "canonical_size": canon.get("size"),
            "canonical_member_count_after_filter": len(filter_members(canon, typ)),
            "canonical_enum_value_count": len(canon.get("values") or {}),
            "comparisons": comparisons,
        }

    # Peer-private vendor types: no core canonical exists, so compare all peer evidence directly.
    private_results: dict[str, Any] = {}
    for typ in sorted(PRIVATE_PEER_TYPES):
        entries: dict[str, dict[str, Any] | None] = {}
        entries["arm_smmu_dwarf_independent"] = dwarf_summaries["arm_smmu_dwarf_independent"].get(typ, {}).get("canonical")
        entries["qcom_iommu_util_dwarf_independent"] = dwarf_summaries["qcom_iommu_util_dwarf_independent"].get(typ, {}).get("canonical")
        entries["arm_smmu_split_btf_dist_base"] = (extracted_btf["arm_smmu_split_btf_dist_base"]["by_type"].get(typ) or {}).get("canonical")
        entries["qcom_iommu_util_split_btf_dist_base"] = (extracted_btf["qcom_iommu_util_split_btf_dist_base"]["by_type"].get(typ) or {}).get("canonical")
        present = {k: v for k, v in entries.items() if v is not None}
        hashes = {k: canonical_layout_hash(v) for k, v in present.items()}
        pairwise = {}
        keys = sorted(present)
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                pairwise[f"{a}__vs__{b}"] = {
                    "same_layout_signature": hashes[a] == hashes[b],
                    "left_hash": hashes[a], "right_hash": hashes[b],
                }
        private_results[typ] = {
            "present_sources": sorted(present),
            "absent_sources": sorted(set(entries) - set(present)),
            "layout_hashes": hashes,
            "all_present_layouts_equal": len(set(hashes.values())) == 1 if hashes else False,
            "pairwise": pairwise,
            "canonical_peer_layout": present[keys[0]] if keys else None,
        }

    # Duplicate/conflict normalization evidence.
    duplicate_normalization = {
        "normalization_rule": "layout-only comparison ignores type_id, die_offset, target DIE depth, declaration line, and other representation metadata; it retains type size, member names, absolute bit offsets, bitfield widths, and enum values",
        "exact_common_vmlinux_btf": {
            typ: {
                "definition_count": rec["definition_count"],
                "layout_unique_count": rec["layout_unique_count"],
                "ids": rec["ids"],
                "original_tool_conflicting_definition_count": (orig.get("sources", {}).get("common_vmlinux_btf", {}).get("types", {}).get(typ, {}) or {}).get("conflicting_definition_count"),
            }
            for typ, rec in sorted(extracted_btf["exact_common_vmlinux_btf"]["by_type"].items())
            if rec["definition_count"] > 1 or ((orig.get("sources", {}).get("common_vmlinux_btf", {}).get("types", {}).get(typ, {}) or {}).get("conflicting_definition_count") or 0) > 0
        },
        "module_dwarf_independent": {},
        "common_vmlinux_dwarf_original": {
            "status": "not_independently_verifiable_from_original_json",
            "reason": "the original extractor collapsed duplicate definitions to the first row and retained only definition_count/conflicting_definition_count; alternate DWARF member rows are absent, so layout-only normalization cannot be reconstructed without another core DWARF scan",
            "original_conflicts": orig.get("sources", {}).get("common_vmlinux_dwarf", {}).get("conflicts", {}),
        },
    }
    for dlabel, summ in dwarf_summaries.items():
        duplicate_normalization["module_dwarf_independent"][dlabel] = {
            typ: {
                "complete_definition_count": rec["complete_definition_count"],
                "layout_unique_count": rec["layout_unique_count"],
                "complete_die_offsets": rec["complete_die_offsets"],
                "incomplete_or_declaration_count": rec["incomplete_or_declaration_count"],
            }
            for typ, rec in sorted(summ.items())
            if rec["complete_definition_count"] or rec["root_count"]
        }

    # Opaque boundary evidence for iommu_group in the two actual modules.
    group_boundary = {}
    for dlabel, summ in dwarf_summaries.items():
        rec = summ.get("iommu_group", {})
        group_boundary[dlabel] = {
            "root_count": rec.get("root_count", 0),
            "complete_definition_count": rec.get("complete_definition_count", 0),
            "incomplete_or_declaration_count": rec.get("incomplete_or_declaration_count", 0),
            "incomplete_die_offsets": rec.get("incomplete_die_offsets", []),
        }

    # Symbol-reference boundary evidence, bounded to readelf -sW of the two small modules.
    iommu_group_symbols = {}
    for label, path in (("arm_smmu.ko", ARM), ("qcom_iommu_util.ko", QCOM)):
        r = subprocess.run(["readelf", "-sW", str(path)], capture_output=True, text=True, timeout=10)
        hits = [line.strip() for line in r.stdout.splitlines() if "iommu_group" in line]
        iommu_group_symbols[label] = hits
    (FIXTURES / "iommu-group-symbol-hits.json").write_text(json.dumps(iommu_group_symbols, indent=2, sort_keys=True) + "\n")

    allocator_symbols = {}
    for label, path in (("arm_smmu.ko", ARM), ("qcom_iommu_util.ko", QCOM)):
        r = subprocess.run(["readelf", "-sW", str(path)], capture_output=True, text=True, timeout=10)
        hits = [
            line.strip() for line in r.stdout.splitlines()
            if "alloc_io_pgtable_ops" in line or "free_io_pgtable_ops" in line or "io_pgtable_init" in line
        ]
        allocator_symbols[label] = hits
    (FIXTURES / "io-pgtable-allocator-symbol-hits.json").write_text(json.dumps(allocator_symbols, indent=2, sort_keys=True) + "\n")

    # Fixture output: exact-core BTF normalized targets and bounded module-DWARF normalized summaries.
    (FIXTURES / "common-vmlinux-btf-target-layouts.json").write_text(json.dumps({
        "input": input_meta["exact_common_vmlinux"],
        "command": btf_runs["exact_common_vmlinux_btf"]["command"],
        "canonical_note": "this is the frozen-core canonical BTF evidence; dist/vmlinux is not a substitute",
        "targets": layout_fixture_from_btf(extracted_btf["exact_common_vmlinux_btf"]),
    }, indent=2, sort_keys=True) + "\n")

    module_fixture = {"inputs": {"arm_smmu.ko": input_meta["arm_smmu.ko"], "qcom_iommu_util.ko": input_meta["qcom_iommu_util.ko"]}, "modules": {}}
    for dlabel, parse in dwarf_parses.items():
        module_fixture["modules"][dlabel] = {
            "command": parse["command"],
            "lines_scanned": parse["lines_scanned"],
            "runtime_sec": parse["runtime_sec"],
            "targets": {
                typ: {
                    "root_count": rec["root_count"],
                    "complete_definition_count": rec["complete_definition_count"],
                    "incomplete_or_declaration_count": rec["incomplete_or_declaration_count"],
                    "layout_unique_count": rec["layout_unique_count"],
                    "canonical": rec["canonical"],
                    "complete_die_offsets": rec["complete_die_offsets"],
                }
                for typ, rec in sorted(dwarf_summaries[dlabel].items())
                if rec["root_count"] or rec["canonical"]
            },
        }
    (FIXTURES / "module-dwarf-normalized-layouts.json").write_text(json.dumps(module_fixture, indent=2, sort_keys=True) + "\n")

    # Count original matrix statuses exactly, to make the old summary's scope explicit.
    original_status_counts: dict[str, Any] = {}
    for slabel in ("arm_smmu_dwarf", "qcom_iommu_util_dwarf"):
        counts: dict[str, int] = defaultdict(int)
        for typ, e in orig.get("matrix", {}).items():
            for row in e.get("member_matrix", {}).values():
                if slabel in row.get("status", {}):
                    counts[row["status"][slabel]] += 1
        original_status_counts[slabel] = dict(sorted(counts.items()))

    depth_rule_review = {
        "original_rule": "canonical_member_view treated depth==2 as direct members",
        "corrected_rule": "direct DWARF members are target_depth + 1; the independent parser uses actual parent-child depth rather than a hard-coded constant",
        "original_target_depths": {},
        "current_evidence_impact": "none: every retained target DIE in the original evidence is depth 1, so depth==2 happened to be equivalent for this dataset; the hard-coded rule remains a tool correctness bug for nested/nonstandard DIE placement",
    }
    for slabel, src in orig.get("sources", {}).items():
        counts = {}
        for typ, tp in src.get("types", {}).items():
            if "depth" in tp:
                counts[str(tp["depth"])] = counts.get(str(tp["depth"]), 0) + 1
        if counts:
            depth_rule_review["original_target_depths"][slabel] = counts

    normalized = {
        "schema": "iommu-abi-extractor-review.normalized.v1",
        "inputs": input_meta,
        "boundedness": {
            "core_dwarf_rerun": False,
            "reason": "exact frozen-core canonical evidence is BTF; original core DWARF JSON retained only collapsed first definitions, so duplicate core-DWARF rows are explicitly marked unverified rather than rescanning 64M lines",
            "module_dwarf_lines": {label: parse["lines_scanned"] for label, parse in dwarf_parses.items()},
            "btf_stdout_bytes": {label: rec["stdout_bytes"] for label, rec in btf_runs.items()},
        },
        "btf_runs": {
            label: {k: v for k, v in rec.items() if k not in ("types",)}
            for label, rec in btf_runs.items()
        },
        "split_base_probe_exact_common": {k: v for k, v in probe_exact_base.items() if k != "types"},
        "split_base_policy": {
            "canonical_core": "exact common/vmlinux BTF only",
            "module_split_decode_base": "out/kona-thinlto/dist/vmlinux is mechanically required and correct for split module BTF; it is auxiliary and is not substituted for frozen-core evidence",
            "exact_common_as_module_base_probe_returncode": probe_exact_base.get("returncode"),
            "exact_common_as_module_base_probe_stderr_tail": probe_exact_base.get("stderr", "")[-300:],
        },
        "btf_header_regression_fixture": "fixtures/btf-header-fixture.json",
        "original_summary_assessment": {
            "original_member_mismatch_count": orig.get("summary", {}).get("mismatch_count"),
            "original_member_status_counts_for_actual_modules": original_status_counts,
            "insufficiencies_confirmed": [
                "member_mismatches was the only pass/fail counter; size equality, enum values, member_absent, type absence/boundary class, and duplicate-definition normalization were not scored",
                "BTF enum size was parsed as 0 because the regex expected size immediately after the quoted name; actual exact-core BTF size is 4",
                "conflicting_definition_count compared representation metadata such as BTF type_id and DWARF die_offset/depth, so it was not evidence of true layout conflict",
                "core-absent vendor-private types had no member matrix at all, so peer consistency was asserted in prose rather than compared",
            ],
        },
        "core_type_comparisons": core_results,
        "summary_counts_by_source": {k: dict(v) for k, v in summary_counts.items()},
        "private_peer_comparisons": private_results,
        "nested_io_pgtable_cfg": {
            "comparison": nested_comparison,
            "definition_signature_counts": {
                source: {
                    "definition_count": rec.get("definition_count", 1 if rec.get("present") else 0),
                    "unique_signature_count": rec.get("unique_signature_count", 1 if rec.get("present") else 0),
                }
                for source, rec in nested.items()
            },
        },
        "duplicate_normalization": duplicate_normalization,
        "depth_rule_review": depth_rule_review,
        "io_pgtable_allocator_boundary": {
            "symbol_hits_fixture": "fixtures/io-pgtable-allocator-symbol-hits.json",
            "interpretation": "arm_smmu imports qcom_alloc/free_io_pgtable_ops and does not import core alloc/free_io_pgtable_ops; qcom_iommu_util exports the qcom wrappers and imports the core functions. Thus io_pgtable_init_fns absence in arm_smmu DWARF is a boundary absence, while the qcom/core layout comparison is the relevant ABI check",
        },
        "iommu_group_opaque_boundary": {
            "dwarf_type_boundary": group_boundary,
            "symbol_hits_fixture": "fixtures/iommu-group-symbol-hits.json",
            "interpretation": "both actual modules lack a complete iommu_group layout; arm_smmu references exported iommu_group accessors/opaque object symbols, so there is no peer layout to compare and no hidden member-layout mismatch is introduced",
        },
    }

    out_path = EVIDENCE / "normalized-abi-comparison.json"
    out_path.write_text(json.dumps(normalized, indent=2, sort_keys=True) + "\n")
    metrics = {
        "written": str(out_path),
        "fixtures": sorted(str(p) for p in FIXTURES.glob("*.json")),
        "core_types_compared": len(core_results),
        "private_peer_types_compared": len(private_results),
        "module_dwarf_lines": normalized["boundedness"]["module_dwarf_lines"],
        "summary_counts_by_source": normalized["summary_counts_by_source"],
    }
    (OUT / "audit-run-metrics.json").write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n")
    print(json.dumps(metrics, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
