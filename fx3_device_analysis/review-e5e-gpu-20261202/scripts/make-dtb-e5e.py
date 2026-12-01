#!/usr/bin/env python3
"""E5e GPU-only DT delta on the r38 DTB f7686af1 (5.15 graphics-kernel binding).

usage: make-dtb-e5e.py IN.dtb OUT.dtb

Only these nodes change: gpucc, kgsl-3d0 (+ new zap-shader child), gmu,
kgsl-smmu and kgsl-iommu.  Every value is derived from the 4.19 DT or from
graphics-devicetree kona-gpu.dtsi / kona-v2-gpu.dtsi (5.15).
"""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "review-e5b-20261202/scripts"))
from fdtlib import Fdt, Node, strs, u32s  # noqa: E402

ORIG_SHA = "f7686af17a972b6d91ce7e6ef84457fe879d3985b72184067c2c1f7e4ef05786"
PH_RPMHCC, PH_GCC, PH_GPUCC = 0x15, 0x16, 0x6D
PH_GEM_NOC, PH_MC_VIRT = 0x66A, 0x66B
PH_KGSL_SMMU, PH_GPU_CX_GDSC, PH_PIL_GPU_MEM = 0x180, 0x17B, 0x637
# GCC specifiers still carry 4.19 qcom,gcc-kona indices on the GPU nodes;
# the GCC node itself is qcom,gcc-sm8250 (UFS was already remapped).
GCC_KONA_TO_SM8250 = {22: 21,  # DDRSS_GPU_AXI
                      38: 37,  # GPU_MEMNOC_GFX
                      39: 38}  # GPU_SNOC_DVM_GFX
GCC_GPU_GPLL0_CLK_SRC, GCC_GPU_GPLL0_DIV_CLK_SRC = 34, 35  # sm8250 binding
MASTER_GFX3D, SLAVE_EBI1 = 20, 512                          # qcom,kona.h
# RPMh hlvl for the FX3 frequencies, rounded up to the kona-v2-gpu.dtsi
# level of the next characterised frequency; 683 MHz (above Qualcomm's
# 670 MHz NOM_L1 point) is dropped.
LEVELS = {587000000: 256, 510000000: 224, 400000000: 128, 330000000: 128,
          205000000: 64, 150000000: 64}
DROP_FREQ = 683000000


def remap_gcc(node):
    cells = node.cells("clocks")
    out, changed = [], 0
    for ph, idx in zip(cells[0::2], cells[1::2]):
        if ph == PH_GCC and idx in GCC_KONA_TO_SM8250:
            idx = GCC_KONA_TO_SM8250[idx]
            changed += 1
        out += [ph, idx]
    node.set("clocks", u32s(*out))
    return changed


def find(fdt, suffix):
    hits = [n for p, n in fdt.walk() if p.endswith(suffix)]
    assert len(hits) == 1, suffix
    return hits[0]


def bus_ib(table):
    vec = table.cells("qcom,msm-bus,vectors-KBps")
    return vec[3::4]


def main():
    src, dst = map(Path, sys.argv[1:])
    blob = src.read_bytes()
    assert hashlib.sha256(blob).hexdigest() == ORIG_SHA
    fdt = Fdt(blob)
    assert fdt.to_bytes() == blob, "fdtlib round-trip is not byte-identical"
    log = []

    gpucc = find(fdt, "/soc/qcom,gpucc@3d90000")
    assert gpucc.get("clocks") is None
    gpucc.set("clocks", u32s(PH_RPMHCC, 0, PH_GCC, GCC_GPU_GPLL0_CLK_SRC,
                             PH_GCC, GCC_GPU_GPLL0_DIV_CLK_SRC), after="reg-names")
    gpucc.set("clock-names", strs("bi_tcxo", "gcc_gpu_gpll0_clk_src",
                                  "gcc_gpu_gpll0_div_clk_src"), after="clocks")
    log.append("gpucc: + clocks/clock-names (bi_tcxo, gcc_gpu_gpll0{,_div}_clk_src)")

    gpu = find(fdt, "/soc/qcom,kgsl-3d0@3d00000")
    log.append(f"kgsl-3d0: clocks gcc kona->sm8250 remapped {remap_gcc(gpu)}")
    names = gpu.get("clock-names").rstrip(b"\0").decode().split("\0")
    clocks = gpu.cells("clocks")
    assert len(clocks) == 2 * len(names)
    index = names.index("l3_vote")
    assert clocks[2 * index:2 * index + 2] == [0x1ad, 3]
    del names[index]
    del clocks[2 * index:2 * index + 2]
    gpu.set("clock-names", strs(*names))
    gpu.set("clocks", u32s(*clocks))
    log.append("kgsl-3d0: removed l3_vote clock <0x1ad 3>")
    tables = {c.get("compatible").split(b"\0")[1].decode(): bus_ib(c)
              for c in gpu.children if c.name.startswith("qcom,gpu-bus-table-")}
    ddr7, ddr8 = tables["qcom,gpu-bus-table-ddr7"], tables["qcom,gpu-bus-table-ddr8"]
    gpu.props = [p for p in gpu.props if p[0] not in ("nvmem-cells", "nvmem-cell-names")]
    gpu.set("qcom,bus-table-ddr7", u32s(*ddr7))
    gpu.set("qcom,bus-table-ddr8", u32s(*ddr8))
    gpu.set("qcom,bus-table-ddr", u32s(*ddr8))
    gpu.set("qcom,bus-table-cnoc", u32s(0, 100))
    gpu.set("interconnect-names", strs("gpu_icc_path"))
    gpu.set("interconnects", u32s(PH_GEM_NOC, MASTER_GFX3D, PH_MC_VIRT, SLAVE_EBI1))
    log.append(f"kgsl-3d0: - nvmem-cells (speed_bin -> 0; all 4 bins identical), "
               f"+ bus-table-ddr7 {ddr7}, ddr8/generic {ddr8}, cnoc [0, 100], gpu_icc_path")
    zap = Node("zap-shader")
    zap.props.append(["memory-region", u32s(PH_PIL_GPU_MEM)])
    gpu.children.append(zap)
    log.append("kgsl-3d0: + zap-shader { memory-region = <pil_gpu_region@8e21a000> }")

    bins = gpu.child("qcom,gpu-pwrlevel-bins")
    for b in bins.children:
        if not b.name.startswith("qcom,gpu-pwrlevels-"):
            continue
        b.props = [p for p in b.props if p[0] != "qcom,throttle-pwrlevel"]
        kept = [lv for lv in b.children if lv.cells("qcom,gpu-freq")[0] != DROP_FREQ]
        assert len(kept) == len(b.children) - 1
        for i, lv in enumerate(kept):
            freq = lv.cells("qcom,gpu-freq")[0]
            lv.name = f"qcom,gpu-pwrlevel@{i}"
            lv.set("reg", u32s(i))
            lv.props = [p for p in lv.props if p[0] != "qcom,acd-level"]
            if freq:
                lv.set("qcom,level", u32s(LEVELS[freq]), after="qcom,gpu-freq")
                for key in ("qcom,bus-freq", "qcom,bus-min", "qcom,bus-max"):
                    lv.set(key, lv.get(key + "-ddr8"))
        b.children = kept
        init = b.cells("qcom,initial-pwrlevel")[0]
        b.set("qcom,initial-pwrlevel", u32s(init - 1))
    log.append("pwrlevel bins: - 683 MHz level, - throttle-pwrlevel (LM off), - acd-level, "
               "+ qcom,level " + str(LEVELS) + ", + generic bus-freq/min/max (=ddr8), "
               "initial-pwrlevel 6->5 (150 MHz)")

    gmu = find(fdt, "/soc/qcom,gmu@3d6a000")
    log.append(f"gmu: clocks gcc remapped {remap_gcc(gmu)}")
    gmu.set("iommus", u32s(PH_KGSL_SMMU, 0x5, 0x400), after="interrupt-names")
    gmu.set("qcom,iommu-dma", strs("disabled"), after="iommus")
    log.append("gmu: + iommus <kgsl_smmu 0x5 0x400>, qcom,iommu-dma = disabled")

    assert gmu.get("mbox-names") == strs("aop")
    assert gmu.cells("mboxes") == [2, 0]
    gmu.props = [p for p in gmu.props if p[0] not in ("mboxes", "mbox-names")]
    log.append("gmu: removed optional AOP/ACD mailbox reference")

    smmu = find(fdt, "/soc/kgsl-smmu@3da0000")
    log.append(f"kgsl-smmu: clocks gcc remapped {remap_gcc(smmu)}")
    for name in ("gfx_0_tbu@3dc5000", "gfx_1_tbu@3dc9000"):
        tbu = smmu.child(name)
        assert tbu.get("qcom,iova-width") is None
        tbu.set("qcom,iova-width", u32s(49), after="qcom,stream-id-range")
        log.append(f"{name}: qcom,iova-width = <49>")
    iommu = find(fdt, "/soc/qcom,kgsl-iommu@3da0000")
    log.append(f"kgsl-iommu: clocks gcc remapped {remap_gcc(iommu)}")
    iommu.set("vddcx-supply", u32s(PH_GPU_CX_GDSC), after="reg")
    log.append("kgsl-iommu: + vddcx-supply <gpu_cx_gdsc>")

    out = fdt.to_bytes()
    dst.write_bytes(out)
    print("\n".join(log))
    print(f"{dst.name}: {len(out)} bytes sha256={hashlib.sha256(out).hexdigest()}")


if __name__ == "__main__":
    main()
