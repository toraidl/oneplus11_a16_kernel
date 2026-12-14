# OnePlus 8T (KB2000 / kebab) 5.15 Bring-Up — Project State

> **Scope**: OnePlus 8T (`KB2000` / `OnePlus8T_CH` / `kebab`, Project `19805`, SM8250 Kona + SDX55M + QCA6390), ColorOS 17 (`KB2000_17.0.2.301(CN01)`, Android 17), SELinux `Enforcing`, A/B slots (`boot_a`/`boot_b`, `vendor_a`).
> **Unified Kernel Repo**: `/home/bruce/kernel_sm8250_5.15` (`git@github.com:toraidl/kernel_sm8250_5.15.git`, `OPLUS_TARGET=kebab`).
> **Isolation**: Strictly isolated from OPPO Find X3 (`fx3_device_analysis/` and root `PROJECT_STATE.md`).

- **Last updated**: 2026-12-14 10:35 CST
- **Current device state**: **Android 17 / ColorOS 17 Persistent `boot_a` + `vendor_a` Baseline ONLINE** (`50a390b0`, `5.15.197-o-g5f6c469e916c-dirty`, SELinux `Enforcing`, `sys.boot_completed=1`, zero KSU modules required for core `s2idle`/NFC/charging):
  - **Active `boot_a` (Committed Baseline `bef65343b`, flashed & readback-verified)**: `out/sm8250-s2idle-baseline-20261213/boot-kebab-5.15-smb5-mp2650-otg-20261214.img` (`a5d1ef9701ac3651…`, `84,156,416 B`, `#BOOTCONFIG` `612 B`; stock rollback `boot_ksu.img` `d7f31ee8…` preserved on host).
  - **Active `vendor_a` (Committed Baseline `b93db2c82`, Gate G0 & 182-Module ABI PASS)**: `out/sm8250-s2idle-baseline-20261213/vendor-kebab-5.15-s2idle-20261213.img` (`a873a324dad877f9…`, `904,421,376 B`; stock rollback `vendor-kebab-stock-17.0.2.301-rollback.img` `dfecfc049f9b1ca5…` preserved).
- **Unified repo HEAD**: `kernel_sm8250_5.15@7231617de` (`main` ahead of `origin/main` by 4 commits, working tree has 5 uncommitted lines of `oplus,project-id` fallback in `tools/sm8250/dt_migrate.py`; dual-device source migration lane `topic/sm8250-build@e0e25f48f` paused per `docs/sm8250-migration/CONTINUE.md`).
- **Uncommitted experimental artifacts**: 7 later kebab images on disk in `out/sm8250-s2idle-baseline-20261213/` (`cpuidle`, `panel-event` boot/vendor, `smb5-fix`, `otg-v2`, `fastboot`, `fastboot-v2`) and `sm8250_usb_otg_fixes_20261213/` / `sm8250_515_opt/` are **NOT** baselines (see §5).

---

## 1. Evidence & State Legend

- **Evidence grade**: `VERIFIED` | `REPRODUCED` | `HYPOTHESIS` | `REJECTED` | `REGRESSION`
- **Lifecycle state**: `NOT-STARTED` → `DISCOVERED` → `PATCHED` → `BUILD-PASSED` → `BOOT-PASSED` → `FEATURE-PASSED` → `REGRESSION-PASSED` → `INTEGRATED`

---

## 2. Subsystem Bring-Up Matrix

| Subsystem | State | Grade | Shared with Find X3? | Notes & Open Items |
|---|---|---|---|---|
| **Stock Baseline & DTB/DTBO Extraction** | `VERIFIED` | `VERIFIED` | Board-specific | `boot_ksu.img` (`d7f31ee8…`) `dtb[9]` (`kona v2.1 SoC 19805`) + `dtbo_ksu.img` (`57d79aa1…`) `dtbo[3]` (`kona MTP 19805`, `0x4d5d`) + stock `KB2000_17.0.2.301` `vendor.img` (`dfecfc04…`) verified byte-identical to live `50a390b0`. |
| **Crash Capture (`kernel_log` / `sde68`)** | `FEATURE-PASSED` | `VERIFIED` | **Shared `.ko`** | `oplus_kmsg_wb.ko` (`kernel_sm8250_5.15@2f426ff3a`) auto-probes `oplusreserve5 -> opporeserve5 -> kernel_log`. Compiled with `clang-r450784e` (Strict CFI + ThinLTO). Verified across `v26`–`v58`. |
| **4.19 → 5.15 DT Migration (`dt_migrate.py`)** | `FEATURE-PASSED` | `VERIFIED` | **Shared tool** | R00–R13 + `v57`/`v58` universal rules: RPMh `channel@0`, DISP_HF_AXI, `sde-reg-bus` flatten, QMP PHYs, `apps-smmu`, `dma_dev`, R10 ADC pruning, R11 `qcom,msm-probe-core-init`, R12 GPU, R13 ADSP APRv2, **R06 CNSS2** (strip `qcom,converged-dt`/`qcom,cmd_db_name`, add `cnss-enable-self-recovery` + PCIe0 `qcom,config-recovery`), **R08 Camera 5.15** (`qcom,cam-sync`, 4-clk `camcc`, 7-clk `cam-cpas` + ICC, `cam_smmu` labels, `num-icp=1`, disable `cpas-cdm1/2`), **MDP** (`qcom,sde-qseed-sw-lib-rev="qseedv3lite"` + paired `qcom,sde-highest-bank-bit=<0x00 0x03>`), **SLPI** full `glink-edge` copy from `/soc/qcom,glink/dsps`. `fdtoverlay` PASS with untouched `dtbo.3.dtbo`. |
| **Dual-Partition Boot/Vendor 5.15 Split (`vendor-5.15-s2idle-20261213`)** | `FEATURE-PASSED` | `VERIFIED` | **Shared layout** | Zero-regression EROFS repack (`-zlz4hc,12 -C16384`), Gate G0 PASS (`3,081` fs_config + `3,082` file_contexts `regressions=0`, `same_process_hal_file=302`, `vendor_qti_init_shell_exec=14`, `vendor_firmware_file=61`, `vendor_modinstall-sh_exec=1`). Stages **45** late `.ko` in `/vendor/lib/modules/5.15/` loaded natively via `vendor_modprobe.sh` + `init.sm8250-5.15.rc` (adds `smp2p_sleepstate`, `sm8250_bt_wakeup_fix`, `sm8250_cnss_s2idle_fix`, `nxp-nci`, updates `fx3_mhi_net` & `camera.ko`), plus WoW `WCNSS_qcom_cfg.ini`, sw-QMAP v1 `netmgr_config.xml`, `init.class_main.sh` qcrild defer, and `fstab.qcom` `0444/0555`. Total **182** ABI-verified modules (`137` boot + `45` vendor, `0` missing, `0` CRC mismatch). |
| **Core Boot / SELinux Enforcing (`v39`..`20261214`)** | `FEATURE-PASSED` | `VERIFIED` | **Shared `Image`** | Pure stock `/init`, SELinux `Enforcing`, `sys.boot_completed=1`, persistent `boot_a` + `vendor_a` flashed. Open P1: boot time ~119–139 s due to repeated `reserve.img` mount (~44 s) in `init.target.rc` (`ISSUES_20261212.md §4`). |
| **USB / ADB / OTG (`a600000.dwc3` + `usbpd` + `MP2650`)** | `FEATURE-PASSED` | `VERIFIED` | **Shared `.ko` (2S OTG DT-gated)** | `usbpd.ko` (`7e0ff44a`, auto-binds 14 `qpnp-smb5` IIO channels via sibling scan across `soc:discrete_charger`) + clean `dwc3-msm.ko` (`4d022ed6`, removed forced peripheral attach) restore dynamic role switching and `DWC3` LPM (`runtime_status=suspended`, `wakeup_active=0`). Patches `0004`+`0005` (`bef65343b`) route 2S OTG 5V boost to `oplus_mp2650` (skipping PM8150B `DCDC_CMD_OTG_REG`), eliminating the 244 ms OTG hard lockup. **Open**: re-verify 5V VBUS & `xhci` enumeration with a standard 5.1kΩ Rd Type-C OTG peripheral. |
| **GPU (`Adreno 650` / `msm_kgsl.ko`)** | `FEATURE-PASSED` | `VERIFIED` | **100% Shared** | R12 + `#BOOTCONFIG` `firmware_class.path`: `kgsl-3d0`/`kgsl-iommu`/`adreno-a6xx-gmu` bound, `/dev/kgsl-3d0` active. |
| **Display (`AMB655X` 1080×2400 60/120Hz DSC, Brightness & Blur)** | `FEATURE-PASSED` | `VERIFIED` | **Shared `.ko`** | **`v58-pure` (`msm_drm.ko` `25992fc0…`, user-verified on device)**: (1) **Manual brightness slider flicker RESOLVED** — universal SM8250 `DSI_BACKLIGHT_DCS && bl_max_level > 0xff -> bl_inverted_dbv=true` (MSB-first `0x51` wire order); (2) **Notification-shade left/right blur split & right-half color distortion RESOLVED** — MDP `qcom,sde-qseed-sw-lib-rev` & paired `qcom,sde-highest-bank-bit` in `dt_migrate.py`, plus `sm8250_vig_multirect=0` in `sde_hw_catalog.c`. Retains all 14 `fp-ofp-r5` display/FOD patches. |
| **Audio (`2x TFA9874` + `WCD938x` + `ADSP/CDSP`)** | `FEATURE-PASSED` | `VERIFIED` | **Shared `.ko`** | `fx3_cdsp_boot.ko` (`rvh_override_creds` + `sanitize_sound_mbhc_dt()`) + R13 `apr-service@3..d`: ADSP+CDSP online, 14 `rpmsg` channels, `kona-asoc-snd` bound, 61 `/dev/snd/*` nodes. |
| **Touch (`Synaptics S3908` @ `7-004b`)** | `FEATURE-PASSED` | `VERIFIED` | **Shared `.ko`** | 10-module 5.15 touch chain baked into `vendor_a` with universal `oplus_bsp_tp_custom.ko` (`19805`/`oplus20828`/`amb655x`). `synaptics-s3908` bound, `/dev/input/event2` (`touchpanel`) & `event3` (`touchpanel_kpd`) working. |
| **Power Key (`qpnp_pon`)** | `FEATURE-PASSED` | `VERIFIED` | **100% Shared** | `qpnp_power_on.ko` in `vendor_a`: 4 PMIC `power-on@800` bound, `/dev/input/event4` (`qpnp_pon`) working. |
| **Charging / Fuel Gauge (2S 65W SuperVOOC)** | `FEATURE-PASSED` | `VERIFIED` | **Shared `.ko` (2S DT-gated)** | `qpnp-smb5-main.ko` (`7963eab4`, `0004` clears `PD_SUSPEND_SUPPORTED_VOTER` leak + exports `smb5_register_ext_otg_ops`) + `oplus_fastchg.ko` (`49bc11c2`, `0005` 2S MP2650 OTG boost) + `oplus_bq28z610_bms.ko`. **Live 65W SuperVOOC VERIFIED (2026-12-14)**: after USB-PD unplug, original 80W charger triggered 65W fast charge continuously for 8 min (`SOC 58% -> 72%`, `ui_mw=65000`, `ChargerTechnology=3`, `vbus=8600 mV`, `vpack=8633 mV`, `c1/c2 diff=7 mV`, `rk826 wdt=0`). |
| **Fingerprint (`Goodix G5/G6` Optical FOD)** | `INVESTIGATING` | `REPRODUCED` | **100% Shared** | `goodix_optical_fp.ko` (`673fb95f…`) + `qseecom.ko` (`75b6280e…`) + `msm_drm.ko` FOD notifier baked; **regression tracked (`ISSUES_20261212.md §4`)**: `vendor.fingerprint.cali=1`, but `dumpsys fingerprint` later reported `mFingerprintEnabled=false` (`persist.sys.gaia.fingerprint_dev_init_fault=3`). Needs root-cause check and live enrollment re-verification. |
| **Wi-Fi / BT (`QCA6390` + `998000` FIFO UART)** | `FEATURE-PASSED` | `VERIFIED` | **100% Shared** | Baked `sm8250_cnss_s2idle_fix.ko` (`1b21899b`), `sm8250_bt_wakeup_fix.ko` (`f24856e0`, `hs_uart_wakeup=0` with healthy BT HAL), and `WCNSS_qcom_cfg.ini` (`gEnableLpassSupport=0, gSuspendMode=2, gRuntimePM=0` — `cddc8bcf`/`e0226e5e`). Screen-off WoW keep-alive verified (`0%` ping loss over 179 `s2idle` cycles, zero `Deauth`). |
| **5G Baseband (`SDX55M` + sw-QMAP / ESOC)** | `FEATURE-PASSED` | `VERIFIED` | **100% Shared** | `remoteproc3=running`, 32 MHI devices, `Q_V1_P14`, sw-QMAP v1 `netmgr_config.xml`, baked `fx3_mhi_net.ko` (`41636b6b`, PM notifier). **Open P1**: long-run standby log (2026-12-13) still showed `0002:01:00.0 pci_pm_suspend -16` (1,414–2,465 events), `mhi1` in `DISABLE/RESET`, and `gcc_pcie_2_*` clocks held on; also pending live SIM data/voice regression. |
| **Sensors & Auto-Brightness (`SLPI` + `oplus_sensor`)** | `FEATURE-PASSED` | `VERIFIED` | **100% Shared** | Resolved in `v59` + `kernel_sm8250_5.15@7231617de` (fixed SLPI IPCC mailbox contention and enabled SLPI FastRPC PDR). Baked `smp2p_sleepstate.ko` (`108c2e89`) in `vendor-kebab-5.15-s2idle-20261213.img` eliminated the 200 ms `glink-native-slpi`/`qrtr_ws` wake storm in short sleep tests. **Open P2**: long-run 5h14m standby still showed high `glink-native-slpi` / `qrtr_ws` event counts. |
| **Camera (`PM8008` + 6 DLKMs + `LC898124` OIS)** | `FEATURE-PASSED` | `VERIFIED` | **Shared `.ko` (OIS sensor-gated)** | Resolved in `v60`/`v61` (`oplus,project-id` propagation + 8T `camera.ko`) and `0003-cam-ois-lc898124-sm8250-fix.patch` (`camera.ko` `732bead8` baked in `vendor-kebab-5.15-s2idle-20261213.img`). Smooth preview and capture verified on device with zero OIS stall. |
| **Deep Sleep (`s2idle`) & Standby Power** | `FEATURE-PASSED` (stability) / `INVESTIGATING` (power) | `VERIFIED` | **100% Shared** | **Stability CLOSED (2026-12-13)**: `arm_smmu` retention v2 (`0b918bdb`) + `sm8250_cnss_s2idle_fix` + `WCNSS` WoW + `smp2p_sleepstate` + `sm8250_bt_wakeup_fix` + `fx3_mhi_net` PM notifier verified to **5,926 consecutive `s2idle` cycles** (0 freezes, 0 reboots, empty `wake_lock`), wakeup rate cut **98.8%** (20.2–26.8 s continuous sleep). **Standby Drain P0 OPEN (~4.4%/h, 2106 mAh / 22h45m)**: 4 root causes verified — (P0) `cpuidle/current_driver=none` (4.19 `qcom,lpm-levels` DTB lacks 5.15 PSCI `idle-states`/`domain-idle-states` + `qcom_stats`); (P1) QCA6390 pinned in L0/M0 & PCIe0/2 clocks always on; (P1) `mhi1` `-16` failures; (P2) `vendor.msm_irqbalance` 5 s crash loop. |
| **Alert Slider (`qupv3_se2_i2c` dual Hall)** | `FEATURE-PASSED` | `VERIFIED` (KSU module) | OnePlus-specific | Built and verified via `/data/adb/modules/kebab-trikey-fix/` (`oplus_bsp_tri_key.ko` + `oplus_bsp_ist_up/down.ko`, `/proc/tristatekey/tri_state=2` auto-loads on boot). Pending bake into persistent `vendor_a` / kernel source tree. |
| **NFC (`SN100T` @ `i2c@984000 0x28`)** | `FEATURE-PASSED` | `VERIFIED` | **100% Shared** | SM8250-universal `sm8250_nfc_nq_nci/nxp-nci.ko` (`2c905c2c`, committed `b354119e5`) baked into `vendor-kebab-5.15-s2idle-20261213.img`. Live verified: `/dev/nq-nci` (`nfc:nfc nfc_device`), all 5 `lshal` NFC interfaces online, `dumpsys nfc` `mState=on`, `svc nfc disable/enable` PASS. |

---

## 3. Milestone Boot & Vendor Image Ledger (`v46`..`20261214`)

| Artifact / Version | SHA-256 (prefix) | Key Delta | On-Device Outcome (`50a390b0`, Enforcing) |
|---|---|---|---|
| `boot-kebab-v46-pure.img` | `fbaaa936…` | `dt_migrate.py` R12 GPU + FX3 r5 `msm_drm`/`qseecom` | `kgsl-3d0`/`kgsl-iommu`/`gmu` bound, `/dev/kgsl-3d0` created; blocked on `a650_sqe.fw` `-2` |
| `boot-kebab-v47-pure.img` | `34b07576…` | `pack_boot.py` `#BOOTCONFIG` (`firmware_class.path`) | GPU first_boot PASS, `SurfaceFlingerAIDL` registered, 1080×2400 bootanimation lit |
| `boot-kebab-v48..v50-pure.img` | `33c0984d…`..`3fa9a26c…` | R13 APRv2 + `fx3_cdsp_boot.ko` `android_rvh_override_creds` (`fsuid=1000`) | ADSP+CDSP booted, 14 `rpmsg` channels + Bolero/WCD938x bound |
| `boot-kebab-v51-pure.img` | `30596e20…` | `fx3_cdsp_boot.ko` `sanitize_sound_mbhc_dt()` | `kona-asoc-snd` bound, 61 `/dev/snd/*` nodes, **`sys.boot_completed=1` Launcher reached** |
| `boot-kebab-v52..v53-pure.img` | `4364870d…`..`5b051a5f…` | 10-mod touch chain + universal `oplus_bsp_tp_custom.ko` (`19805`/`amb655x`) | `synaptics-s3908` bound, touchscreen working |
| `boot-kebab-v54-pure.img` | `df1a4738…` | Added `qpnp_power_on.ko` | 4 PMIC `power-on@800` bound, power key working |
| `boot-kebab-v55-pure.img` | `16726fa1…` | Integrated 2S 65W charging stack (`bq28z610` + `smb5` + `fastchg`) | All 4 charging ICs bound, real battery telemetry, exited `SuperPowerSaveModeLauncher`; soft-rebooted on missing `goodix_optical_fp.ko` |
| `boot-kebab-v56-pure.img` + `vendor-kebab-5.15-v1.img` | `af25c052…` + `ecb9383b…` | Slimmed boot (`mhi.ko` `83c95b11…`, moved 11 late `.ko` to `vendor_a`) + 38 `.ko` in `vendor_a` (Gate G0 PASS) | **Fingerprint & stability RESOLVED** (`/dev/goodix_fp`, `HAL deaths: 0`, `0` soft reboots); Wi-Fi/5G/SLPI/Camera still blocked on DT/`fstab`/`init.class_main.sh` |
| `boot-kebab-v57-pure.img` + `vendor-kebab-5.15-v2.img` | `feccb0f8…` + `b0fe25a6…` | `dt_migrate.py` R06 CNSS2 + R08 Camera 5.15 + `fx3_cdsp_boot.ko` SLPI + `vendor_a` `fstab.qcom` (`0444/0555`) & `init.class_main.sh` qcrild defer (Gate G0 PASS) | **Wi-Fi (`wlan0`), 5G Baseband (`remoteproc3=running`, 32 MHI, `Q_V1_P14`), and Camera kernel (`/dev/video0..1`, 27 subdevs) ONLINE** |
| `boot-kebab-v58-pure.img` (on `vendor-5.15-v2`) | `c8ea565c…` | `msm_drm.ko` (`25992fc0…`, universal DCS big-endian `0x51` DBV + VIG SOLO) + `dt_migrate.py` MDP QSEED3Lite/HBB pair + SLPI full `glink-edge` | **Brightness slider flicker & shade blur/color distortion RESOLVED**; SLPI & Camera HAL still open |
| `boot-kebab-v59-pure.img` | — | `dt_migrate.py` (`7231617de`): remove CDSP `glink-edge` contention + add `fastrpc-slpi-sensors-pdr` | **SLPI (`remoteproc2`) & sensors unlocked** |
| `boot-kebab-v60..v61-pure.img` + `vendor-kebab-5.15-v3.img` | `4ca1d9a2…` + `fd50923c…` | `oplus,project-id` DT propagation + 8T `camera.ko` + 41-module `vendor v3` (frozen sample in `docs/sm8250-migration/snapshot.json`) | **Camera HAL enumeration & preview ONLINE**; baseline used for `s2idle`/USB/OTG triage (`v62`) |
| `boot-kebab-v63-pure.img` (**DO NOT FLASH — REGRESSION**) | `97c885e6…` | Initial `usbpd` IIO bind (`usb_psy->dev.parent`) + clean `dwc3-msm` | **FAIL (`REGRESSION`)**: `soc:discrete_charger` reparenting hid SMB5 IIO → `-EPROBE_DEFER` UDC → `boot_monitor_service` reboot to Recovery at ~107 s |
| `boot-kebab-v64-pure.img` | `d8ce238c…` | `usbpd.ko` (`7e0ff44a`, sibling SMB5 IIO lookup) + clean `dwc3-msm.ko` (`4d022ed6`) | **First `s2idle` entry PASS** (`a600000.ssusb` LPM suspended, `wakeup_active=0`); exposed `cnss2` / `arm_smmu` / `hs_uart_wakeup` sleep lockups |
| `boot-kebab-5.15-s2idle-20261213.img` + `vendor-kebab-5.15-s2idle-20261213.img` | `0b163cca…` + `a873a324…` | Committed `b93db2c82` (zero KSU): `arm_smmu` retention v2 + `fx3_mhi_net` PM + `smp2p_sleepstate` + `sm8250_bt_wakeup_fix` + `sm8250_cnss_s2idle_fix` + `nxp-nci` + `camera.ko` OIS + WoW `WCNSS_qcom_cfg.ini` (Gate G0 + 182-mod ABI PASS) | **5,926 consecutive `s2idle` cycles (0 freeze)**, NFC PASS, Camera OIS PASS, WoW screen-off Wi-Fi 0% loss; long-run standby drain ~4.4%/h (`cpuidle=none`) |
| `boot-kebab-5.15-smb5-mp2650-otg-20261214.img` (**CURRENT `boot_a` BASELINE**, paired with `vendor` `a873a324…`) | `a5d1ef97…` | Committed `bef65343b`: `qpnp-smb5-main.ko` (`7963eab4`, `0004` clears `PD_SUSPEND_SUPPORTED_VOTER` + external OTG ops) + `oplus_fastchg.ko` (`49bc11c2`, `0005` 2S MP2650 OTG 5V boost), `#BOOTCONFIG` 612 B | **65W SuperVOOC fast charge VERIFIED** after USB-PD unplug (`SOC 58% -> 72%`, `ui_mw=65000`, 0 WDT); OTG plug 0 hard-lockup (standard Rd OTG device re-test pending) |

---

## 4. Active Queue

1. **P0 — Resolve ~4.4%/h Screen-Off Standby Drain (`cpuidle=none` + PCIe/MHI + `msm_irqbalance`)**:
   - Validate and integrate 5.15 PSCI `cpuidle` DTB (`sm8250_s2idle_fixes/patch_sm8250_cpuidle_dtb.py`) + `sm8250_sleep_stats` (`AOSD`/`CXSD` residency counters) from uncommitted test builds, verify `/sys/devices/system/cpu/cpu*/cpuidle/` binding and overnight drain drop.
   - Eliminate the `vendor.msm_irqbalance` 5 s spawn/exit/SIGKILL loop.
2. **P1 — Close Stability & Peripheral Regressions**:
   - Root-cause long-run `0002:01:00.0` (`mhi1`) `pci_pm_suspend -16` failures and `gcc_pcie_2_*` clock retention; evaluate QCA6390 L0/M0 idle power impact after `cpuidle` lands.
   - Re-verify 2S MP2650 5V OTG boost & `xhci` host enumeration with a standard 5.1kΩ Rd Type-C OTG peripheral (and audit uncommitted `sm8250_usb_otg_fixes_20261213/` & `otg-v2` `a5baddd7`).
   - Investigate Goodix FOD regression (`mFingerprintEnabled=false`, `persist.sys.gaia.fingerprint_dev_init_fault=3`) and validate uncommitted `panel_event_fix` artifacts if required.
   - Fix ~44 s boot delay from repeated `reserve.img` mount in `init.target.rc` (audit uncommitted `vendor-kebab-5.15-fastboot-v2-20261214.img`).
3. **P2 — Zero-KSU Completion, 5.15 Userspace Optimization & Source Migration**:
   - Bake Alert Slider (`oplus_bsp_tri_key.ko` + `oplus_bsp_ist_up/down.ko`) into persistent `vendor_a` and remove remaining KSU dependencies.
   - Execute `docs/sm8250-5.15-optimization/EXECUTION_PLAN.md` (MGLRU, `walt` governor, `/proc/sys/walt/*`, UClamp, `bus_dcvs`, `page-cluster=0`, OPLUS mm/sched modules) without breaking `vmlinux` KMI or `s2idle`.
   - Resume `docs/sm8250-migration/CONTINUE.md` (finish 09/09a/10, relocate `/tmp/build-cnss-fix/` input, then refresh locked baseline to `20261213`/`20261214`).

---

## 5. Uncommitted Experimental Artifacts (On Disk, NOT Baselines)

Preserved for audit/testing only; do **not** cite as active baselines until verified and committed:
- `out/sm8250-s2idle-baseline-20261213/boot-kebab-5.15-s2idle-cpuidle-20261213.img` (`e459804e…`) — PSCI `cpuidle` DTB test build (`patch_sm8250_cpuidle_dtb.py` + `sm8250_sleep_stats/`)
- `out/sm8250-s2idle-baseline-20261213/boot-kebab-5.15-s2idle-panel-event-20261213.img` (`be928341…`) & `vendor-kebab-5.15-s2idle-panel-event-20261213.img` (`0e52daf4…`) — `sm8250_s2idle_fixes/panel_event_fix/` experiment
- `out/sm8250-s2idle-baseline-20261213/boot-kebab-5.15-smb5-fix-20261214.img` (`4132911d…`) & `boot-kebab-5.15-smb5-mp2650-otg-v2-20261214.img` (`a5baddd7…`) — follow-up SMB5/OTG builds
- `out/sm8250-s2idle-baseline-20261213/vendor-kebab-5.15-fastboot-20261214.img` (`1759b77a…`) & `vendor-kebab-5.15-fastboot-v2-20261214.img` (`c71c59f3…`) — boot-time optimization repacks
- Directories: `sm8250_usb_otg_fixes_20261213/`, `sm8250_515_opt/` (Tier-1 OPLUS mm modules).
