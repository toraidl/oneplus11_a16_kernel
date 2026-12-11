# OnePlus 8T (KB2000 / kebab) 5.15 Bring-Up — Project State

> **Scope**: OnePlus 8T (`KB2000` / `OnePlus8T_CH` / `kebab`, Project `19805`, SM8250 Kona + SDX55M + QCA6390), ColorOS 17 (`KB2000_17.0.2.301(CN01)`, Android 17), SELinux `Enforcing`, A/B slots (`boot_a`/`boot_b`).
> **Unified Kernel Repo**: `/home/bruce/kernel_sm8250_5.15` (`git@github.com:toraidl/kernel_sm8250_5.15.git`, `OPLUS_TARGET=kebab`).
> **Isolation**: Strictly isolated from OPPO Find X3 (`fx3_device_analysis/` and root `PROJECT_STATE.md`).

- **Last updated**: 2026-12-11 14:50 CST
- **Current device state**: **Android 17 / ColorOS 17 Home & Lockscreen ONLINE** (`50a390b0`, `fastboot boot` of `boot-kebab-v55-pure.img` `16726fa1…`, `5.15.197-o-g5f6c469e916c-dirty`, SELinux `Enforcing`, `sys.boot_completed=1`, `service.bootanim.exit=1`, zero partition writes; stock rollback `boot_ksu.img` `d7f31ee8…` intact on host).
- **First-boot strategy**: `fastboot boot` only (non-destructive, zero partition writes until Gate 1–3 verified)

---

## 1. Evidence & State Legend

- **Evidence grade**: `VERIFIED` | `REPRODUCED` | `HYPOTHESIS` | `REJECTED` | `REGRESSION`
- **Lifecycle state**: `NOT-STARTED` → `DISCOVERED` → `PATCHED` → `BUILD-PASSED` → `BOOT-PASSED` → `FEATURE-PASSED` → `REGRESSION-PASSED` → `INTEGRATED`

---

## 2. Subsystem Bring-Up Matrix

| Subsystem | State | Grade | Shared with Find X3? | Notes & Open Items |
|---|---|---|---|---|
| **Stock Baseline & DTB/DTBO Extraction** | `VERIFIED` | `VERIFIED` | Board-specific | `boot_ksu.img` (`d7f31ee8…`) `dtb[9]` (`kona v2.1 SoC 19805`) + `dtbo_ksu.img` (`57d79aa1…`) `dtbo[3]` (`kona MTP 19805`, `0x4d5d`) verified. |
| **Crash Capture (`kernel_log` / `sde68`)** | `FEATURE-PASSED` | `VERIFIED` | **Shared `.ko`** | `oplus_kmsg_wb.ko` (`kernel_sm8250_5.15@2f426ff3a`) auto-probes `oplusreserve5 -> opporeserve5 -> kernel_log`. Compiled with `clang-r450784e` (Strict CFI + ThinLTO). Verified across v26–v55 runs. |
| **4.19 → 5.15 DT Migration (`dt_migrate.py`)** | `FEATURE-PASSED` | `VERIFIED` | Shared tool | R00–R13 complete (`kernel_sm8250_5.15@08d8c3639`): RPMh `channel@0`, DISP_HF_AXI, `sde-reg-bus` flatten, QMP PHYs, `apps-smmu`, `dma_dev`, R10 ADC channel pruning, R11 `qcom,msm-probe-core-init`, **R12 GPU** (`nvmem-cells` strip, `qcom,level` from `gpu-opp-table_v2`, `kgsl-iommu` `vddcx-supply`), **R13 ADSP APRv2** (`apr-service@{3,4,7,8,9,a,b,c,d}` under `qcom,apr_tal_rpmsg`). `pack_boot.py@a896eb8d7` appends `#BOOTCONFIG` (`kernel.firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image,/odm/firmware`) + `bootconfig` cmdline gate. |
| **Core Boot / SELinux Enforcing (`v39`..`v55-pure`)** | `FEATURE-PASSED` | `VERIFIED` | Shared `Image` | Pure stock `/init`, SELinux `Enforcing`, zero partition writes. `v39-pure` solved automatic USB/ADB; `v47-pure` lit bootanimation; **`v51-pure` (`30596e20…`)** reached full `sys.boot_completed=1` Lock Screen / Launcher; **`v55-pure` (`16726fa1…`)** runs stably (`uptime >11 min`, normal `com.android.launcher/.Launcher`, GPU/Display/Audio/Touch/PowerKey/Charging all online). |
| **USB / ADB (`a600000.dwc3` + `usbpd`)** | `FEATURE-PASSED` | `VERIFIED` | Shared `.ko` | Automatic ADB bring-up in Enforcing (`+51–73 s`) via R11 `qcom,msm-probe-core-init` + `usbpd.ko` IIO tolerance + `dwc3-msm.ko` peripheral attach (`v39-pure`..`v55-pure`). |
| **GPU (`Adreno 650` / `msm_kgsl.ko`)** | `FEATURE-PASSED` | `VERIFIED` | **100% Shared** | `v46-pure` (R12) bound `3d00000.qcom,kgsl-3d0`, `kgsl-iommu`, `adreno-a6xx-gmu` and created `/dev/kgsl-3d0`; `v47-pure` (`#BOOTCONFIG` `firmware_class.path`) resolved `a650_sqe.fw` `-ENOENT`, completing `FX3_KGSL` first_boot. |
| **Display (`AMB655X` 1080×2400 60/120Hz DSC)** | `FEATURE-PASSED` | `VERIFIED` | **100% Shared** | `msm_drm.ko` + `qseecom.ko` (Find X3 r5) + `v47-pure` bootconfig: `/dev/dri/card0`, `SurfaceFlingerAIDL`, 1080×2400 60/120Hz `Display State=ON` verified (`v47`–`v55`). Open check: verify panel backlight control (`mBrightness=0.0` observed in `v54` dumpsys). |
| **Audio (`2x TFA9874` + `WCD938x` + `ADSP/CDSP`)** | `FEATURE-PASSED` | `VERIFIED` | **Shared `.ko`** | Resolved in `v48`–`v51`: (1) R13 added `apr-service@3..d`; (2) `fx3_cdsp_boot.ko` (`boot-v50`/`boot-v51`) uses GKI `android_rvh_override_creds` (`fsuid/fsgid=1000`, keeping `u:r:kernel:s0`) to bypass `-EACCES` on 8T's `0550/0440` `uid=1000` `/vendor/firmware_mnt`, bringing up ADSP+CDSP and all 14 `rpmsg` channels; (3) `sanitize_sound_mbhc_dt()` strips `oplus,mbhc-use-usbc-detect` when `io-channel-names` is absent. Result: `kona-asoc-snd` bound, **61 `/dev/snd/*` nodes** (`controlC0`, `pcmC0D*`, `comprC0D*`, `hwC0D1000`), `SoundTrigger` loop cleared. |
| **Touch (`Synaptics S3908` @ `9-004b`)** | `FEATURE-PASSED` | `VERIFIED` | **Shared `.ko`** | `v52`–`v53` (`5b051a5f…`): staged 10-module 5.15 touch chain (10/10 ABI PASS) + rebuilt `oplus_bsp_tp_custom.ko` (`8/8` export CRCs matched) adding `19805` / `oplus20828` / `amb655x` to `tp_judge_ic_match()` & `tp_judge_ic_match_commandline()`. `9-004b -> synaptics-s3908`, `/dev/input/event1` (`touchpanel`, 1078×2398) & `event2` (`touchpanel_kpd`) active. |
| **Power Key (`qpnp_pon`)** | `FEATURE-PASSED` | `VERIFIED` | **100% Shared** | `v54-pure` (`df1a4738…`): added `qpnp_power_on.ko`; all 4 PMIC `power-on@800` nodes bound, `/dev/input/event3` (`qpnp_pon`, `KEY_POWER` + `KEY_VOLUMEDOWN`) registered. |
| **Charging / Fuel Gauge (2S 65W)** | `FEATURE-PASSED` | `VERIFIED` | **Shared `.ko`** | `v55-pure` (`16726fa1…`): integrated `oplus_bq28z610_bms.ko` + `qpnp-smb5-main.ko` + `oplus_fastchg.ko`. All 4 I2C charging ICs bound (`8-005c` `oplus-mp2650-charger`, `10-0055` `oplus-bq28z610-bms`, `10-0068` `oplus-da9313-divider`, `10-000a` `oplus-rk826-fastcg`); `dumpsys battery` reports real telemetry (`level=100`, `voltage=4356 mV`, `temp=32.7°C`, `USB powered=true`, `PlugType=2`), exiting `SuperPowerSaveModeLauncher` to normal `Launcher`. Open: test 65W Warp/SuperVOOC AC fast charge. |
| **Wi-Fi / BT (`QCA6390` + `998000` FIFO UART)** | `NOT-STARTED` | — | **100% Shared** | Same PCIe RC0 + `cnss2.ko`/`qca_cld3_wlan.ko` + `msm_geni_serial` + `btpower.ko` stack as Find X3. |
| **5G Baseband (`SDX55M` + sw-QMAP / ESOC)** | `NOT-STARTED` | — | **100% Shared** | Inherit Find X3 `vendor-esoc-ssr-r2` baseline (`rmnet`, `mhi_pci_generic`, `netmgr_config.xml` sw-QMAP). |
| **Fingerprint (`Goodix G5/G6`, GPIO77 / PWR125)** | `NOT-STARTED` | — | **Shared `.ko`** | Stage `goodix_optical_fp.ko`; verify `G_OPTICAL_19805_G6_*` enum & `fps_hal` (`BiometricScheduler` currently retries `IBiometricsFingerprint/default`). |
| **Sensors (`SLPI glink-edge` + `oplus_sensor`)** | `NOT-STARTED` | — | **100% Shared** | Bring up `remoteproc2` (SLPI `5c00000.qcom,ssc`) + `oplus_sensor.ko` (`kona-19805-sensor.dtsi`). |
| **Alert Slider (`qupv3_se2_i2c` dual Hall)** | `NOT-STARTED` | — | OnePlus-specific | P2: port `oplus_tri_state_key.ko` under `OPLUS_FEATURE_TRI_STATE_KEY=yes`. |
| **Camera (`PM8008` + 6 DLKMs)** | `NOT-STARTED` | — | **Shared `.ko`** | `pm8008_*` DLKMs already built in Find X3; verify `kona-oem-camera-lemonades_t0.dtsi`. |

---

## 3. Milestone Boot Image Ledger (`boot-kebab-v46`..`v55-pure`)

| Version | SHA-256 (prefix) | Key Delta | On-Device Outcome (`50a390b0`, Enforcing) |
|---|---|---|---|
| `v46-pure` | `fbaaa936…` | `dt_migrate.py` R12 GPU + FX3 r5 `msm_drm`/`qseecom` | `kgsl-3d`/`kgsl-iommu`/`gmu` bound, `/dev/kgsl-3d0` created; blocked on `a650_sqe.fw` `-2` |
| `v47-pure` | `34b07576…` | `pack_boot.py` `#BOOTCONFIG` (`firmware_class.path`) | GPU first_boot PASS, `SurfaceFlingerAIDL` registered, 1080×2400 bootanimation lit; blocked on no soundcard |
| `v48-pure` | `33c0984d…` | `dt_migrate.py` R13 (`apr-service@3..d`) | APR DT ready; `/sys/bus/rpmsg/devices/` still empty due to `/vendor/firmware_mnt` DAC `-13` |
| `v49-pure` | `3490c293…` | `fx3_cdsp_boot.ko` outer `override_creds` | Still `-13` (`_request_firmware()` internally resets cred via `prepare_kernel_cred(NULL)`) |
| `v50-pure` | `3fa9a26c…` | `fx3_cdsp_boot.ko` `android_rvh_override_creds` (`fsuid=1000`) | ADSP+CDSP booted, 14 `rpmsg` channels + Bolero/WCD938x bound; `sound` blocked on missing `usb_typec_mode` IIO |
| `v51-pure` | `30596e20…` | `fx3_cdsp_boot.ko` `sanitize_sound_mbhc_dt()` | `kona-asoc-snd` bound, 61 `/dev/snd/*` nodes, **`sys.boot_completed=1` Lock Screen / Launcher reached** |
| `v52-pure` | `4364870d…` | Added 10-module 5.15 touch chain | All 10 `.ko` loaded; `synaptics-s3908` unbound (`tp_judge_ic_match` hardcoded to FX3 `20061`) |
| `v53-pure` | `5b051a5f…` | Rebuilt `oplus_bsp_tp_custom.ko` (`19805`/`oplus20828`/`amb655x`) | `9-004b -> synaptics-s3908`, `/dev/input/event1` (`touchpanel` 1078×2398) working |
| `v54-pure` | `df1a4738…` | Added `qpnp_power_on.ko` | 4 PMIC `power-on@800` bound, `/dev/input/event3` (`qpnp_pon` `KEY_POWER`) working |
| `v55-pure` | `16726fa1…` | Integrated 2S 65W charging stack (`bq28z610` + `smb5` + `fastchg`) | All 4 charging ICs bound, real battery level/voltage/temp, normal `Launcher` active |

---

## 4. Active Queue

1. **P0 — Consolidate `v55` shared modules into `pack_boot.py` / `out/shared-ko/`**: Sync `fx3_cdsp_boot.ko` (`v51`), `oplus_bsp_tp_custom.ko` (`v53`), `qpnp_power_on.ko` (`v54`), and `oplus_bq28z610_bms`/`qpnp-smb5-main`/`oplus_fastchg` (`v55`) into the reproducible build pipeline so `./build.sh` reproduces `v55-pure` cleanly.
2. **P1 — Display Backlight & Power Verification**: Verify brightness slider / sysfs backlight path (`mBrightness=0.0` seen on `v54`) and 65W AC fast charging on `v55-pure`.
3. **P1 — Wi-Fi / BT (`QCA6390`) & Sensors (`SLPI` + `oplus_sensor`)**: Stage Find X3-verified `cnss2`/`qca_cld3_wlan`/`btpower` and enable `remoteproc2` (SLPI) boot in `fx3_cdsp_boot.ko` (`rvh_override_creds`).
4. **P1 — Fingerprint (`Goodix G5/G6`)**: Stage `goodix_optical_fp.ko` to clear `BiometricScheduler` `IBiometricsFingerprint/default` retries and verify optical UDFPS.
5. **P1 — 5G Baseband (`SDX55M`) & Gate 2 Crash Infrastructure**: Port Find X3 `vendor-esoc-ssr-r2` modem stack + `llkd.rc` / `kernel_log` (`sde68`) snapshot collector.
6. **P2 — Camera (`PM8008` + 6 DLKMs) & Alert Slider (`oplus_tri_state_key.ko`)**: Complete remaining board-specific peripherals before moving from `fastboot boot` to persistent partition integration.
