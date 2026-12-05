# WiFi-6 runtime, 2026-12-05 23:21-23:26 CST (PEDM00 5.15)

Boot: temporary `fastboot boot` of wifi-6 (image SHA c437b545, same bytes as
wifi-5), kernel 5.15.197-o-g5f6c469e916c-dirty, boot_id
66b57984-9c1e-43d8-a532-edc1bb9dade8.

## Modules

All nine WiFi helpers load rc=0 with the WiFi-6 module set:

- 00-pci-msm-drv.ko rc=0 (new SHA 1f22b963033f792d6357b31f8ba80a9ebad202be971c7f4728160c6878033697)
- 05-cfg80211.ko rc=0
- 10-qrtr-mhi.ko rc=0
- 20-cnss_prealloc.ko rc=0
- 30-cnss_utils.ko rc=0
- 40-cnss_plat_ipc_qmi_svc.ko rc=0
- 45-wlan_firmware_service.ko rc=0
- 50-cnss_nl.ko rc=0
- 60-cnss2.ko rc=0
- 90-qca_cld3_wlan.ko rc=1 EINVAL

## PCIe state: driver does not probe

- `pci_msm_drv` is loaded (`lsmod`), and /sys/bus/platform/drivers/pci-msm
  exists after the initial load.
- `1c00000.qcom,pcie` and `1c10000.qcom,pcie` remain unbound (no driver
  symlink); `/sys/bus/pci/devices` is empty; no wlan0.
- `waiting_for_supplier` is 0, and all listed suppliers are bound:
  gcc-sm8250, arm-smmu, gdsc, clk-rpmh, rpmh-regulator cxlvl/ldoa5/ldoa9,
  kona-pinctrl.
- The current boot's kmsg contains NO `pci-msm ... msm_pcie_probe` lines.
  The last such lines in the cumulative kmsg are from the previous WiFi-5
  boot at uptime 678 s, with the old module:
  `msm_pcie_get_clk: mismatch between number of clock and frequency entries: 11 != -22`
  and probe error -5.
- Forcing `/sys/bus/platform/drivers_probe` with `1c00000.qcom,pcie` returns
  rc=0 but still no driver. Writing the per-driver `bind` file returns rc=1.
- `rmmod pci_msm_drv` returns rc=0, then re-inserting the WiFi-6 module returns
  `Device or resource busy`; the `/sys/bus/platform/drivers/pci-msm` directory
  is gone after the rmmod.

Conclusion: the WiFi-6 clock fallback cannot be evaluated until the platform
driver probes. The immediate blocker is driver registration/probe/matching
(possibly a duplicate driver name / built-in registration, or the device not
being retried after the driver is loaded), not the clock array.

## Firmware

`aux_ucode.elf` is still absent from /vendor/firmware_mnt/image/qca6390 and
/vendor/firmware; m3.bin exists (266,684 B).

## Next (wifi-7)

Fix the pci-msm platform driver registration/probe so 1c00000/1c10000 bind and
`msm_pcie_get_clk` runs. Confirm the clock fallback then, QCA endpoint under
/sys/bus/pci/devices, qca insmod rc=0, wlan0 scan/DHCP. Do not rely on the
old 678 s probe as proof of the new module.
