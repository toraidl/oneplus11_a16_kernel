# WiFi-4 runtime, 2026-12-05 21:37-21:44 CST (PEDM00 5.15)

Boot: temporary fastboot boot of wifi-3/wifi-4 (SHA 32792c86), kernel
5.15.197-o-g5f6c469e916c-dirty, boot_id 34de6527, boot_completed=1.

After restoring the nine WiFi modules (they had been left as .disabled by the
earlier KGSL test), the boot loader loaded all helpers and cnss2:

- 00-cfg80211 rc=0, 10-qrtr-mhi rc=0, 20-cnss_prealloc rc=0,
  30-cnss_utils rc=0, 40-cnss_plat_ipc_qmi_svc rc=0,
  45-wlan_firmware_service rc=0, 50-cnss_nl rc=0, 60-cnss2 rc=0.
- lsmod: cnss2, cnss_nl, wlan_firmware_service, cnss_plat_ipc_qmi_svc,
  cnss_utils, cnss_prealloc, cfg80211, qrtr_mhi, mhi, qmi_helpers.
- 90-qca_cld3_wlan insmod rc=1 EINVAL (5 s after the attempt).

The failure is inside the qca driver, not symbol resolution:

```
qca_cld3_wlan: Loading driver v5.2.1.62O +PANIC_ON_BUG; cld:; cmn:; dev:wlan
wlan_pld:pld_register_driver:314:: Fail to register pcie driver
hdd_set_conparam -> hdd_driver_load -> init_module (msleep loop)
```

The same-boot /proc/kallsyms contains the cnss_pci_* exports (cnss_pci_init,
cnss_pci_call_driver_probe, cnss_pci_register_driver_hdlr, ...), so the earlier
"Unknown symbol" was not the cause on this boot.

Platform/PCIe state:

- /sys/bus/platform/devices/b0000000.qcom,cnss-qca6390 exists with
  OF_FULLNAME=/soc/qcom,cnss-qca6390@b0000000 and MODALIAS
  of:Nqcom,cnss-qca6390T(null)Cqcom,cnss-qca6390.
- cnss_plat: CNSS Platform IPC QMI Service is started.
- The qca pld PCIe driver registration fails; no wlan0; WiFi HAL logs
  "Failed to load WiFi driver", "Failed to initialize firmware mode
  controller", "Wifi HAL start failed"; cmd wifi reports "Wifi is disabled".

Root cause: the qca platform/PCIe path (wlan_pld) cannot register its PCIe
driver, so hdd_driver_load never completes and the qca module init returns
EINVAL. The next candidate (wifi-5) must fix the qca pld/CNSS2 PCIe
registration path (PCIe controller/config/DT or CNSS2 probe), not the module
CRC/vermagic or the qcom,wlan property.
