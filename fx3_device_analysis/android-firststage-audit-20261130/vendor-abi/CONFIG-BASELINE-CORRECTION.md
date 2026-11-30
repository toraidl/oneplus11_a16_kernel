# Correction: vendor-ABI subsystem matrix used the GKI-only config

Date: 2026-11-30

The vendor-ABI report's P0 list (UFS host/PHY, clock, pinctrl, SPMI, PMIC,
RPMH "not set") was generated from:

`android-firststage-inputs-20261130/configs/dist-kernel.config`

which is **GKI-only**, not the boot baseline.  The actual merged kona
config `oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/.config`
(SHA256 `1be9c51b...`) has:

```
CONFIG_SCSI_UFS_QCOM=m              (2171)
CONFIG_PHY_QCOM_UFS=m               (6769)
CONFIG_SCSI_UFS_CRYPTO_QTI=m        (2175)
CONFIG_COMMON_CLK_QCOM=m            (5664)
CONFIG_PINCTRL_MSM=m                (3215)
CONFIG_PINCTRL_QCOM_SPMI_PMIC=m     (3242)
CONFIG_SPMI_MSM_PMIC_ARB=m          (3169)
CONFIG_MFD_SPMI_PMIC=m              (3649)
CONFIG_QCOM_RPMH=m                  (5975)
CONFIG_MMC_SDHCI_MSM=m              (5182)
```

So UFS host/PHY, clock, pinctrl, SPMI, MFD, RPMH and SDHCI are present in
the real boot config.  The report's P0 "platform bootstrap drivers missing"
is therefore **incorrect for the boot baseline**; `subsystem-coverage.json`
is a GKI-only diagnostic, not a boot-gap verdict.

Remaining config observations that still need a real impact check:

```
CONFIG_REGULATOR_QCOM_SPMI      # not set (3762)
CONFIG_I2C_QCOM_GENI            # not set (3079)
CONFIG_SPI_QCOM_GENI            # not set (3141)
CONFIG_PHY_QCOM_QMP             # not set (6767)  USB/PCIe QMP, not UFS
CONFIG_PHY_QCOM_QUSB2           # not set (6768)  USB2 QMP, not UFS
```

These may affect PMIC regulator users, GENI peripherals, or USB/PCIe, but
they are not "UFS host/PHY missing".  Determine their real consumers before
calling them P0.

The vendor-ABI conclusion (41 stock modules are 4.19 and not loadable) is
unaffected.  The UFS P0 remains **module packaging/ramdisk**, not Kconfig.
