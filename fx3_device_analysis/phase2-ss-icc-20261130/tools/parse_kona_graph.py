#!/usr/bin/env python3
"""Offline parse of 5.15 qnoc-kona provider graph.

Goal: compute the exact node/provider closure required for the three DWC3 ICC
paths, without any hardware access.  Reads only:
  - include/dt-bindings/interconnect/qcom,kona.h   (ID -> name)
  - drivers/interconnect/qcom/kona.c               (node -> links, provider arrays)

Output: JSON with per-path closure, per-provider node lists, and the minimal
compatible set that must exist in DT for of_icc_get() to succeed.
"""
import json
import os
import re
import sys
from collections import defaultdict, deque

SRC = "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel"
HDR = os.path.join(SRC, "include/dt-bindings/interconnect/qcom,kona.h")
C = os.path.join(SRC, "drivers/interconnect/qcom/kona.c")

PROVIDERS = [
    ("aggre1_noc", "qcom,kona-aggre1_noc", "aggre1_noc_nodes"),
    ("aggre2_noc", "qcom,kona-aggre2_noc", "aggre2_noc_nodes"),
    ("config_noc", "qcom,kona-config_noc", "config_noc_nodes"),
    ("dc_noc", "qcom,kona-dc_noc", "dc_noc_nodes"),
    ("gem_noc", "qcom,kona-gem_noc", "gem_noc_nodes"),
    ("ipa_virt", "qcom,kona-ipa_virt", "ipa_virt_nodes"),
    ("mc_virt", "qcom,kona-mc_virt", "mc_virt_nodes"),
    ("mmss_noc", "qcom,kona-mmss_noc", "mmss_noc_nodes"),
    ("system_noc", "qcom,kona-system_noc", "system_noc_nodes"),
    ("npu_noc", "qcom,kona-npu_noc", "npu_noc_nodes"),
    ("compute_noc", "qcom,kona-compute_noc", "compute_noc_nodes"),
]

PATHS = {
    "usb-ddr": ("MASTER_USB3_0", "SLAVE_EBI1"),
    "usb-ipa": ("MASTER_USB3_0", "SLAVE_IPA_CFG"),
    "ddr-usb": ("MASTER_APPSS_PROC", "SLAVE_USB3_0"),
}


def read(p):
    with open(p, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def parse_header(txt):
    ids = {}
    for m in re.finditer(r"^#define\s+([A-Z0-9_]+)\s+(\d+)\s*$", txt, re.M):
        ids[m.group(1)] = int(m.group(2))
    return ids


def parse_nodes(txt):
    """Return {var: {name,id,links:[ids],disabled}} for struct qcom_icc_node defs."""
    out = {}
    for m in re.finditer(r"static struct qcom_icc_node\s+(\w+)\s*=\s*\{(.*?)\n\};",
                         txt, re.S):
        var, body = m.group(1), m.group(2)
        name = re.search(r"\.name\s*=\s*\"([^\"]+)\"", body)
        nid = re.search(r"\.id\s*=\s*([A-Z0-9_]+)", body)
        links = re.search(r"\.links\s*=\s*\{([^}]*)\}", body)
        out[var] = {
            "name": name.group(1) if name else var,
            "id_expr": nid.group(1) if nid else None,
            "link_exprs": [x.strip() for x in links.group(1).split(",") if x.strip()] if links else [],
            "disabled": "disabled = true" in body or ".disabled = true" in body,
        }
    return out


def parse_arrays(txt):
    """Return {array_var: [(id_expr, node_var), ...]} for sparse node arrays."""
    out = {}
    for m in re.finditer(r"static struct qcom_icc_node\s*\*\s*(\w+)\[\]\s*=\s*\{(.*?)\n\};",
                         txt, re.S):
        var, body = m.group(1), m.group(2)
        entries = []
        for e in re.finditer(r"\[([A-Z0-9_]+)\]\s*=\s*&(\w+)", body):
            entries.append((e.group(1), e.group(2)))
        out[var] = entries
    return out


def main():
    ids = parse_header(read(HDR))
    txt = read(C)
    nodes = parse_nodes(txt)
    arrays = parse_arrays(txt)

    # resolve node id expressions
    for v, n in nodes.items():
        e = n["id_expr"]
        if e is None:
            n["id"] = None
        elif e in ids:
            n["id"] = ids[e]
        elif e.isdigit():
            n["id"] = int(e)
        else:
            n["id"] = None
        n["links"] = [ids.get(x, None) for x in n["link_exprs"]]

    # provider membership
    node2provider = {}
    provider_nodes = {}
    for pname, compat, arr in PROVIDERS:
        members = []
        for id_expr, nvar in arrays.get(arr, []):
            nid = ids.get(id_expr)
            if nvar not in nodes:
                continue
            node2provider[nvar] = pname
            members.append((nid, nvar, nodes[nvar]["name"]))
        provider_nodes[pname] = sorted(members)

    # id -> node var (global)
    id2var = {}
    for v, n in nodes.items():
        if n["id"] is not None and v in node2provider:
            id2var.setdefault(n["id"], v)

    def closure(src_name, dst_name):
        sid = ids.get(src_name)
        did = ids.get(dst_name)
        sv = id2var.get(sid)
        dv = id2var.get(did)
        if not sv or not dv:
            return {"error": f"missing endpoint node ({src_name}->{sv}, {dst_name}->{dv})"}
        # BFS
        prev = {sv: None}
        q = deque([sv])
        while q:
            cur = q.popleft()
            if cur == dv:
                break
            for link in nodes[cur]["links"]:
                nxt = id2var.get(link)
                if nxt is None or nxt in prev:
                    continue
                prev[nxt] = cur
                q.append(nxt)
        if dv not in prev:
            return {"error": "no path found", "reachable": len(prev)}
        chain = []
        cur = dv
        while cur is not None:
            chain.append(cur)
            cur = prev[cur]
        chain.reverse()
        return {
            "nodes": [{"var": v, "name": nodes[v]["name"], "id": nodes[v]["id"],
                       "provider": node2provider.get(v)} for v in chain],
            "missing_link_targets": sorted({
                lid for v in chain for lid in nodes[v]["links"] if lid not in id2var
            }),
        }

    result = {"paths": {}, "providers_required": set(),
              "provider_node_counts": {p: len(v) for p, v in provider_nodes.items()}}
    for name, (s, d) in PATHS.items():
        r = closure(s, d)
        result["paths"][name] = r
        if "nodes" in r:
            for n in r["nodes"]:
                result["providers_required"].add(n["provider"])

    # link targets referenced by any node in any required provider
    result["providers_required"] = sorted(x for x in result["providers_required"] if x)
    result["provider_nodes"] = {p: [n for _, _, n in v] for p, v in provider_nodes.items()}
    result["id_names"] = {k: v for k, v in ids.items()}
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
