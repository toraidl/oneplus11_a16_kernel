# Review before any boot: Stage-A qcom_dma_iommu/CMA provider

Date: 2026-11-29. Host-only review material. **This is not a boot-ready package and this file authorizes no boot.**

Diagnostic image SHA256: `c65009283c01b4986087ef16193aecd1ac2c31c8e592a64f91b726ef7d2df5d1`.

The image and initramfs were generated only to make the failure review concrete. Strict kernel-first CRC closure fails twice in `qcom_iommu_util.ko`:

- `iommu_get_msi_cookie`: module CRC `0x4b0f89f7`, pinned kernel `Module.symvers` CRC `0x9267536b`;
- `iommu_put_dma_cookie`: module CRC `0xd8813281`, pinned kernel `Module.symvers` CRC `0x94a28868`.

There are zero untracked imports, but zero mismatch is a hard requirement. Therefore a later execution agent must not use the following merely-documented pinned command unless root first adjudicates/repairs the ABI conflict through a separately reviewed artifact:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129/builder/reviewed_run.py iommu-cma-stagea --boot
```

Unique tag reserved for that hypothetical reviewed arm: `usbfix-iommu-cma-stagea-reviewed-20261129`.

If a future corrected candidate is separately approved, the wrapper preserves the sole-USB `7f95dee9`, `PEDM00/OP4E5D/kona`, stock `4.19.325-perf+ #155`, build `C.3601857-f47121-f4775e`, `boot_completed=1`, battery, STOP, no-prior-execution, pre/post reserve5 and `/proc/boot_dmesg` same-boot checks. This file does not assert current device state and was not used to access a device.

Expected Stage-A boundary evidence, if a corrected candidate is ever run: qcom_iommu_util load rc is separate from `/soc/dma_dev` driver binding; readiness is inferred only from probe code plus driver symlink/sysfs and driver logs; `/sys/module/arm_smmu` absent, TBU/apps-SMMU unbound, `msm-dwc3` not registered and UDC absent are expected stage boundaries, not hardware failures. No raw GDSCR read, regulator enable, SMMU, PHY init, role change, peripheral DMA, EUD/DWC3/redriver/UFS activity, translated-DMA claim, ownership claim, or UDC completion claim is allowed.
