# OPLUS 4.19 (SM8250 / Find X3) vs 5.15.197 Kernel Customization Gap Audit
# OPPO Find X3 (PEDM00 / Project 20061) 4.19 定制宏与 5.15 内核差距审计报告

**Date / 日期:** 2026-12-07  
**Mode / 范围:** Read-only offline source, Kconfig, DT & live-recon audit (no device access, no builds).  
**Audited Trees & Evidence / 审计基线:**
- Stock 4.19 SM8250/Find X3 tree: `/home/bruce/android_kernel_oneplus_sm8250` (`kona-perf_defconfig`, `out/.config`, `OplusKernelEnvConfig.mk`, `oplus_native_features.mk`)
- Current 5.15.197 kernel build (`boot-18`):
  - `.config`: `/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/.config`
  - Core source: `/home/bruce/kernel_build/.kernel-sources/e5-src`
  - Effective DT: `/home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-wifi18/work/final-effective.dts`
  - Module loader & exports: `impl-wifi18/work/fx3-persist.sh`, `bringup-20261207/all-exports.symvers`
- 5.15 OPLUS reference tree: `/home/bruce/kernel_build/oneplus11_a16` (`vendor/oplus/`, `vendor/qcom/opensource/`, `vendor/nxp/opensource/`)
- Live recon & crash logs: `bringup-20261207/live-recon-20261207.txt`, `chg/live-chg-recon.txt`, `kmsg-wb/sleepdeath-kmsg-slot0.log`, `kmsg-wb/sleepdeath-kmsg-slot7.log`

---

## 1. Executive Summary & Quantified Inventory / 执行摘要与量化盘点

### 1.1 Quantified Comparison / 量化对比

| Metric / 指标 | Stock 4.19 SM8250 (`android_kernel_oneplus_sm8250`) | Current 5.15.197 (`out-ksu/.config` + `boot-18`) | Gap / 差距 |
|---|---|---|---|
| `CONFIG_OPLUS_*` / `CONFIG_OPPO_*` in defconfig / `.config` | **194** total in `out/.config` (**120** enabled: 115 `=y`, 5 test strings); **109** `=y` in `kona-perf_defconfig` | **22** total in `out-ksu/.config`, only **6** `=y` (`FILE_MONITOR`, `PERFORMANCE_SCHED`, `SCHED_DDL`, `STORAGE_IO_METRICS`, `SCHED_GROUP_OPT`, `SCHED_TUNE`) | **114** enabled 4.19 Kconfig options absent or disabled in 5.15 `Image` |
| Global `-D` macros via `OplusKernelEnvConfig.mk` | **89** unconditional `ALLOWED_MCROS` + dynamic flags from `oplus_native_features.mk` (`ADFR`, `GAMMA_SWITCH`, `AOD_RAMLESS`, `WIFI_MTUDETECT`, `SECURE_GUARD`, etc.) | **0** injected into core 5.15 `Image` build (select macros exist only in out-of-tree `.ko` builds such as `msm_drm.ko`, `oplus_bsp_tp_*`) | All core-kernel (`kernel/`, `mm/`, `fs/`, `drivers/usb/`, `drivers/base/power/`) `-DOPLUS_*` patches are absent |
| Total conditional `#if`/`#ifdef`/`IS_ENABLED` sites in source | **290** unique macros, **10,504** conditional sites across `drivers/`, `kernel/`, `mm/`, `fs/`, `net/`, `sound/`, `techpack/`, `arch/`, `include/` | Core `e5-src` has GKI vendor hooks + `kernel/oplus_cpu/` & `drivers/soc/oplus/storage/` scaffolding (mostly `=n`); ~20 OPLUS/vendor `.ko`s loaded in `boot-18` | Heavy gap in **Charger/VOOC**, **Audio/Mic**, **Camera/NFC/Modem**, **Suspend/DFR**, **Sensors** |

### 1.2 Top 4.19 Subsystems by OPLUS Macro Density / 4.19 定制密度 Top 子系统

1. `drivers/power` — **5,773** hits (`OPLUS_FEATURE_CHG_BASIC`: 3,338; `CONFIG_OPLUS_SHORT_*`: 238; `CONFIG_OPLUS_RTC_DET_SUPPORT`: 100)
2. `kernel/` — **876** hits (`OPLUS_FEATURE_SCHED_ASSIST`: 140; `FRAME_BOOST`: 63; `VT_CAP`: 35; `POWERINFO_STANDBY`: 33; `OPLUS_BUG_STABILITY`: 12)
3. `techpack/display` — **494** hits (`OPLUS_BUG_STABILITY`: 240; `PXLW_IRIS5`: 109 [non-FX3]; `ADFR`: 96; `AOD_RAMLESS`: 39)
4. `techpack/audio` — **437** hits (`OPLUS_ARCH_EXTENDS`: 250; `AUDIODETECT`: 25; `TFA98XX_VI_FEEDBACK`: 23; `AUDIO_FTM`: 20; `MIC_VA_MIC_CLK_SWITCH`: 5)
5. `fs/` — **377** hits (`CONFIG_OPLUS_FEATURE_OF2FS`: 188; `IOMONITOR`: 33; `EXT4_ASYNC_DISCARD`: 31; `DUMPDEVICE`: 19)
6. `techpack/camera-oppo` + `drivers/media` — **429** hits (`OPLUS_FEATURE_CAMERA_COMMON`: 429)
7. `mm/` — **270** hits (`MULTI_FREEAREA`: 83; `SCHED_ASSIST`: 25; `UXMEM_OPT`: 21; `MEMLEAK_DETECT`: 19)
8. `drivers/soc` — **254** hits (`OPLUS_ARCH_EXTENDS`: 29; `OPLUS_BUG_STABILITY`: 22; `POWERINFO_RPMH`: 21; `SYSTEM_KERNEL_QCOM`: 19)
9. `drivers/input` + `drivers/misc` — **326** hits (`TP_APK`: 125; `aw8697` `CHG_BASIC`/`HAPTIC_OOS`: 136; `QCOM_PMICWD`: 6)
10. `drivers/scsi` — **143** hits (`UFSPLUS`: 68; `PADL_STATISTICS`: 26; `MIDAS`: 16; `UFS_SHOW_LATENCY`: 14)

### 1.3 Already-Present OPLUS Modules in `boot-18` / 当前 `boot-18` 已具备模块

From `live-chg-recon.txt` and `all-exports.symvers`, `boot-18` already loads:
- **Boot / Project / Devinfo:** `oplus_project.ko`, `oplusboot.ko`, `buildvariant.ko`, `boot_mode.ko`, `device_info.ko`
- **Touch / Display / Haptics:** `oplus_bsp_tp_comon.ko`, `oplus_bsp_tp_syna_comnon.ko`, `oplus_bsp_tp_tcm_oncell.ko`, `oplus_bsp_tp_custom.ko`, `oplus_bsp_fw_update.ko`, `panel_event_notifier.ko`, `msm_drm.ko` (built from `display-drivers` containing `oplus/`), `aw8697_haptic` (probed & calibrated, `f0=2278`)
- **System / Debug / Modem-helper:** `oplus_hans.ko`, `oplus_kmsg_wb.ko`, `oplus_mdmrst.ko`, `qpnp_power_on.ko`, `qpnp_smb5_main.ko`, `fx3_bq28z610_bms.ko`, `usbpd.ko`, `qpnp_pdphy.ko`, `tfa98xx_v6_dlkm.ko`, `fingerprint_spi.ko` (stub/SPI helper only; full `oplus_fp_common.ko` + `goodix_optical_fp.ko` and `sensors_ssc.ko` are already built in `bringup-20261207/fp/` and `sensors/` awaiting integration).

---

## 2. Subsystem-by-Subsystem Gap Matrix / 分系统差距矩阵

Priority Legend / 优先级定义:
- **P0** — Stability or core hardware blocker (sleep-death, fast charge/2S safety, baseband, sensors/SLPI, fingerprint, mic, camera, NFC, cpufreq).
- **P1** — Important user-facing feature (SuperVOOC 65W / AirVOOC 30W, speaker SmartPA tuning, ADFR/DC-dimming/AOD, ZRAM/HybridSwap, Phoenix/panic-flush diagnostics).
- **P2** — ColorOS polish, UX scheduler boosts, telemetry/feedback (`kevent`, `midas`, `healthinfo`, `olc`, `iomonitor`).
- **P3** — Obsolete/superseded in 5.15 GKI or non-Find X3 hardware (MTK chargers, Iris5, RA9530, tri-state slider, eMMC, `sdcardfs`, `vl53l1` laser).

---

### Subsystem 1: Power / Charging / SuperVOOC / Dual-cell BMS / USB Type-C
### 子系统 1：电源 / 充电 / SuperVOOC / 双电芯 BMS / USB Type-C

**Hardware on Find X3 (20061) from `final-effective.dts`:** 2S battery (`qcom,batt_bq28z610` @ L7987), wired switching charger `oplus,mp2650-charger` (`mp2650-charger@5c` @ L8519), SuperVOOC 2.0 MCU `oplus,rk826-fastcg` (`rk826_fastcg@0a` @ L8000), 30W AirVOOC wireless RX `oppo,nu1619-charger` (`nu1619-charger@61` @ L8530).

| 4.19 Macro / Config & Representative File:Line | Real Bug / Hardware Feature Fixed (Linked to Find X3) | Priority | Delivery Path | 5.15 Reference in `oneplus11_a16` |
|---|---|---|---|---|
| `CONFIG_OPLUS_SM8250_CHARGER` + `OPLUS_FEATURE_CHG_BASIC` (`drivers/power/oplus/oplus_charger.c`, `charger_ic/oplus_battery_msm8250.c:16713-17196`, `charger_ic/oplus_mp2650.c:2681-2796`) | **Fast charge failure (stuck at 5V / ~300 mA).** `boot-18` runs generic `qpnp_smb5_main` + telemetry-only `fx3_bq28z610_bms`; lacks MP2650 2S buck-boost charger driver, 9V PD request policy, and thermal/JEITA 2S charge state machine. | **P0** (9V/18W safe charging) / **P1** (full policy) | **Out-of-tree `.ko` + DT** | `vendor/oplus/kernel/charger/v1/` & `charger_ic/oplus_mp2650.c` |
| `OPLUS_FEATURE_CHG_BASIC` — VOOC/SuperVOOC 2.0 (`drivers/power/oplus/oplus_vooc.c:1406-1431`, `vooc_ic/oplus_rk826.c:1785-1851`) | **65W SuperVOOC 2.0 missing.** Effective DT declares `oplus,rk826-fastcg`, but no RK826 MCU driver or VOOC fastchg mux/handshake runs in `boot-18`. | **P1** | **Out-of-tree `.ko` + DT** | `vendor/oplus/kernel/charger/vooc_ic/oplus_rk826.c` & `v1/oplus_vooc.c` |
| `OPLUS_FEATURE_CHG_BASIC` — USBPD & Type-C (`drivers/usb/pd/policy_engine.c:27,419-962`, `drivers/usb/dwc3/dwc3-msm.c:4662-4781`, `drivers/usb/phy/phy-msm-snps-hs.c:85-453`) | **USB replug freeze & PD 9V/SVDM negotiation.** `dwc3-msm.c` adds CDP `DCTL_RUN_STOP` pull-up & ignores 0/2 mA VBUS drops; `phy-msm-snps-hs.c` applies host/device eye-diagram `QUSB2PHY_PORT_TUNE*` overrides; `policy_engine.c` has 36 OPLUS hooks for OPLUS SVDM/PD 9V & PPS coordination. Currently `fx3-persist.sh:21` hacks around USB replug freeze by disabling `dwc3` runtime PM. | **P0** (USB stability / PD) | **Out-of-tree `.ko`** (`dwc3-msm`, `phy-msm-snps-hs`, `usbpd` are already `.ko`s!) | `kernel_platform/msm-kernel/drivers/usb/pd/policy_engine.c` + `vendor/oplus/kernel/charger/pd_ext/` |
| `OPLUS_FEATURE_CHG_BASIC` — Wireless AirVOOC (`drivers/power/oplus/wireless_ic/oplus_nu1619.c`, `oplus_wireless.c`) | **30W AirVOOC wireless charging.** DT has `oppo,nu1619-charger@61`, currently unbound. | **P1** | **Out-of-tree `.ko`** | `vendor/oplus/kernel/charger/wireless_ic/` & `op_wlchg/` |
| `CONFIG_OPLUS_SHORT_C_BATT_CHECK`, `SHORT_HW_CHECK`, `SHORT_IC_CHECK`, `SHORT_USERSPACE`, `SHIP_MODE_SUPPORT`, `CHECK_CHARGERID_VOLT` (`drivers/power/oplus/oplus_short.c`) | **2S battery short-circuit / safety protection & ship mode.** Essential safety interlock before enabling >5V / high-current charging on 2S packs. | **P0** (prerequisite for >5V charge) | **Out-of-tree `.ko`** | `vendor/oplus/kernel/charger/v1/oplus_short.c` |
| `CONFIG_OPLUS_CHARGER_WIRELESS_RA9530`, `WIRELESS_PEN`, `CONFIG_OPLUS_CHARGER_MTK*` | Non-Find X3 hardware (FX3 uses NU1619, not RA9530/pen/MTK). | **P3** | N/A | N/A |

---

### Subsystem 2: Sleep / Suspend / `s2idle` / Wakelocks / PMIC / Keys (Volume/Power)
### 子系统 2：休眠 / 挂起 / `s2idle` / 唤醒锁 / PMIC / 按键

**Live Evidence:**
- `sleepdeath-kmsg-slot0.log:11160-11384`: System enters `PM: suspend entry (s2idle)` 5 times; `qca_cld3_wlan` hits `Failed cdp bus suspend: -110` twice, then hangs permanently inside `__wlan_hdd_bus_suspend: starting bus suspend` at `t=486.200s` (kmsg writeback stops cold).
- `live-recon-20261207.txt:133-136` & `final-effective.dts:7696-7721`: `gpio_keys` binds `volume_up` (PM8150 GPIO 6 -> `spmi-gpio 5`, IRQ 402) and `volume_down` (PM8150 GPIO 7 -> `spmi-gpio 6`, IRQ 403), both with **0** interrupts; `qpnp_pon` binds `pon_kpdpwr_status` (IRQ 354) and `pon_resin_status` (IRQ 355).

| 4.19 Macro / Config & Representative File:Line | Real Bug / Hardware Feature Fixed (Linked to Find X3) | Priority | Delivery Path | 5.15 Reference in `oneplus11_a16` |
|---|---|---|---|---|
| `OPLUS_BUG_STABILITY` in `kernel/power/suspend.c:624-683,727-739` | **Abortable async `sys_sync_queue()` during suspend.** Moves `ksys_sync()` to a workqueue and aborts suspend if a wakeup event arrives mid-sync, preventing suspend stalls and reducing wakeup latency. | **P1** | **Requires core `Image` patch** (`kernel/power/suspend.c` is built-in) | GKI 5.15 uses `CONFIG_SUSPEND_SKIP_SYNC` / vendor hooks; check `vendor/oplus/kernel/power/freeze_debug/` |
| `OPLUS_FEATURE_POWERINFO_STANDBY` (`kernel/power/suspend.c:336,416,745`, `drivers/base/power/wakeup.c`, `drivers/irqchip/`) + `OPLUS_FEATURE_POWERINFO_RPMH` (`drivers/soc/qcom/rpmh.c`, `system_pm.c`) | **Standby / `s2idle` sleep-death & RPMh/AoSS sleep diagnostics.** Logs exact suspend abort reason, wakeup IRQ, and RPMh/VMIN sleep stats (`subsys_sleep_monitor`). Directly aids diagnosing `s2idle` hangs and verifying AoSS/CX collapse. | **P1** | **Out-of-tree `.ko`** (5.15 GKI port uses tracepoints/vendor hooks) or **Image** for `irqchip`/`suspend.c` hooks | `vendor/oplus/kernel/power/subsys_sleep_monitor/` & `power_diag/` |
| `CONFIG_OPLUS_WAKELOCK_PROFILER` (`drivers/soc/oplus/owakelock/`) + `OPLUS_FEATURE_LOGKIT` (`drivers/base/power/wakeup.c:1238`) | **Wakelock profiling & standby drain attribution.** Tracks top wakeup sources for ColorOS `powermonitor`. | **P2** | **Out-of-tree `.ko`** (via wakeup tracepoints) | `vendor/oplus/kernel/power/power_diag/` |
| `CONFIG_OPLUS_FEATURE_QCOM_PMICWD` (`drivers/input/misc/qpnp-power-on.c:206-300,1066`, `drivers/soc/oplus/system/qcom_pmicwd/`) | **PMIC hardware watchdog & long-press power-key reset recovery.** Feeds PMIC PON watchdog and dumps state if AP hangs in `s2idle` / hard lockup (turns silent sleep-death into diagnosable reset + ramdump). | **P0** (sleep-death recovery) | **Out-of-tree `.ko`** (`qpnp_power_on.ko` is already a module!) | `vendor/oplus/kernel/dfr/qcom/qcom_pmicwd/` & `qcom_pmic_monitor/` |
| `OPLUS_FEATURE_TP_BASIC` in `drivers/input/keyboard/gpio_keys.c:384-391` + `CONFIG_OPLUS_FEATURE_MISC` in `qpnp-power-on.c:34,1020,1234` | **Volume key logging & PMIC key/PON handling.** Note: 4.19 `gpio_keys.c` only adds `dev_info("vol_up/vol_down pressed/release")` logging; the actual Find X3 volume-key failure (0 IRQs on `spmi-gpio 5/6`) is a **5.15 `pinctrl-spmi-gpio` / DT pinctrl bias or `qpnp-pon` RESIN conflict**, NOT a missing OPLUS macro in `gpio_keys.c`. `combkey_monitor` in 5.15 handles Vol+Pwr panic/dump combos. | **P0** (volume keys via DT/pinctrl) / **P2** (key logging) | **DT / Out-of-tree `.ko`** (`combkey_monitor`, `keyevent_handler`) | `vendor/oplus/kernel/dfr/common/combkey_monitor/` & `keyevent_handler/` |
| `CONFIG_OPLUS_FEATURE_PMIC_MONITOR` (`drivers/soc/oplus/system/oplus_pmic_monitor/`) | Records PMIC OCP/POFF/PON reasons across reboots (explains unexpected shutdowns/sleep-deaths). | **P1** | **Out-of-tree `.ko`** | `vendor/oplus/kernel/dfr/qcom/qcom_pmic_monitor/` |

---

### Subsystem 3: Stability / Phoenix / Crash / Panic-Flush / Watchdog / Hang-Detect
### 子系统 3：稳定性 / Phoenix / 崩溃转储 / Panic 刷盘 / 看门狗 / 卡死检测

| 4.19 Macro / Config & Representative File:Line | Real Bug / Hardware Feature Fixed (Linked to Find X3) | Priority | Delivery Path | 5.15 Reference in `oneplus11_a16` |
|---|---|---|---|---|
| `CONFIG_OPLUS_FEATURE_PANIC_FLUSH` (`kernel/panic.c:188,258`, `drivers/tty/`) | **Flushes block/UFS cache on kernel panic.** Prevents `/data` F2FS/EXT4 corruption and preserves crash logs written just before panic. | **P1** | **Requires core `Image` patch** (`panic()` notifier or direct hook in `kernel/panic.c`; note: a panic notifier `.ko` can partially emulate it if UFS/blk symbols are exported) | `vendor/oplus/kernel/dfr/` (GKI uses `atomic_notifier_chain` / `panic_notifier_list`) |
| `CONFIG_OPLUS_FEATURE_PHOENIX` + `PHOENIX_REBOOT_SPEED` + `OPLUS_FEATURE_KMSG_WB` (`init/main.c:103,613,689,1108`, `drivers/soc/oplus/system/oplus_phoenix/`) | **Boot-stage watchdog, `oplusreserve5` kmsg writeback & ColorOS boot monitoring.** Note: `oplus_kmsg_wb.ko` is already working in `boot-18`! Missing `/proc/phoenix` causes ColorOS `phoenix` service to miss boot-complete / hang-recovery handshakes. | **P1** | **Out-of-tree `.ko`** (5.15 `oplus_phoenix` is modularized; early `init/main.c` hooks are optional) | `vendor/oplus/kernel/boot/oplus_phoenix/` |
| `CONFIG_OPLUS_FEATURE_SHUTDOWN_DETECT` + `SHUTDOWN_SPEED` + `LAST_BOOT_REASON` (`drivers/soc/oplus/system/shutdown_detect/`, `last_boot_reason/`) | **Shutdown hang detection & reboot-reason persistence.** Prevents infinite hang on reboot/power-off and reports clean reboot cause to ColorOS. | **P1** | **Out-of-tree `.ko`** | `vendor/oplus/kernel/dfr/common/shutdown_detect/` & `last_boot_reason/` |
| `CONFIG_OPLUS_FEATURE_HUNG_TASK_ENHANCE` + `DEATH_HEALER` + `OPLUS_HANG_DEBUG*` (`kernel/hung_task.c:26,99`, `drivers/soc/oplus/system/hung_task_enhance/`, `hang_debug/`) | **D-state hung-task auto-recovery & user-stack capture.** Kills or dumps wedged ColorOS daemons (e.g., `system_server`, `surfaceflinger`) instead of letting the phone silently freeze. | **P1** | **Out-of-tree `.ko`** (via `trace_android_vh_check_uninterruptible_tasks` in 5.15 GKI) or **Image** | `vendor/oplus/kernel/dfr/common/hung_task_enhance/` & `kp_freeze_detect/` |
| `CONFIG_OPLUS_FEATURE_THEIA` (`drivers/soc/oplus/system/theia/powerkey_monitor.c`, `qpnp-power-on.c:29,1072`) | **Black-screen / bright-screen freeze detector** triggered on power-key press. | **P2** | **Out-of-tree `.ko`** | `vendor/oplus/kernel/dfr/common/theia/` |
| `CONFIG_OPLUS_FEATURE_QCOM_MINIDUMP_ENHANCE` + `DUMP_DEVICE_INFO` + `DUMP_REASON` + `OPLUS_FEATURE_QCOM_WATCHDOG` (`drivers/soc/oplus/system/qcom_minidump/`, `qcom_watchdog/`) | **Enhanced QCOM minidump & bark/bite watchdog.** Captures full kernel log/task state into minidump on hard lockups (vital for debugging `s2idle` & modem crashes). | **P1** | **Out-of-tree `.ko`** | `vendor/oplus/kernel/dfr/qcom/qcom_watchdog/`, `dump_reason/`, `dump_device_info/`, `oplus_ordump/` |
| `CONFIG_OPLUS_FEATURE_SAUPWK`, `SIGKILL_DIAGNOSIS`, `FDLEAK_CHECK`, `OLC`, `FEEDBACK`, `UBOOT_LOG`, `FEATURE_AGINGTEST` | Telemetry, SAU power-on-key flag, SIGKILL/FD-leak diagnostics, U-Boot log reader. | **P2** | **Out-of-tree `.ko`** | `vendor/oplus/kernel/dfr/common/{oplus_saupwk,oplus_fdleak}`, `kernel/dft/common/{olc,feedback}`, `kernel/boot/uboot_log/`, `kernel/mm/sigkill_diagnosis/` |

---

### Subsystem 4: Display / DRM / Panel / Brightness / FOD
### 子系统 4：显示 / DRM / 面板 / 亮度 / 屏下指纹光斑

**Current Status:** `boot-18`'s `msm_drm.ko` is built from `review-e5t-dsi-build-20261202/src/display-drivers/`, which **already contains** `oplus/` (`oplus_adfr.c`, `oplus_bl.c`, `oplus_dc_diming.c`, `oplus_display_panel*.c`, `oplus_onscreenfingerprint.c`).

| 4.19 Macro / Config & Representative File:Line | Real Bug / Hardware Feature Fixed (Linked to Find X3) | Priority | Delivery Path | 5.15 Reference in `oneplus11_a16` |
|---|---|---|---|---|
| `OPLUS_BUG_STABILITY` in `techpack/display/oplus/oplus_onscreenfingerprint.c:626,975` & `dsi_panel.c` | **Optical FOD HBM dimlayer / fingerprint-press synchronization.** Coordinates panel HBM peak brightness, `fp_press` sysfs/ioctl, and `opticalfp_irq_handler` with `goodix_optical_fp.ko`. Must be verified enabled in `msm_drm.ko` build flags for Find X3's Goodix G3S FOD. | **P0** (FOD unlock) | **Out-of-tree `.ko`** (`msm_drm.ko` rebuild only) | `vendor/qcom/opensource/display-drivers/oplus/oplus_onscreenfingerprint.c` (also in `review-e5t-dsi-build-20261202`) |
| `OPLUS_FEATURE_ADFR` (`techpack/display/oplus/oplus_adfr.c`, `oplus_display_private_api.c:39`) | **LTPO Adaptive Dynamic Frame Rate (1–120 Hz) on Find X3 Samsung E4 AMOLED.** Without ADFR enabled, panel stays locked at fixed refresh rate, hurting standby/active battery life. | **P1** | **Out-of-tree `.ko`** (`msm_drm.ko`) | `vendor/qcom/opensource/display-drivers/oplus/oplus_adfr.c` |
| `OPLUS_FEATURE_DC` + `OPLUS_FEATURE_AOD_RAMLESS` (`techpack/display/oplus/oplus_dc_diming.c:512-667`, `oplus_aod.c`) | **DC dimming & RAM-less Always-On Display (AOD) brightness/doze path.** ColorOS Display Settings & AOD service expect `/sys/kernel/oplus_display/{dimlayer_bl_en,aod_light_mode_set,notify_fppress}`. | **P1** | **Out-of-tree `.ko`** (`msm_drm.ko`) | `vendor/qcom/opensource/display-drivers/oplus/{oplus_dc_diming.c,oplus_display_panel_common.c}` |
| `OPLUS_FEATURE_PW_4096` (`sde_hw_reg_dma_v1_color_proc.c:1014-1096`) | 4096-level smooth backlight / color-proc LUT support. | **P2** | **Out-of-tree `.ko`** (`msm_drm.ko`) | `vendor/qcom/opensource/display-drivers/msm/sde/` |
| `OPLUS_FEATURE_PXLW_IRIS5` (109 hits in `techpack/display/`) | **Not applicable to Find X3 (20061)** (Pixelworks Iris5 MEMC chip was on OnePlus 8 Pro / Find X2 Pro, not Find X3). | **P3** | N/A | N/A |

---

### Subsystem 5: Touch / Fingerprint / Haptics (AW8697)
### 子系统 5：触控 / 屏下指纹 / 线性马达 (AW8697)

**Live Evidence:** Touch (`oplus_bsp_tp_tcm_oncell`) and Haptics (`aw8697`, `f0=2278`) are already working in `boot-18`. Fingerprint HAL (`vendor.oplus.hardware.biometrics.fingerprint@2.1-service`) fails because `/dev/goodix_fp` and `/proc/fp_id` are missing in `boot-18` (only `fingerprint_spi.ko` is loaded); however `bringup-20261207/fp/` has **already compiled** `oplus_fp_common.ko` + `goodix_optical_fp.ko`!

| 4.19 Macro / Config & Representative File:Line | Real Bug / Hardware Feature Fixed (Linked to Find X3) | Priority | Delivery Path | 5.15 Reference in `oneplus11_a16` |
|---|---|---|---|---|
| `CONFIG_OPLUS_FINGERPRINT` + `CONFIG_OPLUS_FINGERPRINT_GOODIX_OPTICAL` + `CONFIG_OPLUS_FINGERPRINT_GKI_DISABLE` + `CONFIG_OPLUS_FINGERPRINT_QCOM` (`drivers/input/oplus_fp_drivers/goodix_optical_fp/`, `oplus_fp_common/`) | **Optical Fingerprint (Goodix G3S) non-functional.** Creates `/dev/goodix_fp`, `/proc/fp_id`, and `/proc/fp_kernel_event` (must use `-DFINGERPRINT_GKI_DISABLE` for 4.19 vendor HAL netlink ABI). **Already built** in `bringup-20261207/fp/`. | **P0** | **Out-of-tree `.ko`** (ready for `boot-19`!) | `vendor/oplus/secure/biometrics/fingerprints/bsp/` |
| `CONFIG_OPLUS_TP_APK` + `OPLUS_FEATURE_TP_BASIC` + `OPLUS_FEATURE_TP_BSPFWUPDATE` (`drivers/input/touchscreen/oplus_touchscreen/`) | Touchpanel FW update, FOD touch-down notification (`syna_tcm_fingerprint_info`), game touch report rate. **Already mostly covered** by `oplus_bsp_tp_*` in `boot-18`; verify `opticalfp_irq_handler` linkage when swapping in `oplus_fp_common.ko` + `goodix_optical_fp.ko`. | **P1** (FOD link) / **P2** (APK debug) | **Out-of-tree `.ko`** | `vendor/oplus/kernel/touchpanel/oplus_touchscreen_v2/` |
| `OPLUS_FEATURE_CHG_BASIC` + `CONFIG_OPLUS_HAPTIC_OOS` (`drivers/misc/aw8697_haptic/aw8697.h:67-588`, `haptic_feedback.c`) | AW8697 haptic charge-trigger & feedback hooks. Core AW8697 driver is already working in `boot-18` (`vibrator/f0 = 2278`, `haptic_chg_trig` running). | **P2** | **Out-of-tree `.ko`** | `vendor/oplus/kernel/vibrator/aw8697_haptic/` |
| `CONFIG_OPLUS_FINGERPRINT_JIIOV_OPTICAL`, `CONFIG_OPLUS_TRIKEY*` | Non-Find X3 hardware (FX3 uses Goodix G3S, no OnePlus alert slider). | **P3** | N/A | N/A |

---

### Subsystem 6: Audio / Speaker (TFA98xx) / Mic / Volume
### 子系统 6：音频 / 扬声器 (TFA98xx) / 麦克风 / 音量

**Live Evidence:** `boot-18` loads `tfa98xx_v6_dlkm.ko`, `q6_*`, `bolero`; `sleepdeath-kmsg-slot0.log` shows active `apr_audio_svc` traffic, while mic and speaker/volume tuning have known issues.

| 4.19 Macro / Config & Representative File:Line | Real Bug / Hardware Feature Fixed (Linked to Find X3) | Priority | Delivery Path | 5.15 Reference in `oneplus11_a16` |
|---|---|---|---|---|
| `OPLUS_FEATURE_MIC_VA_MIC_CLK_SWITCH` (`techpack/audio/asoc/codecs/bolero/va-macro.c:63,1724-1738,2620-2639,3231`) | **Microphone capture / VA DMIC clock switching.** Exposes ALSA mixer control `"VA_mic_clk"` (`va_macro_mic_clk_get/put`) used by ColorOS `mixer_paths_kona.xml` / Audio HAL to switch VA DMIC clock divider! Missing this kcontrol breaks or degrades DMIC/voice capture paths that reference `"VA_mic_clk"`. | **P0** (Mic issue!) | **Out-of-tree `.ko`** (`va_macro_dlkm.ko` in audio-kernel) | `vendor/qcom/opensource/audio-kernel/asoc/codecs/bolero/va-macro.c` (15 `OPLUS` hits already present!) |
| `OPLUS_ARCH_EXTENDS` + `OPLUS_BUG_COMPATIBILITY` + `OPLUS_FEATURE_MI2S_SLAVE` (`techpack/audio/asoc/kona.c:47,86,338-404,5385,9203`) | **Kona machine driver board quirks (Find X3 stereo TFA9874 @ 0x34/0x35 + WCD938x + Type-C audio switch).** Adds OPLUS TDM/MI2S slave config, dual-TFA98xx DAI links (`tfa98xx-aif-2-35`, `tfa98xx-aif-2-34`), FSA4480/Type-C switch hooks, and mixer controls expected by ColorOS Audio HAL. | **P0** (Mic / Speaker routing) | **Out-of-tree `.ko`** (`machine_dlkm.ko` / `oplus_speaker_manager`) | `vendor/oplus/kernel/audio/qcom/oplus_speaker_manager/` & `vendor/qcom/opensource/audio-kernel/asoc/` |
| `OPLUS_FEATURE_SMARTPA_PM` + `OPLUS_FEATURE_SPEAKER_MUTE` + `OPLUS_FEATURE_TFA98XX_VI_FEEDBACK` + `OPLUS_FEATURE_FADE_IN` (`techpack/audio/asoc/codecs/tfa98xx-v6/tfa98xx_v6.c:36,109-246,2707,4743,4982-5197`) | **Dual TFA9874 SmartPA power management, pop-free fade-in, VI thermal/excursion feedback, and speaker mute control.** Prevents speaker pops, distortion, or thermal damage and satisfies ColorOS SmartPA calibration. | **P1** | **Out-of-tree `.ko`** (`tfa98xx_v6_dlkm.ko`) | `vendor/oplus/kernel/audio/codecs/tfa98xx-v6/` |
| `OPLUS_FEATURE_ADSP_RECOVERY` (`techpack/audio/ipc/apr.c:317`, `dsp/q6afe.c:27`) + `OPLUS_BUG_STABILITY` (`rx-macro.c:1176,1643`) | **ADSP SSR audio recovery & RX-macro pop/crash prevention.** Recovers audio pipeline cleanly after ADSP restart. | **P1** | **Out-of-tree `.ko`** (`apr_dlkm`, `q6_dlkm`, `rx_macro_dlkm`) | `vendor/qcom/opensource/audio-kernel/` |
| `OPLUS_FEATURE_IMPEDANCE_MATCH` (`wcd-mbhc-v2.c:717`, `wcd938x-mbhc.c:1040`), `OPLUS_FEATURE_AUDIODETECT`, `OPLUS_FEATURE_KTV`, `OPLUS_FEATURE_AUDIO_FTM`, `OPLUS_FEATURE_MM_FEEDBACK` | Wired headset impedance matching, KTV loopback, factory test mode, audio kevent telemetry. | **P2** | **Out-of-tree `.ko`** | `vendor/qcom/opensource/audio-kernel/` & `vendor/oplus/kernel/multimedia/feedback/` |

---

### Subsystem 7: Sensors / SLPI / ALS / Proximity
### 子系统 7：传感器 / SLPI / 光感 / 距离传感器

**Live Evidence:** `sleepdeath-kmsg-slot0.log` and `slot7.log` are flooded with `sscrpcd: fastrpc_get_info: max concurrent sessions limit (3) already reached on lpass err -87` because SLPI PAS is not booted yet (`qcom,ssc@5c00000` still uses 4.19 PIL binding, and `sensors_ssc.ko` was not yet packed in `boot-18`).

| 4.19 Macro / Config & Representative File:Line | Real Bug / Hardware Feature Fixed (Linked to Find X3) | Priority | Delivery Path | 5.15 Reference in `oneplus11_a16` |
|---|---|---|---|---|
| `OPLUS_BUG_STABILITY` in `drivers/sensors/sensors_ssc.c:353-422` | **Sensor rail power-up (`vdd` 2.8–3.1V + `vddio` 1.8V @ 200 mA) & `/dev/sensors` + `/sys/kernel/boot_slpi`.** Without enabling `pm8150a_l10`/`pm8150a_l8` and booting SLPI PAS, all SSC sensors (ALS TCS3408, Prox, IMU, Mag) are dead and `sscrpcd` spams FastRPC. **Already ported** in `bringup-20261207/sensors/sensors_ssc.ko`. | **P0** (All sensors + stops `sscrpcd` spam) | **Out-of-tree `.ko` + DT** (convert `qcom,ssc@5c00000` to `qcom,kona-slpi-pas` + add `qcom,rproc-handle`) | `vendor/oplus/sensor/kernel/qcom/sensor/` |
| `OPLUS_FEATURE_SENSOR` + `OPLUS_FEATURE_SENSOR_SMEM` + `CONFIG_OPLUS_FEATURE_SENSOR_CFG` (`drivers/soc/oplus/sensor/oplus_sensor_devinfo/`, `oplus_ssc_interact/`) | **OPLUS sensor devinfo (`compatible = "oplus,sensor-devinfo"`) & SMEM sensor config.** Feeds `als-row-coe = 110`, TCS3408 `als-type = 1`, `psensor`, `fp_display`, `lux_aod` calibration from DT (`final-effective.dts:9757-9866`) to SLPI/ColorOS Sensor HAL via SMEM & `/proc/devinfo`. | **P0** (Auto-brightness & Prox calibration) | **Out-of-tree `.ko`** | `vendor/oplus/sensor/kernel/oplus_sensor_devinfo/` & `sensorhub/oplus_sensor_devinfo/` |
| `CONFIG_OPLUS_SENSOR_FB_QC` (`drivers/soc/oplus/sensor/oplus_sensor_feedback/sensor_feedback.c:27-721`) | Sensor anomaly feedback to ColorOS DCS (`oplus_kevent`). | **P2** | **Out-of-tree `.ko`** | `vendor/oplus/sensor/kernel/oplus_sensor_devinfo/oplus_sensor_feedback/` |

---

### Subsystem 8: Connectivity (WiFi `cnss2`/`qca_cld3_wlan`, BT, NFC, SDX55M 5G Modem)
### 子系统 8：连接子系统（WiFi / 蓝牙 / NFC / SDX55M 5G 基带）

**Live Evidence:**
- WiFi works on cold boot (`boot-18`), **BUT** `sleepdeath-kmsg-slot0.log:11160-11384` shows `qca_cld3_wlan` failing `cdp bus suspend: -110` and then **hanging `s2idle`** inside `__wlan_hdd_bus_suspend: starting bus suspend`!
- `sleepdeath-kmsg-slot7.log` shows `Could not find 'android.hardware.nfc@1.2::INfc/default'`.
- `live-recon-20261207.txt:148-151`: `vendor.per_mgr`, `vendor.per_proxy`, `vendor.dataadpl`, `vendor.ss_ramdump` crash-loop because SDX55M ESOC/MHI stack is absent.

| 4.19 Macro / Config & Representative File:Line | Real Bug / Hardware Feature Fixed (Linked to Find X3) | Priority | Delivery Path | 5.15 Reference in `oneplus11_a16` |
|---|---|---|---|---|
| `OPLUS_BUG_STABILITY` + `OPLUS_FEATURE_WIFI_BDF` (`drivers/net/wireless/cnss2/main.c:17,2788`, `qmi.c:8,597-751`) + `qcacld-3.0` (`wlan_hdd_cfg80211.c:10355,15581`, `wlan_hdd_main.c:374,8981,11826`) | **WiFi BDF verification, power-off-charging guard, and `s2idle` suspend stability.** Note: 4.19's `OPLUS_BUG_STABILITY` in `qcacld-3.0`/`cnss2` is mostly VTS/scan/power-off-charging fixes, NOT the root cause of the `s2idle` `-110` CDP bus suspend hang — that hang is caused by `pmo_core_is_wow_applicable: lpass enabled, enabling wow` + `gRuntimePM=0` / PCIe L1SS / WMI WoW timeout in 5.15 `qca_cld3_wlan.ko` + `cnss2.ko`. Still, `OPLUS_FEATURE_WIFI_BDF` prevents bad BDF loads from `/odm/etc/wifi`. | **P0** (fix `qca_cld3_wlan` `s2idle` WoW/CDP suspend hang in `.ko`/INI) / **P2** (4.19 BDF/VTS tweaks) | **Out-of-tree `.ko` + INI** (`qca_cld3_wlan.ko`, `cnss2.ko`, `WCNSS_qcom_cfg.ini`) | `vendor/qcom/opensource/wlan/qcacld-3.0/` & `platform/cnss2/` |
| `OPLUS_FEATURE_CONNFCSOFT` + `OPLUS_BUG_STABILITY` (`drivers/nfc/qti/nfc_i2c_drv.c:42,340`, `drivers/nfc/oplus_nfc/`, `drivers/nfc/pn553-i2c/pn553.c`) | **NFC (NXP SN100T) completely missing.** `final-effective.dts:8272,9660` declares `compatible = "qcom,nq-nci"` and `chipset-20061 = "SN100T"`, but no NFC driver is built/loaded in `boot-18`, so `android.hardware.nfc@1.2` never starts. | **P0** (NFC hardware) | **Out-of-tree `.ko`** | `vendor/nxp/opensource/driver/nfc/` |
| `OPLUS_FEATURE_MODEM_MINIDUMP` + `CONFIG_OPLUS_FEATURE_RECORD_MDMRST` + `CONFIG_OPLUS_FEATURE_MDMFEATURE` + `CONFIG_OPLUS_RF_CABLE_MONITOR` (`drivers/esoc/esoc-mdm-4x.c:19,376`, `drivers/soc/oplus/system/mdmfeature/`, `mdmrst/`) | **SDX55M 5G Baseband Unknown (`基带未知`).** `oplus_mdmrst.ko` is loaded, but the actual ESOC (`qcom,ext-sdx55m`) + QCOM MHI-host (0x0306) + MHI UCI/netdev + `qrtr-mhi` stack is missing (see `modem/SDX55M_BASEBAND_AUDIT.md`). `mdmfeature` exposes `/proc/oplus_mdmfeature` (SIM count/carrier config) to ColorOS RIL. | **P0** (Baseband) / **P1** (`mdmfeature`, `rf_cable`) | **Out-of-tree `.ko`** (requires coordinated MHI ABI cohort rebuild with `cnss2`) | `kernel_platform/msm-kernel/drivers/remoteproc/esoc*.c`, `drivers/bus/mhi/`, `vendor/oplus/hardware/radio/kernel/mdmfeature/`, `vendor/oplus/kernel/network/oplus_rf_cable_monitor/` |
| `drivers/bluetooth/` (0 OPLUS macros in 4.19) | Bluetooth has **zero** OPLUS kernel patches in 4.19; BT bringup on 5.15 is purely QCOM `btpower.ko` + `msm_geni_serial` (`bringup-20261207/bt/`). | **P0** (QCOM BT `.ko`, not OPLUS gap) | **Out-of-tree `.ko`** | `vendor/qcom/opensource/bt-kernel/` |
| `CONFIG_OPLUS_FEATURE_WIFI_SLA`, `WIFI_ROUTERBOOST`, `WIFI_DCS_SWITCH`, `SOFTAP_DCS_SWITCH`, `WIFI_OPLUSWFD`, `WIFI_DUALSTA_AP_BLACKLIST`, `DNS_HOOK`, `DATA_EVAL`, `DATA_MODULE`, `VIRTUAL_NET`, `STATS_CALC` (`net/oplus/`) | ColorOS dual-WiFi / SLA / router-boost / app-network control. | **P2** | **Out-of-tree `.ko`** | `vendor/oplus/kernel/wifi/*`, `vendor/oplus/kernel/network/*` |

---

### Subsystem 9: Camera / OIS / Flash / Laser (`vl53l1`)
### 子系统 9：相机 / OIS 防抖 / 闪光灯 / 激光对焦

**Live Evidence:** `live-recon-20261207.txt:144,147` shows `vendor.camera-provider-2-4` and `vl53l1_daemon_main` crash-looping. `final-effective.dts` has `ois_rear`, `led_flash_rear*`, `use-sois = <0x01>`, and **0** `vl53l1` nodes!

| 4.19 Macro / Config & Representative File:Line | Real Bug / Hardware Feature Fixed (Linked to Find X3) | Priority | Delivery Path | 5.15 Reference in `oneplus11_a16` |
|---|---|---|---|---|
| `OPLUS_FEATURE_CAMERA_COMMON` + `OPLUS_FEATURE_CAMERA_OIS` (`techpack/camera-oppo/`: 337 hits; `drivers/media/`: 92 hits; `include/uapi/media/cam_sensor.h:485`, `cam_defs.h:26,904`) | **Camera provider crash-loop & OIS/Sensor UAPI ABI.** ColorOS `vendor.camera-provider-2-4` relies on OPLUS extensions in `cam_sensor_module` (custom IOCTLs in `cam_sensor.h`/`cam_defs.h`, OIS firmware download `use-sois`, EEPROM/actuator/flash vendor quirks). Standard GKI/QCOM camera-kernel without `drivers/oplus/` breaks ColorOS camera HAL. | **P0** (Camera) | **Out-of-tree `.ko`** (`camera.ko` built from `camera-kernel` with `drivers/oplus/`) | `vendor/qcom/opensource/camera-kernel/drivers/oplus/{cam_sensor_module,cam_utils}` |
| `VENDOR_EDIT` in `drivers/input/misc/vl53L1/kona/stmvl53l1_module.c:2414` | **Laser AF (`vl53l1`) NOT present on Find X3 (20061).** `final-effective.dts` has **0** `vl53l1` nodes; `vl53l1_daemon_main` crash-loops only because the shared ColorOS ODM/vendor init starts it unconditionally for sibling SM8250 models (e.g., Find X3 Pro / OP8 Pro). Harmless noise unless muted in init/prop. | **P3** | N/A (not populated on Find X3) | N/A |

---

### Subsystem 10: Scheduler / Memory / ZRAM / HANS / Storage (UFS/F2FS/EXT4) / Security / ProjectInfo
### 子系统 10：调度 / 内存 / ZRAM / 墓碑 HANS / 存储 / 安全 / 项目信息

**Important Core-Image Finding:** Per `boot19/DT_AUDIT_CPUFREQ_PAS.md`, `CONFIG_ARM_QCOM_CPUFREQ_HW` is **not set** in `out-ksu/.config:623`, which is a major contributor to **slow boot** (CPUs stuck at boot frequency without EPSS cpufreq scaling!).

| 4.19 Macro / Config & Representative File:Line | Real Bug / Hardware Feature Fixed (Linked to Find X3) | Priority | Delivery Path | 5.15 Reference in `oneplus11_a16` |
|---|---|---|---|---|
| *(Non-OPLUS QCOM core gap)* `CONFIG_ARM_QCOM_CPUFREQ_HW=n` (`out-ksu/.config:623`) + DT `qcom,cpufreq-hw` (`final-effective.dts:17114`) | **Slow boot & no CPU frequency scaling.** `qcom-cpufreq-hw` is disabled in 5.15 `Image` AND DT has 4.19 compatible `qcom,cpufreq-hw-epss` + invalid GCC clock ID `0xd1` (209) instead of `0x00` (`GPLL0`). | **P0** (Slow boot / perf) | **Requires core `Image` rebuild** (or build `qcom-cpufreq-hw.ko` tristate if symbols match) + **DT fix** | `kernel_platform/msm-kernel/drivers/cpufreq/qcom-cpufreq-hw.c` |
| `CONFIG_OPLUS_ZRAM_OPT` + `OPLUS_FEATURE_ZRAM_OPT` + `oplus_nandswap` (`drivers/block/zram/hybridswap/hybridswap_swapd.c:20-1588`, `drivers/soc/oplus/oplus_nandswap/`) | **ColorOS RAM Expansion (HybridSwap / ZRAM+NAND swap) & LZ4K/ZSTD.** Improves app retention on 8 GB Find X3 under ColorOS 13/14 memory pressure. | **P1** | **Out-of-tree `.ko`** (`zram` / `hybridswap_zram`) | `vendor/oplus/kernel/mm/hybridswap_zram/` & `zram_opt/` |
| `CONFIG_OPLUS_HANS` / `OPLUS_FEATURE_HANS_FREEZE` (`drivers/android/binder.c`, `drivers/soc/oplus/`) | **ColorOS HANS app freezer.** `oplus_hans.ko` is **already loaded** in `boot-18`, but without core binder/net vendor hooks enabled in `Image`, binder-freeze wakeup notifications may be incomplete. | **P2** | Already `.ko` (full binder hook needs `CONFIG_ANDROID_VENDOR_HOOKS=y`, already in GKI) | `vendor/oplus/kernel/hans/` |
| `OPLUS_FEATURE_SCHED_ASSIST` (285 hits), `CONFIG_OPLUS_FEATURE_FRAME_BOOST`, `QOS_SCHED`, `EAS_OPT`, `SCHED_UX_PRIORITY`, `CPU_AUDIO_PERF`, `AUDIO_OPT`, `CPU_JANKINFO`, `GAME_OPT`, `LOCKING_STRATEGY`, `LOCKING_OSQ`, `BINDER_STRATEGY`, `UXIO_FIRST` | **ColorOS UX thread priority, frame-boost, audio-perf & locking optimizations.** Note: `e5-src/kernel/oplus_cpu/sched/` **already has** 5.15 Kconfig/code for `SCHED_ASSIST`, `FRAME_BOOST`, `EAS_OPT`, `QOS_SCHED`, `AUDIO_OPT`, `CPU_JANKINFO`, all currently `=n` in `out-ksu/.config`! | **P2** (UX smoothness) | **Out-of-tree `.ko`** (via `vendor/oplus/kernel/cpu/sched/` GKI hooks) OR enable in next `Image` rebuild | `vendor/oplus/kernel/cpu/sched/*` & `e5-src/kernel/oplus_cpu/sched/` |
| `OPLUS_FEATURE_MULTI_FREEAREA` (90 hits), `CONFIG_OPLUS_UXMEM_OPT`, `OPLUS_FEATURE_MEMORY_ISOLATE`, `MULTI_KSWAPD`, `PROCESS_RECLAIM`, `DYNAMIC_READAHEAD`, `ION_BOOSTPOOL`, `LOWMEM_DBG`, `MEMLEAK_DETECT` (`mm/`) | **Memory anti-fragmentation, UX reclaim priority, ION camera boost-pool.** `mm_boost_pool` helps camera fast-launch allocation; `uxmem_opt`/`process_reclaim` reduce jank. | **P2** | **Out-of-tree `.ko`** (most ported to GKI hooks in `oneplus11_a16`) | `vendor/oplus/kernel/mm/{uxmem_opt,process_reclaim,kswapd_opt,dynamic_readahead,mm_boost_pool,memleak_detect}` |
| `CONFIG_OPLUS_FEATURE_OF2FS` (191 hits), `OEXT4` / `EXT4_ASYNC_DISCARD` (31 hits), `OPLUS_FEATURE_UFSPLUS` (73 hits), `PADL_STATISTICS`, `UFS_SHOW_LATENCY`, `IOMONITOR`, `BLK_MONITOR` (`fs/f2fs/`, `fs/oext4/`, `drivers/scsi/ufs/`) | **F2FS/EXT4 async discard & UFS HPB/TurboWrite (`UFSPLUS`) + I/O latency monitoring.** Note: 5.15 mainline F2FS & `ufs_qcom` already include upstream async-discard, HPB, and WriteBooster (superseding much of 4.19 `OF2FS`/`UFSPLUS`). `FILE_MONITOR` & `STORAGE_IO_METRICS` are already `=y` in 5.15. | **P2** (`IOMONITOR`) / **P3** (`OF2FS`/`UFSPLUS` largely superseded by 5.15 upstream) | **Requires `Image` rebuild** for FS/UFS inline patches; `.ko` for `storage_feature_in_module` | `vendor/oplus/kernel/storage/` |
| `CONFIG_OPLUS_FEATURE_OPROJECT`, `PROJECTINFO`, `DEVICE_IFNO`, `CMDLINE`, `CHIP_SOC_NODE` (`drivers/soc/oplus/system/oplus_project/`, `project_info/`, `device_info/`) | **Project ID (20061), hardware version, `/proc/devinfo/*`, boot mode.** **Already covered** in `boot-18` by `oplus_project.ko`, `oplusboot.ko`, `boot_mode.ko`, `device_info.ko`! Verify `/proc/devinfo/lcd` exists (referenced by FP HAL in `live-recon-20261207.txt:40`). | **P1** (verify `/proc/devinfo/lcd`) | **Out-of-tree `.ko`** (already loaded) | `vendor/oplus/kernel/boot/{oplus_project,project_info,cmdline_parser}`, `kernel/device_info/device_info/` |
| `CONFIG_OPLUS_SECURE_GUARD`, `ROOT_CHECK`, `MOUNT_BLOCK`, `EXECVE_BLOCK`, `KEVENT_UPLOAD`, `SELINUX_CONTROL_LOG` (`OplusKernelEnvConfig.mk:152-180`) | **OPLUS RootGuard / MountGuard / ExecveBlock.** **DO NOT PORT** — conflicts directly with KernelSU / rooted bringup workflow! | **P3** (explicitly undesirable) | N/A | `vendor/oplus/kernel/secureguard/` (skip) |

---

## 3. Actionable Roadmap / 可执行路线图

### 3.1 Top Items for `boot-19` / `boot-20` WITHOUT Rebuilding `Image` (`.ko` + DT + INI Only)
### 无需重建 `Image` 即可合入 `boot-19` / `boot-20` 的高优先级项

1. **[P0 — Sleep-Death] Fix `qca_cld3_wlan` `s2idle` WoW/CDP bus suspend hang (`-110`):**
   - Root evidence: `sleepdeath-kmsg-slot0.log:11160-11384` stops inside `__wlan_hdd_bus_suspend` after `pmo_core_is_wow_applicable: lpass enabled, enabling wow`.
   - Action: Tune `WCNSS_qcom_cfg.ini` (disable WoW / LPASS WoW / adjust bus suspend) and/or patch `qca_cld3_wlan.ko` + `cnss2.ko`, plus deploy `qcom_pmicwd.ko` & `qcom_pmic_monitor.ko` (from `oneplus11_a16/vendor/oplus/kernel/dfr/qcom/`) so any future suspend lockup triggers a clean PMIC watchdog reset + kmsg/minidump instead of silent death.
2. **[P0 — Fingerprint] Pack already-built `oplus_fp_common.ko` + `goodix_optical_fp.ko`:**
   - Already compiled & verified in `bringup-20261207/fp/` with `-DFINGERPRINT_GKI_DISABLE` matching ColorOS 4.19 HAL netlink ABI; verify `/proc/devinfo/lcd` and `msm_drm.ko` `oplus_onscreenfingerprint` HBM dimlayer hooks.
3. **[P0 — Sensors & Stop `sscrpcd` Spam] Pack `sensors_ssc.ko` + port `oplus_sensor_devinfo.ko` + SLPI PAS DT:**
   - `sensors_ssc.ko` is already built in `bringup-20261207/sensors/`; convert `/soc/qcom,ssc@5c00000` to `qcom,kona-slpi-pas` (resolving PAS probe blockers noted in `boot19/DT_AUDIT_CPUFREQ_PAS.md`) and add `oplus_sensor_devinfo.ko` from `oneplus11_a16/vendor/oplus/sensor/kernel/oplus_sensor_devinfo/` for TCS3408 ALS (`als-row-coe = 110`) and proximity calibration.
4. **[P0 — Microphone & Audio Routing] Add `OPLUS_FEATURE_MIC_VA_MIC_CLK_SWITCH` & Kona OPLUS machine/SmartPA hooks:**
   - Rebuild `va_macro_dlkm.ko` (from `oneplus11_a16/vendor/qcom/opensource/audio-kernel/asoc/codecs/bolero/va-macro.c`, which already contains the OPLUS `"VA_mic_clk"` kcontrol), plus `oplus_speaker_manager` / `tfa98xx-v6` (`OPLUS_FEATURE_SMARTPA_PM`, `SPEAKER_MUTE`, `TFA98XX_VI_FEEDBACK`).
5. **[P0 — Volume Keys] Fix PM8150 GPIO 6/7 (`volume_up`/`volume_down`) DT pinctrl / `pinctrl-spmi-gpio`:**
   - Not an OPLUS macro gap; audit `pinctrl-0 = <0x78b 0x78c>` pull-up/input configuration and `qpnp_pon` RESIN interaction in DT/module.
6. **[P0 — NFC] Build NXP SN100T NFC `.ko`:**
   - Port from `oneplus11_a16/vendor/nxp/opensource/driver/nfc/` matching existing DT node `compatible = "qcom,nq-nci"` (`final-effective.dts:8272`).
7. **[P0/P1 — Wired Fast Charging & USB Stability] Port MP2650 + OPLUS short-check + USBPD/DWC3 OPLUS hooks:**
   - Stage 1 (`boot-19`/`20`): Port `dwc3-msm` & `phy-msm-snps-hs` `OPLUS_FEATURE_CHG_BASIC` patches (to retire the `fx3-persist.sh` `dwc3` PM-off hack) and `oplus_mp2650` + `oplus_short` safety interlocks from `oneplus11_a16/vendor/oplus/kernel/charger/v1/` for safe 9V/18W PD; Stage 2: `oplus_rk826` (65W SuperVOOC 2.0) and `oplus_nu1619` (30W AirVOOC).
8. **[P0 — Camera & Baseband] Out-of-tree `camera.ko` + Coordinated ESOC/MHI Cohort:**
   - Camera: build `camera-kernel` with `drivers/oplus/` from `oneplus11_a16/vendor/qcom/opensource/camera-kernel/`.
   - SDX55M Baseband: follow `modem/SDX55M_BASEBAND_AUDIT.md` (requires rebuilding `mhi.ko` + `cnss2.ko` + `qrtr-mhi.ko` + `esoc` + `oplus_mdmfeature.ko` as one ABI cohort).
9. **[P1 — Stability/DFR `.ko` Bundle]:**
   - `oplus_phoenix.ko`, `shutdown_detect.ko`, `last_boot_reason.ko`, `hung_task_enhance.ko`, `subsys_sleep_monitor.ko` — all already exist as 5.15 GKI modules in `oneplus11_a16/vendor/oplus/kernel/{boot,dfr,power}/`.

---

### 3.2 Top Items That Genuinely Justify a Future Core `Image` Rebuild
### 真正值得在未来重建核心 `Image` 的项目（以及为何无法仅靠 `.ko` 解决）

| Item / 项目 | Why `.ko` Cannot Replace It / 为何无法用 `.ko` 替代 | Impact on Find X3 / 对 Find X3 的收益 |
|---|---|---|
| **1. `CONFIG_ARM_QCOM_CPUFREQ_HW=y` (or `=m`)** | Currently `=n` in `out-ksu/.config:623`. Even if built as a module, `qcom-cpufreq-hw` is tightly coupled to early boot CPU policy registration (`arch_initcall`) and requires matching DT fix (`compatible = "qcom,cpufreq-epss"`, `alternate = <&gcc 0>`). | **Directly fixes slow boot** and restores full SM8250 3-cluster EPSS dynamic frequency scaling & thermal throttling. |
| **2. `OPLUS_BUG_STABILITY` async `sys_sync_queue()` in `kernel/power/suspend.c`** | `enter_state()` in `kernel/power/suspend.c` is built-in core PM code with no GKI vendor hook to replace the synchronous `ksys_sync()` call with an abortable workqueue. | Eliminates suspend-entry I/O stalls and reduces screen-on wakeup latency during `s2idle`. |
| **3. `CONFIG_OPLUS_FEATURE_PANIC_FLUSH` in `kernel/panic.c`** | `panic()` runs with interrupts/preemption constrained after `smp_send_stop()`; flushing UFS/block caches reliably before reboot requires hooking `panic()` before secondary CPUs/IRQ paths are torn down. | Prevents `/data` F2FS corruption and guarantees persistent crash logs survive hard panics. |
| **4. Enable `e5-src` built-in OPLUS Scheduler / Jank / Audio-Perf configs** (`CONFIG_OPLUS_FEATURE_SCHED_ASSIST`, `FRAME_BOOST`, `EAS_OPT`, `QOS_SCHED`, `AUDIO_OPT`, `CPU_AUDIO_PERF`, `CPU_JANKINFO`) | The 5.15 source & Kconfig **already exist** inside `e5-src/kernel/oplus_cpu/sched/` (currently `=n`). Enabling them natively in `Image` (or exporting their hooks cleanly) avoids fragile out-of-tree struct-layout mismatches on `task_struct`/`rq`. | Restores ColorOS UI smoothness, frame-rate stability, and low-latency audio scheduling. |
| **5. `CONFIG_OPLUS_FEATURE_PHOENIX` early `init/main.c` boot-stage markers + `OPLUS_FEATURE_POWERINFO_STANDBY` `irqchip` wakeup logging** | `start_kernel()` boot stages (`KERNEL_MM_INIT_DONE`, `KERNEL_LOCAL_IRQ_ENABLE`) and `drivers/irqchip/` GIC/PDC wakeup-IRQ attribution execute inside built-in core code before any `.ko` can load. | Complete boot-time profiling (for slow-boot regressions) and exact hardware wakeup-IRQ attribution for `s2idle` debugging. |

---

*End of Audit / 审计结束.*
