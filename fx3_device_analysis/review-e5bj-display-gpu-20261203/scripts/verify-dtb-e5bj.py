#!/usr/bin/env python3
"""Verify E5BJ packed image against E5BH base and E5e GPU reference DTB.

usage: verify-dtb-e5bj.py E5BH.img E5BJ.img dtb-e5e-gpu.dtb
"""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "review-e5b-20261202/scripts"))
from fdtlib import Fdt  # noqa: E402

ALLOWED_PREFIXES = (
    "/soc/qcom,kgsl-3d0@3d00000",
    "/soc/qcom,gmu@3d6a000",
    "/soc/kgsl-smmu@3da0000/gfx_0_tbu@3dc5000",
    "/soc/kgsl-smmu@3da0000/gfx_1_tbu@3dc9000",
    "/soc/qcom,kgsl-iommu@3da0000",
)

GPU_PARITY_PATHS = (
    "/soc/qcom,gpucc@3d90000",
    "/soc/qcom,kgsl-3d0@3d00000",
    "/soc/qcom,kgsl-3d0@3d00000/zap-shader",
    "/soc/qcom,gmu@3d6a000",
    "/soc/kgsl-smmu@3da0000",
    "/soc/kgsl-smmu@3da0000/gfx_0_tbu@3dc5000",
    "/soc/kgsl-smmu@3da0000/gfx_1_tbu@3dc9000",
    "/soc/qcom,kgsl-iommu@3da0000",
)


def payloads(path):
    image = path.read_bytes()
    page, = struct.unpack_from("<I", image, 36)
    offset = page
    out = []
    for field in (8, 16, 1648):
        size, = struct.unpack_from("<I", image, field)
        out.append(image[offset:offset + size])
        offset += (size + page - 1) // page * page
    return image, out[0], out[1], out[2]


def is_allowed(path):
    return any(path == p or path.startswith(p + "/") for p in ALLOWED_PREFIXES)


def node_props(node):
    return {p[0]: p[1] for p in node.props}


def main():
    e5bh_img, e5bh_k, e5bh_rd, e5bh_dtb = payloads(Path(sys.argv[1]))
    e5bj_img, e5bj_k, e5bj_rd, e5bj_dtb = payloads(Path(sys.argv[2]))
    e5e_dtb = Path(sys.argv[3]).read_bytes()

    assert e5bj_k == e5bh_k, "kernel Image mismatch"
    assert e5bj_rd == e5bh_rd, "ramdisk mismatch"
    # Boot-v2 header: only dtb_size at offset 1648..1652 may differ
    hdr_a = bytearray(e5bh_img[:4096])
    hdr_b = bytearray(e5bj_img[:4096])
    hdr_b[1648:1652] = hdr_a[1648:1652]
    assert hdr_a == hdr_b, "boot-v2 header changed outside dtb_size"

    base_nodes = dict(Fdt(e5bh_dtb).walk())
    actual_nodes = dict(Fdt(e5bj_dtb).walk())
    e5e_nodes = dict(Fdt(e5e_dtb).walk())

    changed = []
    for path in sorted(set(base_nodes) | set(actual_nodes)):
        n1, n2 = base_nodes.get(path), actual_nodes.get(path)
        if n1 is None or n2 is None or node_props(n1) != node_props(n2):
            assert is_allowed(path), f"unexpected DT change outside GPU nodes: {path}"
            changed.append(path)

    for path in GPU_PARITY_PATHS:
        assert path in actual_nodes and path in e5e_nodes, f"missing parity path {path}"
        assert node_props(actual_nodes[path]) == node_props(e5e_nodes[path]), (
            f"GPU node {path} does not match dtb-e5e-gpu.dtb"
        )

    # Also check all pwrlevels children match E5e
    for path in sorted(e5e_nodes):
        if path.startswith("/soc/qcom,kgsl-3d0@3d00000/qcom,gpu-pwrlevel-bins"):
            assert path in actual_nodes, f"missing pwrlevel node {path}"
            assert node_props(actual_nodes[path]) == node_props(e5e_nodes[path]), (
                f"pwrlevel mismatch at {path}"
            )

    print(f"PASS kernel byte-identical ({len(e5bj_k)} B, sha256={hashlib.sha256(e5bj_k).hexdigest()})")
    print(f"PASS ramdisk byte-identical ({len(e5bj_rd)} B, sha256={hashlib.sha256(e5bj_rd).hexdigest()})")
    print("PASS boot-v2 header & cmdline byte-identical (except dtb_size)")
    print(f"PASS DTB changed nodes ({len(changed)} total, all GPU-only):")
    for c in changed[:12]:
        print(f"  - {c}")
    if len(changed) > 12:
        print(f"  ... ({len(changed) - 12} pwrlevel child nodes)")
    print("PASS all GPU nodes (gpucc, kgsl-3d0, zap-shader, pwrlevels, gmu, kgsl-smmu TBUs, kgsl-iommu) match dtb-e5e-gpu.dtb")


if __name__ == "__main__":
    main()
