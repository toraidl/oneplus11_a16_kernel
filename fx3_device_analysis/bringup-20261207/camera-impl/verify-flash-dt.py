#!/usr/bin/env python3
"""Read boot-21 and verify the stock flash endpoints without changing the image."""
from hashlib import sha256
from pathlib import Path
import runpy
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BOOT = HERE.parent / "boot21"
SPECTRA = HERE.parents[1] / "review-camera-20261204/stage1/verify.py"
DTC = HERE / "kernel-out/scripts/dtc"
sys.dont_write_bytecode = True


def cells(value):
    return struct.unpack(f">{len(value) // 4}I", value)


def main():
    image = (BOOT / "boot-integrated-21-cam-disp.img").read_bytes()
    assert sha256(image).hexdigest() == (BOOT / "SHA256SUMS").read_text().split()[0]
    stage = runpy.run_path(str(SPECTRA))
    sections = stage["extract_boot_sections"](image)
    raw = HERE / "out/boot21-flash-raw.dtb"
    effective = HERE / "out/boot21-flash-effective.dtb"
    raw.write_bytes(sections["dtb"])
    subprocess.run([DTC / "fdtoverlay", "-i", raw, "-o", effective,
                    HERE.parents[1] / "dtbo/dtbo.0"], check=True)
    nodes, _ = stage["load_fdt"](effective)
    handles = stage["phandle_map"](nodes)

    backend = "/soc/qcom,spmi@c440000/qcom,pm8150l@5/qcom,leds@d300"
    assert nodes[backend]["compatible"] == b"qcom,qpnp-flash-led-v2\0"
    assert nodes[backend]["status"] in (b"ok\0", b"okay\0")
    assert "qcom,thermal-derate-en" in nodes[backend]
    assert "qcom,vph-droop-det" in nodes[backend]
    print(f"{backend}: enabled PM8150L backend; thermal derate and VPH droop enabled")
    for index, expected in enumerate(((0,), (0,), (0,), (1, 2))):
        front = nodes[f"/soc/qcom,camera-flash{index}"]
        assert front["compatible"] == b"qcom,camera-flash\0"
        assert cells(front["cell-index"]) == (index,)
        assert front["status"] in (b"ok\0", b"okay\0")
        switch = handles[cells(front["switch-source"])[0]]
        assert switch.rpartition("/")[0] == backend
        assert cells(nodes[switch]["qcom,led-mask"]) == (sum(1 << n for n in expected),)
        assert nodes[switch]["qcom,default-led-trigger"]
        print(f"camera-flash{index}: switch {nodes[switch]['qcom,default-led-trigger']!r}, channels {expected}")
        for role in ("flash", "torch"):
            children = [nodes[handles[h]] for h in cells(front[role + "-source"])
                        if handles[h].rpartition("/")[0] == backend]
            assert tuple(cells(child["qcom,id"])[0] for child in children) == expected
            for child in children:
                assert child["qcom,default-led-trigger"]
                assert cells(child["qcom,max-current"])[0] > 0
                if role == "flash":
                    assert cells(child["qcom,duration-ms"])[0] > 0

    archive, _, _ = stage["split_footer"](sections["ramdisk"])
    mods = {Path(name.decode()).name for name, *_ in stage["cpio_entries"](archive)}
    required = {"qcom-spmi-pmic.ko", "spmi-pmic-arb.ko", "regmap-spmi.ko"}
    assert required <= mods
    print("Boot-21 ramdisk supplies:", ", ".join(sorted(required)))
    print("Battery IIO channels listed:", "io-channels" in nodes[backend])
    print("Flash DT audit: PASS")


if __name__ == "__main__":
    main()
