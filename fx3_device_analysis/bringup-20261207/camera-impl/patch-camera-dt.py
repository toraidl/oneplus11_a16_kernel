#!/usr/bin/env python3
"""Build and audit the Phase 1 camera delta on the pinned boot-19d raw FDT."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REVIEW = HERE.parents[1] / "review-camera-20261204"
NEON = REVIEW / "merge-20261205/impl-neon4/work/camera-dtb-after.dtb"
STOCK = HERE.parents[1] / "dtbo/dtbo.0"
DTC_DIR = HERE / "kernel-out/scripts/dtc"
BOOT_SHA = "35115e58ca8ca2db98196da2702b7738d759c462d0946ad9e4f10dc566e733d6"

sys.dont_write_bytecode = True
STAGE = runpy.run_path(str(REVIEW / "stage1/verify.py"))
parse = STAGE["parse_fdt"]
CPAS = "/soc/qcom,cam-cpas@ac40000"
SMMU = "/soc/qcom,cam_smmu"
A5 = "/soc/qcom,a5@ac00000"
ICP = "/soc/qcom,cam-icp"
CCI = ("/soc/qcom,cci@ac4f000", "/soc/qcom,cci@ac50000")
SYNC = "/soc/qcom,cam-sync"
CDM_INTF = "/soc/qcom,cam-cdm-intf"
CDM_NODES = (
    "/soc/qcom,cpas-cdm0@ac4d000",
    "/soc/qcom,cpas-cdm1@acb4200",
    "/soc/qcom,cpas-cdm2@acc3200",
)


def expect(condition, message):
    if not condition:
        raise ValueError(message)


def cells(*values):
    return struct.pack(f">{len(values)}I", *values)


def strings(*values):
    return b"".join(value.encode() + b"\0" for value in values)


def run(tool, *args):
    return subprocess.check_output([str(DTC_DIR / tool), *map(str, args)])


def plan(base, donor):
    patch = {}

    def set_prop(path, key, value):
        patch.setdefault(path, {})[key] = value

    expect(base[CPAS]["clock-names"].split(b"\0")[0] == b"gcc_ahb_clk",
           "unexpected CPAS source clocks")
    raw_clocks = base[CPAS]["clocks"]
    expect(len(raw_clocks) == 64 and raw_clocks[:24] ==
           cells(0x16, 0xb, 0x16, 0xc, 0x16, 0xd),
           "unexpected CPAS source clock geometry")
    expect(donor[CPAS]["clocks"] == cells(0x16, 0xb, 0x16, 0xc) + raw_clocks[24:],
           "unexpected Neon4 clock mapping")
    base_handles = STAGE["phandle_map"](base)
    donor_handles = STAGE["phandle_map"](donor)

    # Stage 1 prerequisites and the audited Neon4 CPAS tuple. The four
    # components disabled for Stage 1 are restored below.
    for kind, path, key in sorted(STAGE["EXPECTED_DIFF"]):
        if kind == "addnode" or key == "status":
            continue
        # CDM client ownership is platform-specific. Do not copy Neon4's
        # IFE2..IFE6 list or CDM 1.2 compatible onto Kona's CDM0; preserve
        # the Find X3 stock mapping (qcom,cam170-cpas-cdm0 / "ife").
        if path == CDM_NODES[0] and key in {"cdm-client-names", "compatible"}:
            continue
        value = donor[path][key]
        if key in {"clocks", "interconnects"}:
            for handle in struct.unpack(f">{len(value)//4}I", value):
                if handle in donor_handles:
                    expect(base_handles.get(handle) == donor_handles[handle],
                           f"{path} {key}: donor phandle {handle:#x} moved")
        set_prop(path, key, value)
    for key in ("clock-names", "clock-rates"):
        set_prop(CPAS, key, donor[CPAS][key])
    expect(base[CPAS]["clock-names"].split(b"\0")[1:] ==
           donor[CPAS]["clock-names"].split(b"\0"), "CPAS clock names differ beyond GCC AHB")
    rates = struct.unpack(">64I", base[CPAS]["clock-rates"])
    expect(not any(rates[::8]) and
           donor[CPAS]["clock-rates"] == cells(*(v for i, v in enumerate(rates) if i % 8)),
           "CPAS clock-rates: unexpected GCC column or donor rates")

    set_prop("/", "oplus,project-id", cells(20061))
    for key, value in donor[SYNC].items():
        expect(key != "phandle", "unexpected sync phandle")
        set_prop(SYNC, key, value)
    for path in (ICP, A5, "/soc/qcom,ipe0", "/soc/qcom,bps",
                 SMMU + "/msm_cam_smmu_icp", SMMU + "/msm_cam_icp_fw"):
        expect(path in base, f"missing {path}")
        set_prop(path, "status", strings("okay"))
    set_prop(ICP, "num-icp", cells(1))
    set_prop(A5, "compatible", strings("qcom,cam-icp_v1"))
    set_prop(A5, "icp-version", cells(0x0100))
    set_prop(A5, "interrupt-names", strings("icp"))
    set_prop(A5, "reg-names", strings("icp_qgic", "icp_sierra", "icp_csr"))
    set_prop(A5, "qos-val", cells(0x0a0a))
    set_prop(A5, "camss-vdd-supply", base[CPAS]["camss-vdd-supply"])
    set_prop(SMMU + "/msm_cam_smmu_icp", "cam-smmu-label", strings("icp"))
    set_prop(SMMU + "/msm_cam_icp_fw", "cam-smmu-label", strings("icp"))
    for path in ("/soc/qcom,cpas-cdm1@acb4200", "/soc/qcom,cpas-cdm2@acc3200"):
        set_prop(path, "status", strings("disabled"))
    return patch


def overlay_text(patch):
    lines = ["/dts-v1/;", "/plugin/;", "/ {"]
    for index, (path, props) in enumerate(sorted(patch.items())):
        # Sync is the sole new node; every other fragment targets an existing path.
        target = "/soc" if path == SYNC else path
        lines += [f" fragment@{index} {{", f'  target-path = "{target}";', "  __overlay__ {"]
        if path == SYNC:
            lines.append("   qcom,cam-sync {")
        for key, value in sorted(props.items()):
            lines.append(f"    {key} = [{value.hex(' ')}];" if value else f"    {key};")
        if path == SYNC:
            lines.append("   };")
        lines += ["  };", " };"]
    return "\n".join(lines + ["};", ""])


def verify_patch(before, after, patch):
    expected = {path: props.copy() for path, props in before.items()}
    for path, props in patch.items():
        expected.setdefault(path, {}).update(props)
    unexpected = set(expected) ^ set(after)
    unexpected.update(path for path in expected.keys() & after.keys() if expected[path] != after[path])
    expect(not unexpected, f"unexpected FDT changes: {sorted(unexpected)}")


def resolve_cdm_client(nodes, identifier, cell_index):
    """Mirror cam_cdm_acquire's indexed-name then shared-name lookup."""
    active = (CDM_INTF, *CDM_NODES)
    for wanted in (f"{identifier}{cell_index}", identifier):
        for path in active:
            props = nodes[path]
            if props.get("status") not in (None, strings("ok"), strings("okay")):
                continue
            names = props.get("cdm-client-names", b"").rstrip(b"\0").split(b"\0")
            if wanted.encode() in names:
                return path
    return None


def verify_cdm_lookup_priority():
    synthetic = {
        CDM_INTF: {"status": strings("ok"),
                   "cdm-client-names": strings("vfe", "jpegdma", "jpegenc", "fd")},
        CDM_NODES[0]: {"status": strings("ok"),
                       "cdm-client-names": strings("ife")},
        CDM_NODES[1]: {"status": strings("okay"),
                       "cdm-client-names": strings("ife0")},
        CDM_NODES[2]: {"status": strings("okay"),
                       "cdm-client-names": strings("ife1")},
    }
    expect(resolve_cdm_client(synthetic, "ife", 0) == CDM_NODES[1],
           "exact ife0 mapping did not take priority over shared ife")
    expect(resolve_cdm_client(synthetic, "ife", 1) == CDM_NODES[2],
           "exact ife1 mapping did not take priority over shared ife")
    expect(resolve_cdm_client(synthetic, "ife", 2) == CDM_NODES[0],
           "shared ife fallback did not resolve an unindexed instance")


def verify_effective(nodes):
    fw = nodes[SMMU + "/msm_cam_icp_fw"]
    bank = nodes[SMMU + "/msm_cam_smmu_icp"]
    region = "/reserved-memory/pil_camera_region@8dc00000"
    expect(fw["memory-region"] == nodes[region]["phandle"], "ICP firmware region phandle changed")
    expect(bank["iova-region-discard"] == cells(0xdff00000, 0x300000), "ICP discard range changed")
    expect(nodes[A5]["compatible"] == strings("qcom,cam-icp_v1") and
           nodes[ICP]["num-icp"] == cells(1), "ICP driver match/count wrong")
    expect(nodes[SYNC]["compatible"] == strings("qcom,cam-sync"), "camera sync missing")
    expect(nodes[SMMU]["compatible"] == strings("qcom,msm-cam-smmu", "simple-bus"),
           "camera SMMU children are not on a simple bus")
    expect(nodes[A5]["fw_name"] == strings("CAMERA_ICP.elf"), "unexpected ICP firmware")
    expect(nodes[ICP]["compat-hw-name"] == strings("qcom,a5", "qcom,ipe0", "qcom,bps"),
           "ICP manager does not reference the A5 / IPE / BPS node names")
    from collections import Counter
    counts = Counter()
    for cci in CCI:
        expect(nodes[cci]["compatible"] == strings("qcom,cci"), f"{cci}: unexpected compatible")
        for path, props in nodes.items():
            if path.rpartition("/")[0] == cci and props.get("status") in (None, b"ok\0", b"okay\0"):
                counts[props.get("compatible")] += 1
    for compatible, count in (("qcom,cam-sensor", 5), ("qcom,eeprom", 5),
                              ("qcom,actuator", 3), ("qcom,ois", 1)):
        expect(counts[strings(compatible)] == count, f"{compatible}: expected {count} enabled children")
    expect("need-check-pid" in nodes[CCI[0] + "/qcom,actuator1"], "missing actuator PID marker")

    # The Kona stock tree has one enabled physical CDM for shared IFE clients;
    # the separately named IFE0/IFE1 CDMs remain disabled on this board.
    cdm0 = nodes[CDM_NODES[0]]
    expect(cdm0["compatible"] == strings("qcom,cam170-cpas-cdm0"),
           "Kona CDM0 compatible must retain the 1.0 register layout")
    expect(cdm0["cdm-client-names"] == strings("ife"),
           "Kona CDM0 must retain the shared IFE client alias")
    expect(cdm0.get("status") in (None, strings("ok"), strings("okay")),
           "Kona CDM0 is disabled")
    for path, client in zip(CDM_NODES[1:], ("ife0", "ife1")):
        expect(nodes[path]["cdm-client-names"] == strings(client),
               f"{path}: unexpected client alias")
        expect(nodes[path].get("status") == strings("disabled"),
               f"{path}: stock Find X3 CDM should remain disabled")
    expect(nodes[CDM_INTF]["cdm-client-names"] ==
           strings("vfe", "jpegdma", "jpegenc", "fd"),
           "virtual CDM client aliases changed")
    verify_cdm_lookup_priority()
    for index in range(3):
        expect(resolve_cdm_client(nodes, "ife", index) == CDM_NODES[0],
               f"IFE index {index} does not resolve to the shared Kona CDM0")
    for client in ("vfe", "jpegdma", "jpegenc", "fd"):
        expect(resolve_cdm_client(nodes, client, 0) == CDM_INTF,
               f"virtual CDM client {client} is not registered")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boot", type=Path, default=HERE.parent / "boot19/boot-integrated-19-bringup.img")
    parser.add_argument("--dry-run", action="store_true", help="write verification evidence and skip the packable DTB")
    args = parser.parse_args()

    out = HERE / "out"
    image = args.boot.read_bytes()
    expect(hashlib.sha256(image).hexdigest() == BOOT_SHA, "unexpected boot-19d SHA-256")
    raw = STAGE["extract_boot_sections"](image)["dtb"]
    original = out / "phase1-before.dtb"
    candidate = out / ("phase1-dry-run.dtb" if args.dry_run else "phase1-packable.dtb")
    original.write_bytes(raw)
    donor, _ = parse(NEON.read_bytes())
    base, _ = parse(raw)
    patch = plan(base, donor)
    dts = out / "phase1-overlay.dts"
    dtbo = out / "phase1-overlay.dtbo"
    dts.write_text(overlay_text(patch))
    run("dtc", "-q", "-@", "-I", "dts", "-O", "dtb", "-o", dtbo, dts)
    run("fdtoverlay", "-i", original, "-o", candidate, dtbo)
    patched, _ = parse(candidate.read_bytes())
    verify_patch(base, patched, patch)
    effective_before = out / "phase1-effective-before.dtb"
    effective_after = out / "phase1-effective-after.dtb"
    run("fdtoverlay", "-i", original, "-o", effective_before, STOCK)
    run("fdtoverlay", "-i", candidate, "-o", effective_after, STOCK)
    before, _ = parse(effective_before.read_bytes())
    after, _ = parse(effective_after.read_bytes())
    verify_patch(before, after, patch)
    verify_effective(after)
    for label, left, right in (("raw", original, candidate),
                                ("effective", effective_before, effective_after)):
        def dts_lines(path):
            return run("dtc", "-qqq", "-s", "-I", "dtb", "-O", "dts", path).decode().splitlines(True)
        diff = difflib.unified_diff(dts_lines(left), dts_lines(right), f"boot19d-{label}", f"phase1-{label}")
        (HERE / "patches" / f"camera-dt-{label}.diff").write_text("".join(diff))
    result = {"mode": "dry-run" if args.dry_run else "packable",
              "boot_sha256": BOOT_SHA, "input_dtb_sha256": hashlib.sha256(raw).hexdigest(),
              "output_dtb_sha256": hashlib.sha256(candidate.read_bytes()).hexdigest(),
              "input_bytes": len(raw), "output_bytes": candidate.stat().st_size,
              "changed_nodes": sorted(patch), "raw_and_effective_property_audit": "pass"}
    result["cdm_client_routing"] = {
        f"ife{index}": resolve_cdm_client(after, "ife", index)
        for index in range(3)
    }
    result["cdm_virtual_clients"] = {
        name: resolve_cdm_client(after, name, 0)
        for name in ("vfe", "jpegdma", "jpegenc", "fd")
    }
    report = json.dumps(result, indent=2) + "\n"
    (out / "dt-validation.json").write_text(report)
    print(report, end="")


if __name__ == "__main__":
    main()
