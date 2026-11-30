# G1 correction: stock DTBO enables UFS at runtime

Date: 2026-11-30  
Related: `gap-matrix.md` G1, `report.md` §3.12.

## Finding

The audit correctly observed that the custom base DTB has UFS disabled:

```
/soc/ufshc@1d84000      status = "disabled"
/soc/ufsphy_mem@1d87000 status = "disabled"
```

But it did not have a runtime sample. A read-only R4P boot was used to read
the live DT:

```
/sys/firmware/devicetree/base/soc/ufshc@1d84000/status=ok
/sys/firmware/devicetree/base/soc/ufsphy_mem@1d87000/status=ok
/proc/device-tree/soc/ufshc@1d84000/status=ok
/proc/device-tree/soc/ufsphy_mem@1d87000/status=ok
```

The stock `dtbo.img` PEDM00 overlay (`oplus,dtsi_no=0x4e5d`) contains:

- fragment@63 `ufsphy_mem`: `compatible=qcom,ufs-phy-qmp-v4`,
  `status="ok"`, vdda-phy/vdda-pll supplies, `vdda-phy-always-on`;
- fragment@64 `ufshc_mem`: `status="ok"`, vdd-hba/vcc/vccq/vccq2 supplies.

The custom DTB retains the labels `ufshc_mem`, `ufsphy_mem`,
`ufs_phy_gdsc`, so the stock overlay applies.

## Corrected verdict

- **CONFIRMED:** the base DTB alone has UFS disabled.
- **CONFIRMED:** the actual `fastboot boot`/kexec path applies the stock
  DTBO; live UFS status is `ok`.
- **CORRECTED:** "current DTB cannot start UFS" is false for the runtime
  path. Do **not** blindly edit the base DTB to `ok` or merge a duplicate
  overlay; that would create a second source of truth and could conflict
  with the stock DTBO.
- **P0 remains:** UFS host/PHY/crypto modules are not packaged in the
  current 41-module/first-stage image; vendor_boot/ramdisk, ueventd and
  vbmeta are not frozen. Those are the actual UFS blockers.
- For every future UFS image, record the live DT status before loading UFS
  modules; if a future DTB/overlay changes labels or drops the PEDM00
  overlay, this check will catch it.

## Evidence

- `exp-boot1/device-logs/usbfix-msm-dwc3-ufs-dtbo-20261130/host-ufs-dtbo.log`
- `.../ufs-dtbo-live-status.txt`
- `images/dtbo.img` fragment@63/@64
- `phase2-icc-r4p-20261130/candidate/dtb-v3e.dtb` `__symbols__`
