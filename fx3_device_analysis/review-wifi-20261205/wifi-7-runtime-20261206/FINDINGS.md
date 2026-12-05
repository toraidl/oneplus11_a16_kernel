# WiFi-7 runtime, 2026-12-06 (PEDM00 5.15, boot_id da2c6e02)

Boot: temporary `fastboot boot` of wifi-7 image (SHA c437b545, same bytes as
wifi-5/6) with WiFi-7 module bundle deployed to /data late-load
(00-pci-msm-drv.ko SHA 93b8218b6ea99a772e6462ba34690ed7675a387df6fc291383cd097a4e23449f,
verified on phone before boot).

## Modules

All nine WiFi helpers rc=0 (00-pci-msm-drv, 05-cfg80211, 10-qrtr-mhi,
20-cnss_prealloc, 30-cnss_utils, 40-cnss_plat_ipc_qmi_svc,
45-wlan_firmware_service, 50-cnss_nl, 60-cnss2); 90-qca_cld3_wlan rc=1 EINVAL.
pci_msm_drv loaded, refcount 0. No wlan0.

## PCIe: WiFi-7 driver never probes (regression vs WiFi-6 manual trigger)

- Current-boot kmsg segment (timestamp-reset segmented, first_ts=21):
  `pci-msm` = 0 hits, `msm_pcie` = 0, `pld_register_driver` = 0
  (wifi7-seg-excerpt.txt). Checked through uptime >250 s live as well.
- `waiting_for_supplier=0`; suppliers gcc-sm8250/arm-smmu/gdsc/clk-rpmh/
  rpmh-regulators/pinctrl all bound. Devices 1c00000/1c10000.qcom,pcie
  unbound; /sys/bus/pci/devices empty.
- Manual `drivers_probe` (rc=0) and per-driver `bind` (rc=1) at uptimes
  ~155 s and ~238 s produced NO probe lines. Contrast WiFi-6 boot, where
  manual bind/drivers_probe DID trigger msm_pcie_probe at 174.6 s and
  211.2 s, failing with `11 != 12` after the max-clock-frequency-hz
  fallback log line.
- WiFi-6 reload experiment also produced: `Error: Driver 'pci-msm-rc' is
  already registered, aborting...` (uptime 254.8 s, cumulative log).

## Clock contract facts

- DT (live + stock): 11 clock-names (pcie_0_pipe_clk is first),
  `max-clock-frequency-hz` has 12 entries (WiFi-6 probe: `11 != 12`),
  no `clock-frequency`, no `clock-suppressible`.
- Vendor msm_pcie_get_clk() also expects the first clock to be named
  exactly `pcie_pipe_clk`; DT first entry is `pcie_0_pipe_clk` — a likely
  next failure after the count fix. msm_pcie_get_reg also logs missing
  mhi/tcsr/rumi resources on this DT.

## Firmware

aux_ucode.elf still absent (/vendor/firmware_mnt/image/qca6390, /vendor/firmware);
m3.bin present (266,684 B). Later-stage blocker once PCIe enumerates.

## Next

Sol analysis (complete fix plan) -> Luna implementation (wifi-8).
