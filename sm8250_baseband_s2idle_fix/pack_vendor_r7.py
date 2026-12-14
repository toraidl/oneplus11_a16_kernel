#!/usr/bin/env python3
"""Bake mhi_pci_generic r7 into the currently flashed noksu vendor images (8T + Find X3)."""
import importlib.util
import json
from pathlib import Path

ROOT = Path("/home/bruce/kernel_build")
spec = importlib.util.spec_from_file_location(
    "noksu", ROOT / "sm8250_s2idle_fixes/pack-baseline-20261213/pack_noksu_vendor_20261214.py")
noksu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(noksu)

BASE = ROOT / "out/sm8250-s2idle-baseline-20261213"
OUT = ROOT / "out/sm8250-baseband-s2idle-20261214"
KO = ROOT / "sm8250_baseband_s2idle_fix/mhi_pci_generic.ko"
DEPS = "qcom_esoc.ko qpnp_power_on.ko pci_msm_drv.ko"

res = {}
res["kebab"] = noksu.pack_device(
    device="kebab",
    base_vendor=BASE / "vendor-kebab-5.15-noksu-20261214.img",
    boot_img=OUT / "boot-kebab-5.15-i2c400k-cpuidle-20261214.img",
    out_vendor=OUT / "vendor-kebab-5.15-noksu-mhi-r7-20261214.img",
    ko_replace={"mhi_pci_generic.ko": (KO, DEPS)},
    ko_add={},
    rc_rel="etc/init/hw/init.sm8250-5.15.rc",
    rc_patches=[],
    erofs_args=["-zlz4hc,12", "-C16384"],
    expected_ctx_counts={"same_process_hal_file": 302, "vendor_qti_init_shell_exec": 14,
                         "vendor_firmware_file": 61, "vendor_modinstall-sh_exec": 1},
)
res["fx3"] = noksu.pack_device(
    device="fx3",
    base_vendor=BASE / "vendor-fx3-5.15-noksu-20261214.img",
    boot_img=OUT / "boot-fx3-5.15-i2c400k-cpuidle-20261214.img",
    out_vendor=OUT / "vendor-fx3-5.15-noksu-mhi-r7-20261214.img",
    ko_replace={"mhi_pci_generic.ko": (KO, DEPS)},
    ko_add={},
    rc_rel="etc/init/hw/init.fx3-5.15.rc",
    rc_patches=[],
    erofs_args=["-zlz4hc,1"],
    expected_ctx_counts={"same_process_hal_file": 147, "vendor_qti_init_shell_exec": 14,
                         "vendor_firmware_file": 61},
)
(OUT / "pack-vendor-r7.json").write_text(json.dumps(res, indent=2) + "\n")
print(json.dumps({k: (v["size"], v["sha256"]) for k, v in res.items()}, indent=1))
