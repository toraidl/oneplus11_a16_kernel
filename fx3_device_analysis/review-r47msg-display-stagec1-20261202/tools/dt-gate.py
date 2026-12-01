#!/usr/bin/env python3
"""Offline gate for the E5d display DT patch (E5c + MDP gcc clock revert).

Checks, against the pinned base DTB and stock DTBO:
  D1 semantic diff base -> patched is exactly the reviewed change set
  D2 phandle table: only 0x66c added, max phandle unchanged (no overlay rebasing)
  D3 the stock DTBO applies (libufdt) and its merged result differs from the
     original merged result only by D1 (no DTBO property overrides D1)
  D4 every changed clocks/interconnects specifier resolves to a provider with the
     right #cells, and GCC/DISPCC/GPUCC indices resolve to the intended objects in
     the shipped .ko clock tables (ELF relocation decode)
  D5 the display connector set and panel binding seen by msm_drm (informational)
"""
import json, struct, subprocess, sys
from pathlib import Path
S = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(S / "tools"))
from fdt import load, cells, strlist, phandles

F = S.parent
BASE = F / "phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb"
NEW = S / "dt/dtb-e5d-display.dtb"
EFF0 = S / "work/effective-orig.dtb"
EFF1 = S / "dt/effective-e5d.dtb"
RD = Path(sys.argv[1]) if len(sys.argv) > 1 else S / "work/rd/lib/modules/5.15"
CLKTAB = F / "parallel-usb-clock-reset-audit-20261129/tools/elf_clk_table.py"

MDP = "/soc/qcom,mdss_mdp@ae00000"
RSC = "/soc/rsc@af20000"
EXPECT = {
    ("mod", "/soc/qcom,dispcc@af00000", "clock-names"),
    ("mod", "/soc/qcom,dispcc@af00000", "clocks"),
    ("add", "/soc/qcom,gpucc@3d90000", "clocks"),
    ("add", "/soc/qcom,gpucc@3d90000", "clock-names"),
    ("mod", MDP, "clocks"),
    ("add", MDP, "interconnects"),
    ("add", MDP, "interconnect-names"),
    ("add", MDP, "qcom,sde-reg-bus,vectors-KBps"),
    ("add", RSC, "qcom,drv-count"),
    ("add", RSC, "clocks"),
    ("delnode", RSC + "/sde_rsc_rpmh", None),
    ("addnode", RSC + "/drv@0", None),
    ("addnode", RSC + "/drv@0/channel@0", None),
    ("addnode", RSC + "/drv@0/sde_rsc_rpmh", None),
    ("addnode", "/soc/interconnect@1740000", None),
    ("mod", "/soc/kgsl-smmu@3da0000", "clocks"),
    ("mod", "/soc/qcom,kgsl-iommu@3da0000", "clocks"),
    ("mod", "/soc/qcom,kgsl-3d0@3d00000", "clocks"),
    ("mod", "/soc/qcom,gmu@3d6a000", "clocks"),
}
# (node, clock-name) -> (provider path, expected object in the shipped .ko table)
WANT_CLK = {
    ("/soc/qcom,dispcc@af00000", "cfg_ahb_clk"): "gcc:None(GCC_DISP_AHB_CLK=23, unregistered/critical)",
    ("/soc/qcom,dispcc@af00000", "bi_tcxo"): "rpmh:0",
    ("/soc/qcom,dispcc@af00000", "bi_tcxo_ao"): "rpmh:1",
    ("/soc/qcom,gpucc@3d90000", "bi_tcxo"): "rpmh:0",
    ("/soc/qcom,gpucc@3d90000", "gcc_gpu_gpll0_clk_src"): "gcc:gcc_gpu_gpll0_clk_src",
    ("/soc/qcom,gpucc@3d90000", "gcc_gpu_gpll0_div_clk_src"): "gcc:gcc_gpu_gpll0_div_clk_src",
    (MDP, "gcc_iface"): "gcc:gcc_disp_hf_axi_clk",
    (MDP, "gcc_bus"): "gcc:gcc_disp_hf_axi_clk",
    (MDP, "gcc_nrt_bus"): "gcc:gcc_disp_sf_axi_clk",
    (MDP, "iface_clk"): "dispcc:disp_cc_mdss_ahb_clk",
    (MDP, "core_clk"): "dispcc:disp_cc_mdss_mdp_clk",
    (MDP, "vsync_clk"): "dispcc:disp_cc_mdss_vsync_clk",
    (MDP, "lut_clk"): "dispcc:disp_cc_mdss_mdp_lut_clk",
    (MDP, "rot_clk"): "dispcc:disp_cc_mdss_rot_clk",
    (RSC, None): "dispcc:disp_cc_mdss_rscc_ahb_clk",
    ("/soc/kgsl-smmu@3da0000", "gcc_gpu_memnoc_gfx"): "gcc:gcc_gpu_memnoc_gfx_clk",
    ("/soc/kgsl-smmu@3da0000", "gcc_gpu_snoc_dvm_gfx"): "gcc:gcc_gpu_snoc_dvm_gfx_clk",
    ("/soc/qcom,kgsl-iommu@3da0000", "gcc_gpu_memnoc_gfx"): "gcc:gcc_gpu_memnoc_gfx_clk",
    ("/soc/qcom,kgsl-iommu@3da0000", "gcc_gpu_snoc_dvm_gfx"): "gcc:gcc_gpu_snoc_dvm_gfx_clk",
    ("/soc/qcom,kgsl-3d0@3d00000", "mem_clk"): "gcc:gcc_ddrss_gpu_axi_clk",
    ("/soc/qcom,kgsl-3d0@3d00000", "mem_iface_clk"): "gcc:gcc_gpu_memnoc_gfx_clk",
    ("/soc/qcom,gmu@3d6a000", "axi_clk"): "gcc:gcc_ddrss_gpu_axi_clk",
    ("/soc/qcom,gmu@3d6a000", "memnoc_clk"): "gcc:gcc_gpu_memnoc_gfx_clk",
}
ICC = {"qcom,sde-data-bus0": ("qcom,kona-mmss_noc", 33, "qcom,kona-mc_virt", 512),
       "qcom,sde-data-bus1": ("qcom,kona-mmss_noc", 34, "qcom,kona-mc_virt", 512),
       "qcom,sde-reg-bus": ("qcom,kona-gem_noc", 2, "qcom,kona-config_noc", 526)}

fails = []
def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)

def diff(a, b):
    out = set()
    for p in a:
        if p not in b:
            out.add(("delnode", p, None))
    for p in b:
        if p not in a:
            out.add(("addnode", p, None))
            continue
        for k, v in b[p].items():
            if k not in a[p]:
                out.add(("add", p, k))
            elif a[p][k] != v:
                out.add(("mod", p, k))
        for k in a[p]:
            if k not in b[p]:
                out.add(("del", p, k))
    return out

base, border = load(BASE)
new, norder = load(NEW)
d = diff(base, new)
for x in sorted(d, key=str):
    print("  DIFF", *[y for y in x if y])
check(d == EXPECT, f"D1 base->patched semantic diff is exactly the {len(EXPECT)} reviewed edits")
hdr0 = struct.unpack_from(">10I", BASE.read_bytes())
hdr1 = struct.unpack_from(">10I", NEW.read_bytes())
check(hdr0[5:8] == hdr1[5:8], f"D1 FDT version/last_comp/boot_cpuid unchanged {hdr1[5:8]}")
rsv = lambda blob, off: blob[off:off + 16]
check(rsv(BASE.read_bytes(), hdr0[4]) == rsv(NEW.read_bytes(), hdr1[4]), "D1 memreserve map unchanged (first entry)")
check([p for p in border if p in new] == [p for p in norder if p in base],
      "D1 relative order of all pre-existing nodes unchanged")

pb, pn = phandles(base), phandles(new)
check(set(pn) - set(pb) == {0x66c} and set(pb) <= set(pn) and all(pb[k] == pn[k] for k in pb),
      "D2 phandle table: only 0x66c (mmss_noc) added, all existing phandles keep their node")
check(max(pb) == max(pn) == 0x704, f"D2 max phandle unchanged {max(pn):#x}: stock DTBO is rebased identically")

e0, _ = load(EFF0)
e1, _ = load(EFF1)
de = diff(e0, e1)
check(de == EXPECT, "D3 stock DTBO merges cleanly; merged diff == D1 (no DTBO override of any edit)")
check(phandles(e0) .keys() | {0x66c} == phandles(e1).keys(), "D3 merged phandle table identical except 0x66c")

def decode(mod, arr):
    tmp = S / f"work/{arr}.json"
    subprocess.run([sys.executable, str(CLKTAB), str(RD / mod), arr, str(tmp)], check=True,
                   capture_output=True)
    return {int(k): v["object"] for k, v in json.load(open(tmp))["table"].items()}
tabs = {"gcc": decode("gcc-sm8250.ko", "gcc_sm8250_clocks"),
        "dispcc": decode("dispcc-sm8250.ko", "disp_cc_kona_clocks"),
        "gpucc": decode("gpucc-sm8250.ko", "gpu_cc_kona_clocks")}
ph = phandles(e1)
kind = {"/soc/qcom,gcc@100000": "gcc", "/soc/qcom,dispcc@af00000": "dispcc",
        "/soc/qcom,gpucc@3d90000": "gpucc", "/soc/rsc@18200000/drv@2/clock-controller": "rpmh"}
for (node, name), want in WANT_CLK.items():
    pr = e1[node]
    c = cells(pr["clocks"])
    names = strlist(pr["clock-names"]) if "clock-names" in pr else [None]
    i = got = None
    idx = names.index(name)
    pos = 0
    for n in range(idx + 1):
        prov = ph[c[pos]]
        nc = cells(e1[prov]["#clock-cells"])[0]
        if n == idx:
            k = kind.get(prov, prov)
            arg = c[pos + 1]
            if k == "rpmh":
                got = f"rpmh:{arg}"
            else:
                obj = tabs[k].get(arg)
                got = f"{k}:{obj}" if obj else f"{k}:None"
        pos += 1 + nc
    ok = got == want or (want.startswith(got) and got.endswith("None"))
    check(ok, f"D4 {node.split('/')[-1]} {name}: {got}")
for node in (MDP,):
    pr = e1[node]
    c = cells(pr["interconnects"])
    for j, nm in enumerate(strlist(pr["interconnect-names"])):
        a, ia, b, ib = c[4 * j:4 * j + 4]
        got = (strlist(e1[ph[a]]["compatible"])[0], ia, strlist(e1[ph[b]]["compatible"])[0], ib)
        check(got == ICC[nm] and cells(e1[ph[a]]["#interconnect-cells"]) == [1], f"D4 {nm}: {got}")
    v = cells(pr["qcom,sde-reg-bus,vectors-KBps"])
    check(len(v) == 8, f"D4 qcom,sde-reg-bus,vectors-KBps has VOTE_INDEX_MAX*2=8 cells {v}")
mm = e1["/soc/interconnect@1740000"]
check(cells(mm["phandle"]) == [0x66c] and "qcom,skip-qos" in mm, "D4 mmss_noc provider phandle 0x66c, qcom,skip-qos like the other providers")
drv = e1[RSC + "/drv@0"]
check(cells(e1[RSC]["qcom,drv-count"]) == [1] and cells(drv["qcom,drv-id"]) == [0] and cells(drv["qcom,tcs-offset"]) == [0x1c00],
      "D4 disp_rsc 5.15 layout: drv-count 1, drv@0 id 0 tcs-offset 0x1c00")
check(cells(e1[RSC + "/drv@0/channel@0"]["qcom,tcs-config"]) == [2, 0, 0, 1, 1, 1, 3, 0, 4, 0],
      "D4 disp_rsc channel@0 tcs-config ACTIVE0 SLEEP1 WAKE1 CONTROL0 FAST_PATH0")
check(RSC + "/sde_rsc_rpmh" not in e1 and cells(e1[RSC + "/drv@0/sde_rsc_rpmh"]["cell-index"]) == [0],
      "D4 exactly one qcom,sde-rsc-rpmh (cell-index 0), parented by drv@0")

conn = [ph[x] for x in cells(e1[MDP]["connectors"])]
print("INFO D5 connectors (DTBO-owned):", conn)
prim = e1["/soc/qcom,dsi-display-primary"]
pan = MDP + "/qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07"
print("INFO D5 primary clock-names:", strlist(prim["clock-names"])[:4], "...")
print("INFO D5 dvt_id07 qcom,dsi-select-clocks:", strlist(e1[pan]["qcom,dsi-select-clocks"]))
print("INFO D5 dvt_id07 dsi-ctrl-num/phy-num:", cells(e1[pan]["qcom,dsi-ctrl-num"]), cells(e1[pan]["qcom,dsi-phy-num"]))
print("RESULT", "PASS" if not fails else f"FAIL ({len(fails)})")
sys.exit(1 if fails else 0)
