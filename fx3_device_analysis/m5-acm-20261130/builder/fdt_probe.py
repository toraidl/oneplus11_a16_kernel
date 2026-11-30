#!/usr/bin/env python3
"""Minimal, read-only FDT (flattened device tree) inspector.

Purpose: prove structural DT facts about a .dtb without relying on a
decompiler's textual formatting:

  * /soc/ssusb@a600000/iommus exists and its phandle resolves to the
    apps-SMMU node,
  * the apps-SMMU node still carries qcom,skip-init and #iommu-cells = 2,
  * a canonical {path: {property: sha256}} map that can be diffed between
    two DTBs to prove that nothing else changed.

It never writes to the DTB and uses only the standard library.
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 5


class Node:
    __slots__ = ("name", "path", "props", "children")

    def __init__(self, name: str, path: str) -> None:
        self.name = name
        self.path = path
        self.props: dict[str, bytes] = {}
        self.children: list["Node"] = []

    def child(self, name: str) -> "Node | None":
        for node in self.children:
            if node.name == name:
                return node
        return None

    def walk(self):
        yield self
        for node in self.children:
            yield from node.walk()


def _u32(data: bytes, off: int) -> int:
    return struct.unpack_from(">I", data, off)[0]


def parse_dtb(data: bytes) -> tuple[Node, dict]:
    if len(data) < 40:
        raise ValueError("file too short for an FDT header")
    magic = _u32(data, 0)
    if magic != FDT_MAGIC:
        raise ValueError(f"bad FDT magic 0x{magic:08x}")
    (totalsize, off_struct, off_strings, off_rsvmap, version,
     last_comp, boot_cpuid, size_strings, size_struct) = struct.unpack_from(">9I", data, 4)
    if totalsize > len(data):
        raise ValueError(f"totalsize {totalsize} exceeds file size {len(data)}")
    header = {
        "magic": f"0x{magic:08x}",
        "totalsize": totalsize,
        "version": version,
        "last_comp_version": last_comp,
        "boot_cpuid_phys": boot_cpuid,
        "off_dt_struct": off_struct,
        "off_dt_strings": off_strings,
        "size_dt_struct": size_struct,
        "size_dt_strings": size_strings,
        "off_mem_rsvmap": off_rsvmap,
        "file_size": len(data),
        "file_sha256": hashlib.sha256(data).hexdigest(),
    }
    strings = data[off_strings:off_strings + size_strings]
    pos = off_struct
    end = off_struct + size_struct
    root: Node | None = None
    stack: list[Node] = []

    def read_cstr(off: int, limit: int) -> str:
        stop = data.find(b"\0", off, limit)
        if stop < 0:
            raise ValueError(f"unterminated string at {off}")
        return data[off:stop].decode("utf-8", "replace")

    while pos < end:
        token = _u32(data, pos)
        pos += 4
        if token == FDT_BEGIN_NODE:
            name = read_cstr(pos, end)
            pos = (pos + len(name.encode()) + 1 + 3) & ~3
            if not stack:
                if root is not None:
                    raise ValueError("multiple root nodes")
                node = Node(name, "/")
                root = node
            else:
                parent = stack[-1]
                path = parent.path.rstrip("/") + "/" + name
                node = Node(name, path)
                parent.children.append(node)
            stack.append(node)
        elif token == FDT_END_NODE:
            if not stack:
                raise ValueError("END_NODE with empty stack")
            stack.pop()
        elif token == FDT_PROP:
            length, nameoff = struct.unpack_from(">II", data, pos)
            pos += 8
            prop_name = read_cstr(off_strings + nameoff, off_strings + size_strings)
            value = data[pos:pos + length]
            pos = (pos + length + 3) & ~3
            if not stack:
                raise ValueError("property outside any node")
            stack[-1].props[prop_name] = value
        elif token == FDT_NOP:
            continue
        elif token == FDT_END:
            break
        else:
            # The vendor v3e DTBs carry a 4-byte non-token tail inside the
            # declared struct block (all accepted variants share it).  Accept
            # it only after the root node has closed.
            if not stack and root is not None:
                header["struct_trailing_bytes"] = data[pos - 4:end].hex()
                break
            raise ValueError(f"unknown FDT token 0x{token:08x} at {pos - 4}")
    if root is None:
        raise ValueError("no root node")
    if stack:
        raise ValueError("unbalanced node stack at end of structure block")
    return root, header


def find(root: Node, path: str) -> Node | None:
    if path in ("/", ""):
        return root
    node = root
    for part in path.strip("/").split("/"):
        node = node.child(part)
        if node is None:
            return None
    return node


def u32_list(value: bytes) -> list[int]:
    if len(value) % 4:
        raise ValueError("property length is not a multiple of 4")
    return list(struct.unpack(f">{len(value) // 4}I", value))


def canonical(root: Node) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for node in root.walk():
        out[node.path] = {
            name: hashlib.sha256(value).hexdigest()
            for name, value in sorted(node.props.items())
        }
    return out


def ssusb_report(root: Node) -> dict:
    ssusb = find(root, "/soc/ssusb@a600000")
    report: dict = {"node_present": ssusb is not None}
    if ssusb is None:
        return report
    raw = ssusb.props.get("iommus")
    report["iommus_present"] = raw is not None
    report["iommus_hex"] = raw.hex() if raw is not None else None
    if raw is None:
        return report
    cells = u32_list(raw)
    report["iommus_cells"] = cells
    report["iommus_phandle"] = f"0x{cells[0]:x}"
    target = None
    for node in root.walk():
        if "phandle" in node.props and u32_list(node.props["phandle"]) == [cells[0]]:
            target = node
            break
    report["phandle_target_path"] = target.path if target else None
    if target is not None:
        ic = target.props.get("#iommu-cells")
        report["target_iommu_cells"] = u32_list(ic)[0] if ic else None
        report["target_skip_init"] = "qcom,skip-init" in target.props
        report["target_compatible"] = target.props.get("compatible", b"").decode(
            "utf-8", "replace").split("\0")[0]
    expected_len = 4 * (1 + (report.get("target_iommu_cells") or 0))
    report["iommus_args_match_cells"] = len(raw) == expected_len
    report["dwc3_child_present"] = ssusb.child("dwc3@a600000") is not None
    report["dwc3_dr_mode"] = None
    dwc3 = ssusb.child("dwc3@a600000")
    if dwc3 is not None:
        report["dwc3_dr_mode"] = dwc3.props.get("dr_mode", b"").decode(
            "utf-8", "replace").strip("\0")
    return report


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    dtb = Path(argv[1])
    root, header = parse_dtb(dtb.read_bytes())
    payload = {
        "file": str(dtb),
        "header": header,
        "ssusb": ssusb_report(root),
        "apps_smmu": {
            "node_present": find(root, "/soc/apps-smmu@15000000") is not None,
            "skip_init": (
                "qcom,skip-init" in find(root, "/soc/apps-smmu@15000000").props
                if find(root, "/soc/apps-smmu@15000000") else None
            ),
        },
        "qcom_scm_node_present": find(root, "/firmware/qcom_scm") is not None,
        "node_count": sum(1 for _ in root.walk()),
        "property_count": sum(len(n.props) for n in root.walk()),
    }
    if "--canonical" in argv:
        out = Path(argv[argv.index("--canonical") + 1])
        out.write_text(json.dumps(canonical(root), indent=1, sort_keys=True) + "\n")
        payload["canonical"] = str(out)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
