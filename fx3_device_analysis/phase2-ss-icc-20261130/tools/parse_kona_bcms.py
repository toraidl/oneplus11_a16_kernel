#!/usr/bin/env python3
"""Offline analysis of qnoc-kona BCM voting at provider-probe time.

Answers, without hardware:
  - which BCMs (cmd-db resource names) are committed when a provider probes
  - which of those get a real (16000) keepalive vote vs an *invalid* (valid=0)
    command, which effectively drops the previous/bootloader vote
  - whether the three DWC3 paths traverse any of the risk BCMs

Sources (read-only): drivers/interconnect/qcom/kona.c, icc-rpmh.c, bcm-voter.c
"""
import json
import re
import os

SRC = "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel"
C = os.path.join(SRC, "drivers/interconnect/qcom/kona.c")

PROVIDER_ARRAYS = {
    "aggre1_noc": "aggre1_noc_nodes",
    "aggre2_noc": "aggre2_noc_nodes",
    "config_noc": "config_noc_nodes",
    "dc_noc": "dc_noc_nodes",
    "gem_noc": "gem_noc_nodes",
    "ipa_virt": "ipa_virt_nodes",
    "mc_virt": "mc_virt_nodes",
    "mmss_noc": "mmss_noc_nodes",
    "system_noc": "system_noc_nodes",
    "npu_noc": "npu_noc_nodes",
    "compute_noc": "compute_noc_nodes",
}
PROVIDER_BCMS = {
    "aggre1_noc": "aggre1_noc_bcms",
    "aggre2_noc": "aggre2_noc_bcms",
    "config_noc": "config_noc_bcms",
    "dc_noc": "dc_noc_bcms",
    "gem_noc": "gem_noc_bcms",
    "ipa_virt": "ipa_virt_bcms",
    "mc_virt": "mc_virt_bcms",
    "mmss_noc": "mmss_noc_bcms",
    "system_noc": "system_noc_bcms",
    "npu_noc": "npu_noc_bcms",
    "compute_noc": "compute_noc_bcms",
}


def read(p):
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read()


def main():
    txt = read(C)

    # struct qcom_icc_node: var -> has_qosbox
    node_has_qos = {}
    for m in re.finditer(r"static struct qcom_icc_node\s+(\w+)\s*=\s*\{(.*?)\n\};", txt, re.S):
        node_has_qos[m.group(1)] = ".qosbox" in m.group(2)

    # struct qcom_icc_bcm: var -> {name, keepalive, voter_idx, nodes}
    bcms = {}
    for m in re.finditer(r"static struct qcom_icc_bcm\s+(\w+)\s*=\s*\{(.*?)\n\};", txt, re.S):
        var, body = m.group(1), m.group(2)
        name = re.search(r"\.name\s*=\s*\"([^\"]+)\"", body)
        vidx = re.search(r"\.voter_idx\s*=\s*(\d+)", body)
        nodes = re.search(r"\.nodes\s*=\s*\{([^}]*)\}", body)
        bcms[var] = {
            "name": name.group(1) if name else var,
            "voter_idx": int(vidx.group(1)) if vidx else 0,
            "keepalive": ".keepalive = true" in body.replace(" ", "").replace(".keepalive=true", ".keepalive = true") or re.search(r"\.keepalive\s*=\s*true", body) is not None,
            "keepalive_early": re.search(r"\.keepalive_early\s*=\s*true", body) is not None,
            "nodes": [x.strip().lstrip("&") for x in nodes.group(1).split(",") if x.strip()] if nodes else [],
        }

    # provider bcm arrays
    arrays = {}
    for m in re.finditer(r"static struct qcom_icc_bcm\s*\*\s*(\w+)\[\]\s*=\s*\{(.*?)\n\};", txt, re.S):
        arrays[m.group(1)] = [x.strip().lstrip("&") for x in m.group(2).split(",") if x.strip()]

    # voter names per provider
    voters = {}
    for p, arr in PROVIDER_ARRAYS.items():
        m = re.search(r"static char \*%s_voters\[\]\s*=\s*\{(.*?)\};" % p, txt, re.S)
        voters[p] = [x.strip().strip('"') for x in m.group(1).split(",") if x.strip()] if m else []

    out = {}
    for p in PROVIDER_ARRAYS:
        plist = []
        for bvar in arrays.get(PROVIDER_BCMS[p], []):
            b = bcms.get(bvar)
            if not b:
                continue
            qos_nodes = [n for n in b["nodes"] if node_has_qos.get(n)]
            plist.append({
                "bcm": bvar,
                "name": b["name"],
                "voter_idx": b["voter_idx"],
                "voter": voters[p][b["voter_idx"]] if b["voter_idx"] < len(voters[p]) else "?",
                "keepalive": b["keepalive"],
                "keepalive_early": b["keepalive_early"],
                "nodes": b["nodes"],
                "qos_nodes": qos_nodes,
                "probe_zero_risk": (not b["keepalive"] and not b["keepalive_early"]
                                    and b["voter_idx"] == 0 and bool(qos_nodes)),
            })
        out[p] = {"voters": voters[p], "bcms": plist,
                  "probe_keepalive_commits": [x["name"] for x in plist if x["keepalive"] or x["keepalive_early"]],
                  "probe_invalid_commits": [x["name"] for x in plist if x["probe_zero_risk"]]}
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
