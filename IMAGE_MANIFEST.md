# Find X3 (PEDM00) Image Manifest

> Every device test report **must** cite the exact `boot` and `vendor` image SHA256 from this manifest and the source commit SHA.
> **Manifest-driven packing rule**: Never assume `/home/bruce/coloros_port/build/portrom/images/` contains a clean staging tree. Always verify every input `.ko` and `WCNSS_qcom_cfg.ini` SHA256 against this manifest (Gate **G0**) before packing or flashing.

---

## 1. Active & Rollback `vendor.img` Lineage

All 2026-12-09 vendor images share the `vroot2` SELinux-clean base (`same_process_hal_file=147`, `vendor_qti_init_shell_exec=14`, `vendor_firmware_file=61`), `rmnet.ko` (`c61a261b`), and ioctl `fx3_mhi_net.ko` (`81dc25d6`).

| Role | Image File | SHA256 (first 16 / full) | `fx3_rmnet_ctl.ko` | `qca_cld3_wlan.ko` | `WCNSS_qcom_cfg.ini` | Highest Gate & Verdict |
|---|---|---|---|---|---|---|
| **CURRENT (On Device, SW-QMAP + ESOC/PCIe Warm-Reboot)** | `fx3_device_analysis/bringup-20261207/baseband-esoc-ssr-20261210/vendor-esoc-ssr-r2-20261210.img` | `681dc17976e32ea9...f20f547a708e` (`681dc17976e32ea92e8249aaf8e6c63dc8de133d243b02b7a940f20f547a708e`) | `qcom_esoc.ko` `db550ad5` + `mhi_pci_generic.ko` `5fb69df3` (`r6`) + `rmnet.ko` `22f5d4f3` + `fx3_mhi_net.ko` `3d5bd204` + `fx3_rmnet_ctl.ko` `48148595` + baked `netmgr_config.xml` `7cfe301c` | `b6adc329` (factory) | `202fbf62` (stock) | **G0/G1/G2/G5 + 3/3 `adb reboot` + Airplane Mode PASS (`VERIFIED` 2026-12-10)**: Phase 1 kernel `remoteproc3 stop/start` PASS; 3/3 `adb reboot` (`ping 5/5`, `curl 200 OK`, `0` `-25` errors); Phase 3 dynamic Warm-SSR AP stays alive (`0` panic) but hits `msm_pcie_link_train errno=-1` at 179 ms gap. |
| **DO NOT FLASH (Superseded — sysmon ordering bug)** | `fx3_device_analysis/bringup-20261207/baseband-esoc-ssr-20261210/vendor-esoc-ssr-20261210.img` | `8c6ed477d7025628...f9fa3300f5` (`8c6ed477d7025628a0c3b7d0d2cdf01187376b18fd85de871688cdf9fa3300f5`) | `qcom_esoc.ko` `545f79a6` + `mhi_pci_generic.ko` `5fb69df3` | `b6adc329` (factory) | `202fbf62` (stock) | **FAIL (`REPRODUCED` 2026-12-10 17:57)**: `remoteproc3 stop` hung inside `sysmon_stop` before `mhi_pci_esoc_power_off()`. Fixed in `681dc179`. |
| **Safe Rollback (P1 MMIO guard + noagg)** | `fx3_device_analysis/bringup-20261207/baseband-p1-noagg-20261210/vendor-p1-noagg-20261210.img` | `056a738c541d840c...9a25d97a6ef8` (`056a738c541d840c6624a522be0151a90d3405b8c38d9ba1bf579a25d97a6ef8`) | `qcom_esoc.ko` `68c9d88b` + `mhi_pci_generic.ko` `1eb36baf` + `rmnet.ko` `22f5d4f3` + `fx3_mhi_net.ko` `3d5bd204` + `fx3_rmnet_ctl.ko` `48148595` | `b6adc329` (factory) | `202fbf62` (stock) | **G0/G1/G2 (with sw-QMAP `netmgr_config.xml`) PASS (`VERIFIED` 2026-12-10)**: First image to run full >358 MB / 83k-pkt sw-QMAP cellular data + video playback + airplane mode; superseded by `681dc179`. |
| **Previous (F-b UL Agg + Shutdown Fix)** | `fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209/vendor-fb-rmnet-agg.img` | `161549fca5bda635...600258db6611` (`161549fca5bda635813ea31aa0bcf692ffe2d5df17beebe5e88a600258db6611`) | `09cfd764` (hardened Stage1b) + `mhi_pci_generic.ko` `efcd9c80` (`r5` + shutdown fix) + **`rmnet.ko` `aa8c6568`** (F-b: 4.19 UAPI + UL aggregation) | `b6adc329` (factory) | `202fbf62` (stock) | **G0/G1/G2(1ms-2ms 900-pkt + HTTPS)/G5 PASS (`VERIFIED` 2026-12-09 17:27)**: 300/300 @2ms + 600/600 @1ms (0% loss), `HTTP/1.1 200 OK`, `backlog=0p dropped=0`, `fx3-health-check.sh` **PASS (FAIL=0, WARN=0)**, `adb reboot fastboot` PASS. Pending video + G3/G4/G6. |
| **Previous (F-a + Shutdown Fix)** | `fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209/vendor-fa-shutdownfix.img` | `e528c1a8b8c437c7...c7b63ef4ad2e` (`e528c1a8b8c437c7153b6523d8a0324fed9cb42a48770bd4dac0c7b63ef4ad2e`) | `09cfd764` (hardened Stage1b) + **`mhi_pci_generic.ko` `efcd9c80`** (`r5` base `MHI_DB_BRST_ENABLE` + `PREPARED`/shutdown fix) + **`rmnet.ko` `4e03a03a`** (F-a) | `b6adc329` (factory) | `202fbf62` (stock) | **G0/G1 PASS + `adb reboot` + UI reboot PASS (`VERIFIED` 2026-12-09 17:15)**; superseded by `161549fc` (adds 4.19 UL agg). |
| **DO NOT FLASH (Regression: errfatal)** | `fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209/vendor-fa-f3a-r5.img` | `636320eec8067c4e...54f36ed59d3407a` (`636320eec8067c4e24cb32aa12a0d6983c571d256cc64385154f36ed59d3407a`) | `09cfd764` + **`mhi_pci_generic.ko` `c9cb541b`** (ch100 `MHI_DB_BRST_DISABLE`) + `rmnet.ko` `4e03a03a` | `b6adc329` (factory) | `202fbf62` (stock) | **FAIL (`REGRESSION` 2026-12-09 17:05)**: `opporeserve5` slot 3 proved `106.374s mdm_errfatal` followed by `108.911s` system freeze (`MHI_DB_BRST_DISABLE` on ch100 rejected). Roll back to `1eab01c0`. |
| **Previous (F-a)** | `fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209/vendor-fa-rmnet-uapi.img` | `1eab01c0aca3cbe1...fb0a3114c1` (`1eab01c0aca3cbe19d9ba6bc4fa23da5959f3a408d3b4443040e5cfb0a3114c1`) | `09cfd764` (hardened Stage1b) + `mhi_pci_generic.ko` `06ef2cf1` (r5) + **`rmnet.ko` `4e03a03a`** (F-a: 4.19↔5.15 `IFLA_RMNET_FLAGS` bit translation) | `b6adc329` (factory) | `202fbf62` (stock) | **G0/G1/G2(600-pkt @20ms)/G5 PASS; G2(2ms burst / video) FAIL**: 20ms 600/600 PASS, 2ms burst & video freeze (`0 unexpected TRE` -> H1 rejected). |
| **Previous (F3a-r5, H2 rejected)** | `fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209/vendor-f3a-r5-nodbbrst.img` | `a250fc52f247f6c7...ab8af51dba` (`a250fc52f247f6c7607897eed868cf0b76a2000e22ff58776b7616ab8af51dba`) | `09cfd764` (hardened Stage1b) + **`mhi_pci_generic.ko` `c9cb541b`** (F3a-r5: `modem-r5` base, ch100 `MHI_DB_BRST_DISABLE`) | `b6adc329` (factory) | `202fbf62` (stock) | **G0/G1/G5 PASS (0 errfatal); G2 FAIL (`VERIFIED` 2026-12-09 16:19)**: **H2 `REJECTED`** — `rmnet_mhi0` TX still froze at 71 pkts; `QMI_WDS`/`DSD` timed out (`rc=-3`) 8 s before `DATA_STALL`. |
| **DO NOT FLASH (r4 base bug)** | `fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209/vendor-f3a-nodbbrst.img` | `70c09971ddb47e70...9bb86daf31` (`70c09971ddb47e70ba847ccc3d2db3e5a6efa342281773c15536939bb86daf31`) | `09cfd764` + `mhi_pci_generic.ko` `c82b7915` (**wrong `r4` base** with `ev8 client_managed=true`) | `b6adc329` (factory) | `202fbf62` (stock) | **G1 FAIL (`REGRESSION`)**: `rmnet_mhi0` never created (`ev8 client_managed=true` from r4 base); replaced by `a250fc52`. |
| **Previous (Hardened Stage1b)** | `fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209/vendor-hardened-stage1b.img` | `d3314b0f910175d3...4b0c3986` (`d3314b0f910175d309ef09746f04fb79b6555c42613d5b8ea5315daa4b0c3986`) | `09cfd764` (537,128 B, hardened Stage1b: in-band ACK only, `tx_ctl_fallback=0`, commit `be1695ea4`) | `b6adc329` (factory) | `202fbf62` (stock) | **G0/G1/G5 PASS (0 errfatal); G2 FAIL (`REPRODUCED`)**: STILL hits exact 512-TRE UL ring stall (`Sent 568 - mhi_tx 56 = 512`, `backlog 397p`) despite `tx_inband_ack=11==rx_dfc_ind=11` and `rx_ind_grant_bytes=4.6MB`. |
| **Diagnostic Baseline (Stub)** | `fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209/vendor-stub-test.img` | `6cf8044f504b14d1...cff58d51` (`6cf8044f504b14d18677c4f494f393fdf1b22e18cd53a7235cf5eb82cff58d51`) | `b2c35591` (288,712 B, discard-only stub, no debugfs) | `b6adc329` (factory) | `202fbf62` (stock) | **G1 PASS; G2 FAIL** (0 errfatal, but 512-TRE UL ring stalls under real traffic → WDS `rc=-3` deadlock; unusable for daily data) |
| **Safe Rollback (Wi-Fi Verified)** | `fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209/vendor-restored-shipped.img` | `52dca9f87a1a70b3...2b13e69e6` (`52dca9f87a1a70b3244ecfd46cde8cc5e83c98d30d0993cf9fc777d2b13e69e6`) | `7f3b1923` (stage1 ctl ACK) | `b6adc329` (factory) | `202fbf62` (stock) | **G1 PASS + Wi-Fi VERIFIED**; known risk: off-spec ctl ACK (`7f3b1923`) linked to spontaneous `mdm_errfatal` on Wi-Fi off |
| **DO NOT FLASH (Regression)** | `fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209/vendor-merged-wifi2.img` | `36a3b547734c3599...80c673e8` (`36a3b547734c35997f3aa0a625563a9e9a39c9bba43f270047e80c673e812fea`) | — | `a9e57efc` (rebuilt OP11 A16) | — | **G1 FAIL (`REGRESSION`)**: boots to logo then wedges at CNSS FW powerup / post-ready HDD init |

---

## 2. Active & Rollback `boot.img` Lineage

| Role | Image File | SHA256 | Key Contents & Verdict |
|---|---|---|---|
| **CURRENT (On Device, backed up)** | `/dev/block/by-name/boot` (`/sdcard/boot_backup_20261210.img`) | `7b15d71085c1aaff12ce398b3c7a019ad3bba12b4d47a0256d9ff3273d07ac73` | Enforcing 5.15 kernel + MHI/display/voice baseline (backed up on `/sdcard/boot_backup_20261210.img` 2026-12-10). |
| **Previous Integrated** | `fx3_device_analysis/bringup-20261207/display-wrptr-20261208/boot52-merged/boot-integrated-52-dce-wait.img` | `d3e946c04588ccb1f909e7db70c62707e04dcc5ffba89b27168d79f5e3b43afb` | Enforcing 5.15 kernel + WRPTR 0004 display fix + voice merge. Display verified in dialer; AOD→`adb reboot` still wedges. |
| **Previous Integrated** | `fx3_device_analysis/bringup-20261207/display-wrptr-20261208/boot51-merged/boot-integrated-51-display-voice.img` | `0268dc3f3fd14d3a485a6272942583d6a4d70c49fce17fed51c258ddaf2c7d59` | Display + voice merge prior to `dce-wait`. |
| **Display Rollback** | `fx3_device_analysis/bringup-20261207/display-lp1-deadlock-20261208/boot48b-seamless/boot-integrated-48b-seamless.img` | `68f24756f8aa8f63dcc716414548c9597bb187069a5d53fb80355756fb0dabc6` | Seamless + 0001/0002 display candidate; AOD off/on OK. |
| **Voice Diagnostic** | `fx3_device_analysis/bringup-20261207/voice-audio-20261208/boot47-voice-hostless/boot-integrated-47-voice-hostless.img` | `7be6bd76cff140ec40ed72905a80a79e96963e9e` (verify before use) | `VoiceMMode1` hostless test (patch not hit in dial test). |

---

## 3. Required Device Test Record Template

Every device test report must start with:

```text
Test ID:
Source Commit:
Boot Image SHA256:
Vendor Image SHA256:
Key Module SHA256s (fx3_rmnet_ctl / qca_cld3_wlan / ...):
Boot Method: physical cold boot | recovery->fastbootd->reboot
Gates Run: G0 / G1 / G2 / G3 / G4 / G5 / G6
Result: PASS | FAIL | INCONCLUSIVE
Evidence Path:
```
