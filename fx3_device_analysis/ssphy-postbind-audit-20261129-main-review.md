# Main review — ssphy-postbind-audit-20261129 (2026-11-29)

SHA256SUMS: all entries OK when checked from `/home/bruce/kernel_build`; the paths in the file are relative to that directory.

## What root checked

- The driver struct has only `.probe` and `.remove`; there is no `.shutdown`. Source: `msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:1174-1181`.
- A regex over the probe body (lines 931-1159) for register access, regulator/clock enable, reset operations, IRQ requests and notifiers matches only three `devm_reset_control_get` lookups (lines 955, 963, 971). None of them performs a reset operation.

## Accepted

- The Arm B bind is inert. It does no MMIO, no regulator or clock enable, no IRQ request and no notifier registration. The only side effect is the probe-time `clk_set_rate(aux_clk)`, which is identical in Arm A.
- Nothing runs at kexec shutdown.
- The bind is causally independent of the apid31 latch. That latch was separately mapped to pm8150b DCDC 0x1100; the report's "apid31 identity unknown" item is now resolved.

## Next-stage (PHY init) gating items

1. `dwc3-msm.ko` and `arm-smmu.ko` are absent, so `usb_phy_init` has no caller. Any init stage needs either a controller or a deliberately reviewed direct-init diagnostic.
2. It is unknown whether `0x88e8000` sits inside `usb30_prim_gdsc`. That GDSC is disabled at shutdown, and `usb3_dp_phy_gdsc` is a dummy regulator. This must be resolved before any register access, because unpowered access risks a NoC error or hang.
3. `pipe_clk_ext_src` is a 1 kHz placeholder.
4. The PCS_STATUS poll budget is about 2 ms, and reset errors are ignored.
5. The IOMMU/DMA path for DWC3 depends on the Stage-A provider (R1 in review) and a later arm_smmu stage.

No boot is authorized by this review.
