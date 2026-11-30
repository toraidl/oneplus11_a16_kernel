#!/usr/bin/env python3
"""Structural verification of the phase-2 DTB against the S2 DTB.

Uses the S2 builder's read-only FDT parser.  Asserts:
  * every node/property that existed in S2 is still present with identical bytes
    (no phandle renumbering, no accidental edits),
  * the only added nodes are the five interconnect providers,
  * the only added properties are the ones the patch intends,
  * the ssusb interconnects decode to the expected provider/endpoint pairs.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
S2 = TASK.parent / "s2-iommus-20261130"
sys.path.insert(0, str(S2 / "builder"))
import fdt_probe  # noqa: E402

REF = S2 / "s2_iommus/dtb-v3e.dtb"
NEW = TASK / "dtb/phase2-icc.dtb"

EXPECTED_NEW_NODES = {
    "/soc/interconnect@1500000", "/soc/interconnect@16e0000",
    "/soc/interconnect@1620000", "/soc/interconnect@9100000",
    "/soc/interconnect@2",
}
EXPECTED_NEW_PROPS = {
    ("/soc/rsc@18200000/drv@2/bcm_voter", "phandle"),
    ("/soc/ssusb@a600000", "interconnect-names"),
    ("/soc/ssusb@a600000", "interconnects"),
    ("/soc/ssusb@a600000", "qcom,interconnect-values-nom"),
    ("/soc/ssusb@a600000", "qcom,interconnect-values-svs"),
}


def walk(node, out):
    out[node.path] = {k: bytes(v) for k, v in node.props.items()}
    for c in node.children:
        walk(c, out)
    return out


def main() -> int:
    ref_root, _ = fdt_probe.parse_dtb(REF.read_bytes())
    new_root, _ = fdt_probe.parse_dtb(NEW.read_bytes())
    a = walk(ref_root, {})
    b = walk(new_root, {})

    removed_nodes = sorted(set(a) - set(b))
    added_nodes = sorted(set(b) - set(a))
    removed_props, added_props, changed = [], [], []
    for path in sorted(set(a) & set(b)):
        for prop in sorted(set(a[path]) - set(b[path])):
            removed_props.append([path, prop])
        for prop in sorted(set(b[path]) - set(a[path])):
            added_props.append([path, prop])
        for prop in sorted(set(a[path]) & set(b[path])):
            if a[path][prop] != b[path][prop]:
                changed.append([path, prop, a[path][prop].hex(), b[path][prop].hex()])

    # decode ssusb interconnects
    icc = new_root  # root
    ssusb = fdt_probe.find(new_root, "/soc/ssusb@a600000")
    raw = ssusb.props["interconnects"]
    words = struct.unpack(">%dI" % (len(raw) // 4), raw)
    names = ssusb.props["interconnect-names"].rstrip(b"\x00").split(b"\x00")

    # phandle -> path map for the new and reference trees
    ph2path = {}
    for path, props in b.items():
        if "phandle" in props:
            ph2path[struct.unpack(">I", props["phandle"])[0]] = path

    triples = []
    for i in range(0, len(words), 4):
        src_ph, src_id, dst_ph, dst_id = words[i:i + 4]
        triples.append({
            "name": names[i // 4].decode(),
            "src": ph2path.get(src_ph),
            "src_node_id": src_id,
            "dst": ph2path.get(dst_ph),
            "dst_node_id": dst_id,
        })

    checks = {
        "no_removed_nodes": not removed_nodes,
        "no_removed_props": not removed_props,
        "no_changed_props": not changed,
        "added_nodes_exact": set(added_nodes) == EXPECTED_NEW_NODES,
        "added_props_exact": {(p, q) for p, q in added_props} == EXPECTED_NEW_PROPS,
        "icc_triples": len(triples) == 3,
        "icc_paths": [t["src"] for t in triples] == [
            "/soc/interconnect@16e0000", "/soc/interconnect@16e0000",
            "/soc/interconnect@9100000"],
        "icc_dsts": [t["dst"] for t in triples] == [
            "/soc/interconnect@2", "/soc/interconnect@1500000",
            "/soc/interconnect@1500000"],
        "apps_smmu_skip_init_kept": "qcom,skip-init" in b["/soc/apps-smmu@15000000"],
        "ssusb_iommus_kept": b["/soc/ssusb@a600000"]["iommus"].hex() ==
                             "000000470000000000000000",
        "apps_voter_phandle": struct.unpack(
            ">I", b["/soc/rsc@18200000/drv@2/bcm_voter"]["phandle"])[0] == 0x705,
    }

    # phandle values of pre-existing nodes must be untouched (covered by
    # no_changed_props, this is a redundant explicit statement)
    report = {
        "ref_sha256": __import__("hashlib").sha256(REF.read_bytes()).hexdigest(),
        "new_sha256": __import__("hashlib").sha256(NEW.read_bytes()).hexdigest(),
        "ref_nodes": len(a), "new_nodes": len(b),
        "added_nodes": added_nodes, "removed_nodes": removed_nodes,
        "added_props": added_props, "removed_props": removed_props,
        "changed_props": changed,
        "icc_triples": triples,
        "checks": checks,
    }
    out = TASK / "dtb/diff-vs-s2.json"
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: report[k] for k in
                      ("ref_nodes", "new_nodes", "added_nodes", "added_props",
                       "removed_props", "changed_props", "icc_triples", "checks")},
                     indent=2, sort_keys=True))
    if not all(checks.values()):
        print("FAILED CHECKS:", [k for k, v in checks.items() if not v])
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
