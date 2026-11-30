#!/usr/bin/env python3
"""Phase-2 DT: minimal in-place port of the 5.15 kona.dtsi interconnect
providers into the S2 (d1e) device tree.

Design goals
------------
* Touch nothing that S1/S2 already validated (SCM, SSPHY, CMA, GDSC, apps-SMMU,
  USB2 PHY, dwc3 node, cmdline).
* Add only the provider nodes that the three DWC3 ICC paths actually traverse
  (computed offline by tools/parse_kona_graph.py):
      aggre1_noc (MASTER_USB3_0)
      system_noc (qnm_aggre1_noc / qnm_gemnoc / qns_cnoc)
      gem_noc    (qnm_snoc_sf / qns_llcc / qns_gem_noc_snoc)
      config_noc (qnm_snoc_cnoc / qhs_usb3_0 / qhs_ipa)
      mc_virt    (llcc_mc / ebi)
* Route the "disp" voter name at gem_noc/mc_virt back to apps_bcm_voter.
  kona.c hard-requires two voters for those two descriptors; the disp-only
  BCMs are never voted by USB, never keepalive, and never QoS-proxied
  (bcm_needs_qos_proxy() requires voter_idx == 0), so no RPMh write is ever
  issued against them.  This avoids having to bring up disp_rsc@af20000
  (which currently fails probe with -22 because it lacks qcom,drv-count).
* qcom,skip-qos on every provider: no QoS register programming and, more
  importantly, no probe-time invalid (valid=0) RPMh commit for gem_noc's
  SH2/SH3 (the only BCMs that qcom_icc_rpmh_configure_qos() would release).

The generated DTS is compiled with the same dtc that round-trips d1e.dts
byte-for-byte to d1e.dtb, so the only delta vs the S2 DTB is this patch.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
S2 = TASK.parent / "s2-iommus-20261130"
DTS_IN = S2 / "dtb/decompiled/d1e.dts"
DTB_REF = S2 / "s2_iommus/dtb-v3e.dtb"
DTC = Path("/home/bruce/kernel_build/fx3_device_analysis/"
           "arm_smmu-breadcrumb-20261129/kernel/scripts/dtc/dtc")

OUT = TASK / "dtb"
APPS_VOTER_PHANDLE = 0x705          # max existing phandle is 0x704, verified unique

# icc node ids from include/dt-bindings/interconnect/qcom,kona.h
MASTER_USB3_0 = 46
SLAVE_EBI1 = 512
SLAVE_IPA_CFG = 529
SLAVE_USB3_0 = 547

# GCC clock ids from include/dt-bindings/clock/qcom,gcc-sm8250.h
GCC_AGGRE_UFS_PHY_AXI_CLK = 6
GCC_AGGRE_USB3_PRIM_AXI_CLK = 7
GCC_AGGRE_USB3_SEC_AXI_CLK = 8
GCC_PHANDLE = 0x16

PROVIDERS = [
    # (key, node name, compatible, reg-or-None, clocks-or-None, voters)
    ("config_noc", "interconnect@1500000", "qcom,kona-config_noc",
     (0x1500000, 0x28000), None, ["hlos"]),
    ("aggre1_noc", "interconnect@16e0000", "qcom,kona-aggre1_noc",
     (0x16e0000, 0x1f180),
     [GCC_AGGRE_UFS_PHY_AXI_CLK, GCC_AGGRE_USB3_PRIM_AXI_CLK,
      GCC_AGGRE_USB3_SEC_AXI_CLK], ["hlos"]),
    ("system_noc", "interconnect@1620000", "qcom,kona-system_noc",
     (0x1620000, 0x1c200), None, ["hlos"]),
    ("gem_noc", "interconnect@9100000", "qcom,kona-gem_noc",
     (0x9100000, 0xae200), None, ["hlos", "disp"]),
    ("mc_virt", "interconnect@2", "qcom,kona-mc_virt",
     None, None, ["hlos", "disp"]),
]

PH = {}  # key -> phandle


def must(cond, msg):
    if not cond:
        raise SystemExit("FAIL: " + msg)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    src = DTS_IN.read_text()

    # ---- safety checks on the input DTS ----
    must(src.count("apps-smmu@15000000 {") == 1, "apps-smmu anchor")
    smmu_at = src.index("apps-smmu@15000000 {")
    must("qcom,skip-init" in src[smmu_at:smmu_at + 4000],
         "apps-smmu lost qcom,skip-init")
    must(src.count("ssusb@a600000 {") == 1, "ssusb anchor")
    must("interconnect-names" not in src, "DT already carries interconnect-names")
    must(src.count("bcm_voter {") == 1, "apps bcm_voter child")

    # ---- 1. give apps_bcm_voter a phandle ----
    voter_block = ('\t\t\t\tbcm_voter {\n'
                   '\t\t\t\t\tcompatible = "qcom,bcm-voter";\n'
                   '\t\t\t\t};')
    must(src.count(voter_block) == 1, "bcm_voter block shape")
    src = src.replace(
        voter_block,
        '\t\t\t\tbcm_voter {\n'
        '\t\t\t\t\tcompatible = "qcom,bcm-voter";\n'
        f'\t\t\t\t\tphandle = <0x{APPS_VOTER_PHANDLE:x}>;\n'
        '\t\t\t\t};',
        1,
    )

    # ---- 2. allocate phandles for the new providers ----
    for i, (key, _, _, _, _, _) in enumerate(PROVIDERS):
        PH[key] = APPS_VOTER_PHANDLE + 1 + i

    # ---- 3. build the provider nodes ----
    chunks = []
    for key, name, compat, reg, clocks, voters in PROVIDERS:
        ph = PH[key]
        lines = [f"\t\t{name} {{"]
        if reg:
            lines.append(f"\t\t\treg = <0x{reg[0]:x} 0x{reg[1]:x}>;")
        lines.append(f'\t\t\tcompatible = "{compat}";')
        lines.append("\t\t\t#interconnect-cells = <0x01>;")
        lines.append("\t\t\tqcom,skip-qos;")
        if clocks:
            lines.append("\t\t\tclocks = " +
                         ", ".join(f"<0x{GCC_PHANDLE:x} 0x{c:x}>" for c in clocks) + ";")
        names = ", ".join(f'"{v}"' for v in voters)
        phs = ", ".join(f"<0x{APPS_VOTER_PHANDLE:x}>" for _ in voters)
        lines.append(f"\t\t\tqcom,bcm-voter-names = {names};")
        lines.append(f"\t\t\tqcom,bcm-voters = {phs};")
        lines.append(f"\t\t\tphandle = <0x{ph:x}>;")
        lines.append("\t\t};")
        chunks.append("\n".join(lines))

    provider_text = "\n\n".join(chunks) + "\n\n"
    anchor = "\t\tssusb@a600000 {\n"
    must(src.count(anchor) == 1, "ssusb insertion anchor")
    src = src.replace(anchor, provider_text + anchor, 1)

    # ---- 4. DWC3 consumer links ----
    icc = (
        '\t\t\tinterconnect-names = "usb-ddr", "usb-ipa", "ddr-usb";\n'
        '\t\t\tinterconnects = '
        f'<0x{PH["aggre1_noc"]:x} 0x{MASTER_USB3_0:x} 0x{PH["mc_virt"]:x} 0x{SLAVE_EBI1:x}>,\n'
        f'\t\t\t\t<0x{PH["aggre1_noc"]:x} 0x{MASTER_USB3_0:x} 0x{PH["config_noc"]:x} 0x{SLAVE_IPA_CFG:x}>,\n'
        f'\t\t\t\t<0x{PH["gem_noc"]:x} 0x2 0x{PH["config_noc"]:x} 0x{SLAVE_USB3_0:x}>;\n'
        '\t\t\t/* 4.19 stock legacy vectors-KBps ab/ib, identical to the\n'
        '\t\t\t * dwc3-msm built-in table: NOMINAL 1000000/1250000,\n'
        '\t\t\t * 0/2400, 0/40000; SVS 240000/700000, 0/2400, 0/40000.\n'
        '\t\t\t */\n'
        '\t\t\tqcom,interconnect-values-nom = <0xf4240 0x1312d0>,\n'
        '\t\t\t\t<0x0 0x960>, <0x0 0x9c40>;\n'
        '\t\t\tqcom,interconnect-values-svs = <0x3a980 0xaae60>,\n'
        '\t\t\t\t<0x0 0x960>, <0x0 0x9c40>;\n'
    )
    smr = '\t\t\tiommus = <0x47 0x00 0x00>;\n'
    must(src.count(smr) == 1, "ssusb iommus anchor")
    src = src.replace(smr, smr + icc, 1)

    out_dts = OUT / "phase2-icc.dts"
    out_dts.write_text(src)

    # ---- 5. compile ----
    out_dtb = OUT / "phase2-icc.dtb"
    r = subprocess.run([str(DTC), "-I", "dts", "-O", "dtb", "-o", str(out_dtb),
                        str(out_dts)], capture_output=True, text=True)
    (OUT / "dtc.log").write_text(r.stdout + r.stderr)
    must(r.returncode == 0, "dtc failed; see dtb/dtc.log")

    print(json.dumps({
        "dts": str(out_dts),
        "dtb": str(out_dtb),
        "dtb_size": out_dtb.stat().st_size,
        "provider_phandles": PH,
        "apps_voter_phandle": hex(APPS_VOTER_PHANDLE),
        "consumer_ids": {"MASTER_USB3_0": MASTER_USB3_0, "SLAVE_EBI1": SLAVE_EBI1,
                         "SLAVE_IPA_CFG": SLAVE_IPA_CFG,
                         "SLAVE_USB3_0": SLAVE_USB3_0,
                         "MASTER_APPSS_PROC": 2},
        "warnings": len([l for l in r.stderr.splitlines() if "Warning" in l]),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
