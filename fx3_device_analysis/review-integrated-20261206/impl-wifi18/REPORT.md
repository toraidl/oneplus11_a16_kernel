# 18-wifinative: Native Cold-Boot Android WiFi (QCA6390 / SM8250 / 5.15.197)

## Summary
- **Baseline**: `fx3_device_analysis/review-integrated-20261206/impl-wifi17/boot-integrated-17-wifidt.img` (`9f498f59fb94ca2b452d33386fe45a72a51a4e5eb8841884214479eed9a14824`)
- **Output**: `fx3_device_analysis/review-integrated-20261206/impl-wifi18/boot-integrated-18-wifinative.img` (`f065ba8ce5add5e5b21f6c672cb9d3e43da331bf9fab94bd8f9ccc420eb3b688`, 99,774,464 B, headroom 888,832 B)
- **DT change (`wifi18_native.dtbo`)**: Added `qcom,same-dt-multi-dev;` to `/soc/qcom,cnss-qca6390@b0000000` (enables `qca6390/` firmware prefix in 5.15 `cnss2/main.c:4844-4853` without triggering `CNSS_DTT_CONVERGED` `wlan_sw_ctrl` GPIO requirement).
- **Firmware/INI layout (no `/vendor` edits, no `/data/local/tmp/fw` symlinks)**:
  - `firmware_class.path` = `/data/vendor/wifi/fw,/vendor/firmware_mnt/image,/vendor/firmware,/odm/firmware`
  - Stock `/vendor/firmware_mnt/image/qca6390/{amss20.bin,m3.bin,bdwlan.*,Data.msc}` used directly
  - `/data/vendor/wifi/fw/qca6390/regdb.bin` (copied from `/odm/etc/wifi/regdb.bin`, `0644 wifi:wifi`)
  - `/data/vendor/wifi/fw/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini` (`0644 wifi:wifi`, `gInterfaceChangeWait=0` and `gRuntimePM=0` before `END`)
- **Native Android HAL bridge (in `fx3-persist.sh` / `/data/local/tmp/fx3log/capture.sh`)**:
  - Sets `firmware_class.path` before module load
  - Waits for `cnss2` + `cnss_pci` bind, writes `fs_ready=1`, loads `90-qca_cld3_wlan.ko`, waits for `wlan0`
  - Provides `/dev/wlan` (`WIFI_DRIVER_STATE_CTRL_PARAM` expected by `android.hardware.wifi@1.0-service`) and sets `wlan.driver.status=ok` + `vendor.wlan.driver.status=ok`

## Zero-Touch Cold-Boot Verification (Find X3 `7f95dee9`, 2026-12-06)
- Booted via `fastboot boot` (spliced DTB SHA-256 `47663ba002d39eaf7e42e3ed4172b64c2d5083d31c416887cb2c1245a9576658` matching `final-raw.dtb` `030555b3...`), `sys.boot_completed=1` at `t=54s`.
- Zero manual shell commands run after boot:
  - `modload.log`: `60-cnss2.ko rc=0` → `cnss2 fs_ready=1 rc=0` → `90-qca_cld3_wlan.ko rc=0` → `wifi_native_ready wlan0=1 dev_wlan=/dev/wlan -> /dev/null status=ok`
  - `getprop wlan.driver.status` = `ok`, `getprop vendor.wlan.driver.status` = `ok`
  - `wlan0`: `UP,LOWER_UP`, MAC `26:28:03:09:8b:c8`
  - `cmd wifi status`: `Wifi is enabled`, connected to `"NETGEAR3-5G"` (5240 MHz, 802.11ac, 192 Mbps, IP `192.168.144.247`, `Supplicant state: COMPLETED`, `isUsable: true`, `124 TX / 115 RX`, `0 lost`)
  - `cmd wifi list-scan-results`: 14+ 2.4 GHz & 5 GHz SSIDs populated natively
  - Toggle test (earlier on same stack): `OFF -> 12s -> ON` reconnected cleanly with `psoc idle timer is disabled` and zero hang.
