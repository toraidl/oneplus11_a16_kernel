#!/usr/bin/env python3
"""Check the complete serialized DT delta against the packed E5b control."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "review-e5b-20261202/scripts"))
from fdtlib import Fdt, u32s


def payloads(path):
    image = path.read_bytes()
    page, = struct.unpack_from("<I", image, 36)
    offset = page
    for field in (8, 16, 1648):
        size, = struct.unpack_from("<I", image, field)
        yield image[offset:offset + size]
        offset += (size + page - 1) // page * page


base_kernel, base_ramdisk, base_dtb = payloads(Path(sys.argv[1]))
kernel, ramdisk, dtb = payloads(Path(sys.argv[2]))
assert (kernel, ramdisk) == (base_kernel, base_ramdisk)
base = Fdt(base_dtb)
actual = Fdt(dtb)
nodes = dict(base.walk())
actual_nodes = dict(actual.walk())
gpu = nodes["/soc/qcom,kgsl-3d0@3d00000"]
assert gpu.cells("clocks")[-2:] == [0x1ad, 3]
assert gpu.get("clock-names").endswith(b"\0l3_vote\0")
gpu.set("clocks", gpu.get("clocks")[:-8])
gpu.set("clock-names", gpu.get("clock-names")[:-8])

gmu = nodes["/soc/qcom,gmu@3d6a000"]
gmu.props = [p for p in gmu.props if p[0] not in ("mboxes", "mbox-names")]
for name in ("gfx_0_tbu@3dc5000", "gfx_1_tbu@3dc9000"):
    path = f"/soc/kgsl-smmu@3da0000/{name}"
    nodes[path].set("qcom,iova-width", u32s(49), after="qcom,stream-id-range")
    assert actual_nodes[path].cells("qcom,iova-width") == [49]
    print(f"Packed DTB {path}: qcom,iova-width = <49>")

assert base.to_bytes() == dtb, "packed DTB has an unexpected change"
print("Packed kernel and ramdisk identical to E5b. DTB matches only the four expected node edits.")
