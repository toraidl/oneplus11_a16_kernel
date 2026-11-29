# Main review — ssphy-gdsc-power-domain-audit-20261129 (2026-11-29)

SHA256SUMS: all entries OK.

## Root spot-checks against the effective DT and the 5.15 driver

- `qcom,gdsc@10f004` is `usb30_prim_gdsc`, phandle `0x181`, with `qcom,retain-regs`.
- Its only consumer is `ssusb@a600000` (`USB3_GDSC-supply = <0x181>`). `usb30_sec_gdsc` (`0x187`) is consumed only by `a800000`.
- `ssphy@88e8000` has only `vdd-supply` and `core-supply`.
- The driver enables `usb3_dp_phy_gdsc` only if present (lines 244-248). On Kona it is a dummy, so it votes nothing.

## Accepted

- In the current package no consumer votes `usb30_prim_gdsc`.
- The regulator late-unused pass disables the GDSC at about 31.7 s; this is seen in Arm A, Arm B, SCM r1 and the ssphy-reg run.
- Any SS PHY MMIO, whether a read-only dump or a direct usb_phy_init diagnostic, is unsafe without:
  - a legitimate vote on `usb30_prim_gdsc`, held through msm-dwc3 or an equivalent reviewed consumer;
  - the vdd/core rails;
  - the aux, com_aux, ref and pipe clocks.
- The exact silicon power-island membership of `0x88e8000` remains unknown. Treating the PHY as GDSC-dependent is the conservative, required assumption.

## Consequences for planning

- There is no standalone direct PHY-init stage without a GDSC vote.
- The natural next stage is a reviewed msm-dwc3 stage, which owns `USB3_GDSC-supply`. It must also satisfy the Stage-A IOMMU/DMA results and the arm_smmu review items.
- Before any MMIO stage, add read-only runtime gates: regulator sysfs state for `usb30_prim_gdsc`, and `clk_summary` for the PHY clocks.
