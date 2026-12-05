# WiFi-5 runtime, 2026-12-05 22:46 CST (PEDM00 5.15)

Boot: temporary `fastboot boot` of wifi-5 (SHA c437b545), kernel
5.15.197-o-g5f6c469e916c-dirty, boot_id 8cd3cca5-e528-4afe-9fec-f711d38f3b3c.
Late-load order deployed from wifi-modules/LOAD-ORDER.txt; all ten module
hashes matched the package before boot.

## Module results

- 00-pci-msm-drv.ko rc=0
- 05-cfg80211.ko rc=0
- 10-qrtr-mhi.ko rc=0
- 20-cnss_prealloc.ko rc=0
- 30-cnss_utils.ko rc=0
- 40-cnss_plat_ipc_qmi_svc.ko rc=0
- 45-wlan_firmware_service.ko rc=0
- 50-cnss_nl.ko rc=0
- 60-cnss2.ko rc=0
- 90-qca_cld3_wlan.ko rc=1 EINVAL

## PCIe blocker

`pci_msm_drv` is loaded but does not bind. `/sys/bus/pci/devices` is empty;
`1c00000.qcom,pcie` and `1c10000.qcom,pcie` exist with compatible
`qcom,pci-msm` but no driver symlink. Same-boot kmsg:

    pci-msm 1c00000.qcom,pcie: PCIe: msm_pcie_probe
    msm_pcie_get_clk: PCIe: RC0: mismatch between number of clock and frequency entries: 11 != -22
    msm_pcie_probe: PCIe: RC0: Driver probe failed. ret: -5
    pci-msm: probe of 1c00000.qcom,pcie failed with error -5
    pci-msm 1c10000.qcom,pcie: PCIe: RC2: mismatch between number of clock and frequency entries: 11 != -22
    pci-msm: probe of 1c10000.qcom,pcie failed with error -5

The live DT (and fx3_device_analysis/live-dt/soc/qcom,pcie@1c00000) has 11
clock-names entries and an 11-entry `max-clock-frequency-hz` array, but NO
`clock-frequency` and NO `clock-suppressible`. The vendor
drivers/pci/controller/pci-msm.c:msm_pcie_get_clk() requires both arrays with
exactly total_num_clk entries; of_property_count_elems_of_size() returns -22
and probe aborts before PCIe link setup. With no root port, qca's
`wlan_pld:pld_register_driver` path still fails and wlan0 never appears.

## Firmware note

`/vendor/firmware_mnt/image/qca6390/m3.bin` exists (266,684 B);
`aux_ucode.elf` is absent from both /vendor/firmware_mnt/image/qca6390 and
/vendor/firmware. Even after PCIe enumeration this may block firmware load.

## Boot timing note

This boot reached sys.boot_completed=1 at ~221.8 s, slower than the
camera-neon3 boot (~114 s). A framework soft reboot occurred later; the
re-run of the module loader at uptime 753 s reproduced the same pci-msm
probe failure.

## Next

wifi-6: make msm_pcie_get_clk() fall back to `max-clock-frequency-hz` when
`clock-frequency` is absent and default `clock-suppressible` to 0 (or add both
arrays to the two pcie DT nodes), rebuild the pci-msm module against the KSU
kernel symvers, and repack on the KSU+KGSL baseline. Runtime gate: pci-msm
probe succeeds, QCA endpoint appears under /sys/bus/pci/devices, qca insmod
rc=0, wlan0 scan/DHCP.
