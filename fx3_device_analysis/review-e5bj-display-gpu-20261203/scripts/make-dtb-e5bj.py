#!/usr/bin/env python3
"""E5BJ GPU DT delta on the E5BH display DTB (5.15 graphics-kernel + E5e probe fixes).

usage: make-dtb-e5bj.py IN.dtb OUT.dtb

Applies the E5e GPU-node edits (full E5b+E5e GPU parity with dtb-e5e-gpu.dtb)
onto the E5BH display DTB without touching any display, MDP, DSI, audio, UFS,
or TEE nodes.  gpucc clocks and GCC kona->sm8250 clock remaps are already
present in E5BH (inherited from E5c) and are verified unchanged.
"""
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "review-e5b-20261202/scripts"))
from fdtlib import Fdt, Node, strs, u32s  # noqa: E402

E5BH_DTB_SHA = "8154e98b6d55ba11d02695e72620f35186919e96bf6573634597c7563727716a"
PH_GEM_NOC, PH_MC_VIRT = 0x66A, 0x66B
PH_KGSL_SMMU, PH_GPU_CX_GDSC, PH_PIL_GPU_MEM = 0x180, 0x17B, 0x637
MASTER_GFX3D, SLAVE_EBI1 = 20, 512
LEVELS = {
    587000000: 256,
    510000000: 224,
    400000000: 128,
    330000000: 128,
    205000000: 64,
    150000000: 64,
}
DROP_FREQ = 683000000


def find(fdt, suffix):
    hits = [n for p, n in fdt.walk() if p.endswith(suffix)]
    assert len(hits) == 1, suffix
    return hits[0]


def bus_ib(table):
    vec = table.cells("qcom,msm-bus,vectors-KBps")
    return vec[3::4]


def apply_gpu_edits(fdt):
    log = []

    gpu = find(fdt, "/soc/qcom,kgsl-3d0@3d00000")
    names = gpu.get("clock-names").rstrip(b"\0").decode().split("\0")
    clocks = gpu.cells("clocks")
    assert len(clocks) == 2 * len(names)
    index = names.index("l3_vote")
    assert clocks[2 * index:2 * index + 2] == [0x1AD, 3]
    del names[index]
    del clocks[2 * index:2 * index + 2]
    gpu.set("clock-names", strs(*names))
    gpu.set("clocks", u32s(*clocks))
    log.append("kgsl-3d0: removed l3_vote clock <0x1ad 3>")

    tables = {
        c.get("compatible").split(b"\0")[1].decode(): bus_ib(c)
        for c in gpu.children
        if c.name.startswith("qcom,gpu-bus-table-")
    }
    ddr7, ddr8 = tables["qcom,gpu-bus-table-ddr7"], tables["qcom,gpu-bus-table-ddr8"]
    gpu.props = [p for p in gpu.props if p[0] not in ("nvmem-cells", "nvmem-cell-names")]
    gpu.set("qcom,bus-table-ddr7", u32s(*ddr7))
    gpu.set("qcom,bus-table-ddr8", u32s(*ddr8))
    gpu.set("qcom,bus-table-ddr", u32s(*ddr8))
    gpu.set("qcom,bus-table-cnoc", u32s(0, 100))
    gpu.set("interconnect-names", strs("gpu_icc_path"))
    gpu.set("interconnects", u32s(PH_GEM_NOC, MASTER_GFX3D, PH_MC_VIRT, SLAVE_EBI1))
    log.append(
        f"kgsl-3d0: - nvmem-cells, + bus-table-ddr7/ddr8/ddr/cnoc, + gpu_icc_path"
    )

    zap = Node("zap-shader")
    zap.props.append(["memory-region", u32s(PH_PIL_GPU_MEM)])
    gpu.children.append(zap)
    log.append("kgsl-3d0: + zap-shader { memory-region = <0x637> }")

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
    log.append("kgsl-3d0/pwrlevels: E5b/E5e 5.15 pwrlevel conversion (drop 683MHz/throttle/acd, +qcom,level +generic bus)")

    gmu = find(fdt, "/soc/qcom,gmu@3d6a000")
    gmu.set("iommus", u32s(PH_KGSL_SMMU, 0x5, 0x400), after="interrupt-names")
    gmu.set("qcom,iommu-dma", strs("disabled"), after="iommus")
    assert gmu.get("mbox-names") == strs("aop")
    assert gmu.cells("mboxes") == [2, 0]
    gmu.props = [p for p in gmu.props if p[0] not in ("mboxes", "mbox-names")]
    log.append("gmu: + iommus <0x180 0x5 0x400>, qcom,iommu-dma = disabled; removed mboxes/mbox-names (aop)")

    smmu = find(fdt, "/soc/kgsl-smmu@3da0000")
    for name in ("gfx_0_tbu@3dc5000", "gfx_1_tbu@3dc9000"):
        tbu = smmu.child(name)
        assert tbu.get("qcom,iova-width") is None
        tbu.set("qcom,iova-width", u32s(49), after="qcom,stream-id-range")
        log.append(f"kgsl-smmu/{name}: + qcom,iova-width = <49>")

    iommu = find(fdt, "/soc/qcom,kgsl-iommu@3da0000")
    iommu.set("vddcx-supply", u32s(PH_GPU_CX_GDSC), after="reg")
    log.append("kgsl-iommu: + vddcx-supply <0x17b>")

    return log


def main():
    src, dst = map(Path, sys.argv[1:])
    blob = src.read_bytes()
    actual_sha = hashlib.sha256(blob).hexdigest()
    fdt = Fdt(blob)
    assert fdt.to_bytes() == blob, "fdtlib round-trip is not byte-identical"
    log = apply_gpu_edits(fdt)
    out = fdt.to_bytes()
    dst.write_bytes(out)
    print(f"src={src.name} sha256={actual_sha}")
    print("\n".join(log))
    print(f"dst={dst.name} {len(out)} bytes sha256={hashlib.sha256(out).hexdigest()}")


if __name__ == "__main__":
    main()
