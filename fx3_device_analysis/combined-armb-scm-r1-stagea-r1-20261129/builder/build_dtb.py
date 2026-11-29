#!/usr/bin/env python3
"""Build the combined DT: Stage-A R1 effective DT plus the SCM r1
`/firmware/qcom_scm` node.  Stage-A removed that node, SCM r1 added it; the
combined package needs both contracts in one tree.

The Stage-A dtb is dtc-roundtrip byte-identical, so recompiling after one
inserted node is deterministic.  The audit proves the semantic diff is exactly
one added node and the phandle map is unchanged.
"""
from __future__ import annotations

import hashlib
import json
import struct
import subprocess
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
ANALYSIS = TASK.parent
OUT = TASK / "candidate"
LOG = TASK / "logs"
EV = TASK / "evidence"

DTC = Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona_thinlto"
           "/host/bin/dtc")
if not DTC.exists():
    DTC = Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto"
               "/host/bin/dtc")

STAGE_A_DTB = ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129/candidate/dtb-v3e.dtb"
EXPECTED_STAGE_A = "712f5f1e832b36b7c69c485deec35020d06d704e89106230b2f7935ac12420e0"
SCM_PATH = "/firmware/qcom_scm"
ANCHOR = '\tfirmware {\n\t\tphandle = <0x62f>;\n\n\t\tandroid {'
REPLACEMENT = (
    '\tfirmware {\n\t\tphandle = <0x62f>;\n\n'
    '\t\tqcom_scm {\n\t\t\tcompatible = "qcom,scm";\n\t\t};\n\n'
    '\t\tandroid {'
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(cmd: list, log: Path) -> None:
    result = subprocess.run([str(x) for x in cmd], capture_output=True, text=True)
    log.write_text("$ " + " ".join(map(str, cmd)) + "\n" + result.stdout + result.stderr)
    if result.returncode:
        raise SystemExit(f"FAIL: {cmd} -> {result.returncode}, see {log}")


def parse_fdt(data: bytes) -> dict:
    magic, total, off_struct, off_strings, _, _, _, _, _, size_struct = struct.unpack(
        ">10I", data[:40]
    )
    if magic != 0xD00DFEED:
        raise ValueError("bad DTB magic")
    nodes = {}
    order = []
    stack = []
    pos = off_struct
    while pos + 4 <= off_struct + size_struct:
        token = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        if token == 1:
            end = data.index(b"\0", pos)
            name = data[pos:end].decode("utf-8", "replace")
            pos = (end + 4) & ~3
            if not stack:
                path = "/" if name == "" else "/" + name
            elif stack[-1] == "/":
                path = "/" + name
            else:
                path = stack[-1] + "/" + name
            stack.append(path)
            nodes[path] = {"props": {}}
            order.append(path)
        elif token == 2:
            stack.pop()
        elif token == 3:
            length, name_off = struct.unpack_from(">II", data, pos)
            pos += 8
            end = data.index(b"\0", off_strings + name_off)
            prop = data[off_strings + name_off:end].decode("utf-8", "replace")
            nodes[stack[-1]]["props"][prop] = data[pos:pos + length]
            pos = (pos + length + 3) & ~3
        elif token == 4:
            continue
        elif token == 9:
            break
        else:
            raise ValueError(f"bad token {token}")
    phandles = {}
    for path, node in nodes.items():
        value = node["props"].get("phandle")
        if value is not None:
            if len(value) != 4:
                raise ValueError(f"bad phandle length {path}")
            handle = struct.unpack(">I", value)[0]
            phandles.setdefault(handle, []).append(path)
    return {"nodes": nodes, "order": order, "phandles": phandles}


def semantic_diff(left: dict, right: dict) -> list:
    def canon(tree):
        return {
            path: {key: value.hex() for key, value in node["props"].items()}
            for path, node in tree["nodes"].items()
        }

    a, b = canon(left), canon(right)
    result = []
    for path in sorted(set(a) | set(b)):
        if path not in a:
            result.append({"path": path, "change": "node_added",
                           "properties": sorted(b[path])})
        elif path not in b:
            result.append({"path": path, "change": "node_removed",
                           "properties": sorted(a[path])})
        else:
            changed = [key for key in sorted(set(a[path]) | set(b[path]))
                       if a[path].get(key) != b[path].get(key)]
            if changed:
                result.append({"path": path, "change": "properties_changed",
                               "properties": changed})
    return result


def main() -> int:
    OUT.mkdir(exist_ok=True)
    LOG.mkdir(exist_ok=True)
    EV.mkdir(exist_ok=True)

    if sha(STAGE_A_DTB) != EXPECTED_STAGE_A:
        raise SystemExit("FAIL: Stage-A dtb pin mismatch")

    source_dts = OUT / "combined-v3e.dts"
    target_dtb = OUT / "dtb-v3e.dtb"
    run([DTC, "-I", "dtb", "-O", "dts", "-o", source_dts, STAGE_A_DTB],
        LOG / "dtc-stagea.log")
    text = source_dts.read_text()
    if text.count(ANCHOR) != 1:
        raise SystemExit(f"FAIL: firmware anchor count = {text.count(ANCHOR)}")
    source_dts.write_text(text.replace(ANCHOR, REPLACEMENT, 1))
    run([DTC, "-I", "dts", "-O", "dtb", "-o", target_dtb, source_dts],
        LOG / "dtc-combined.log")

    # Determinism: recompile a roundtrip of the result.
    round_dts = EV / "combined-roundtrip.dts"
    round_dtb = EV / "combined-roundtrip.dtb"
    run([DTC, "-I", "dtb", "-O", "dts", "-o", round_dts, target_dtb],
        LOG / "dtc-combined-roundtrip-dts.log")
    run([DTC, "-I", "dts", "-O", "dtb", "-o", round_dtb, round_dts],
        LOG / "dtc-combined-roundtrip-dtb.log")

    before = parse_fdt(STAGE_A_DTB.read_bytes())
    after = parse_fdt(target_dtb.read_bytes())
    diff = semantic_diff(before, after)
    expected = [{"path": SCM_PATH, "change": "node_added", "properties": ["compatible"]}]

    problems = []
    if diff != expected:
        problems.append(f"semantic diff mismatch: {json.dumps(diff)}")
    if before["phandles"] != after["phandles"]:
        problems.append("phandle map changed")
    scm = after["nodes"].get(SCM_PATH)
    if not scm:
        problems.append("missing qcom_scm node")
    else:
        if set(scm["props"]) != {"compatible"}:
            problems.append(f"qcom_scm properties: {sorted(scm['props'])}")
        if scm["props"].get("compatible") != b"qcom,scm\0":
            problems.append("qcom_scm compatible mismatch")
    if sha(round_dtb) != sha(target_dtb):
        problems.append("dtc roundtrip is not byte-identical")

    report = {
        "result": "PASS" if not problems else "FAIL",
        "stage_a_dtb_sha256": EXPECTED_STAGE_A,
        "combined_dtb_sha256": sha(target_dtb),
        "combined_dtb_size": target_dtb.stat().st_size,
        "roundtrip_byte_identical": sha(round_dtb) == sha(target_dtb),
        "semantic_diff": diff,
        "phandle_map_unchanged": before["phandles"] == after["phandles"],
        "phandle_count": len(after["phandles"]),
        "scm_node": {
            "path": SCM_PATH,
            "properties": sorted(scm["props"]) if scm else [],
            "has_phandle": bool(scm and "phandle" in scm["props"]),
        },
        "problems": problems,
    }
    (EV / "dt-build.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: report[k] for k in (
        "result", "combined_dtb_sha256", "combined_dtb_size",
        "roundtrip_byte_identical", "phandle_map_unchanged", "problems")}, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
