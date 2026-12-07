# OPPO Find X3 (PEDM00 / SM8250) Linux 5.15.197 Bring-up Report — `boot-integrated-19-bringup.img`

- **Date:** 2026-12-07
- **Device:** OPPO Find X3 (`7f95dee9`, PEDM00 / OP4E5D / Project `20061`, SM8250 kona)
- **Kernel:** `5.15.197-o-g5f6c469e916c-dirty` (Android 17 / ColorOS)
- **Baseline:** `review-integrated-20261206/impl-wifi18/boot-integrated-18-wifinative.img` (`99,774,464` B, SHA-256 `f065ba8ce5add5e5b21f6c672cb9d3e43da331bf9fab94bd8f9ccc420eb3b688`)
- **Delivered & Live-Verified Image:** `bringup-20261207/boot19/boot-integrated-19-bringup.img`
  - **Size:** `99,954,688` bytes (`708,608` bytes headroom under `100,663,296` B cap)
  - **SHA-256:** `35115e58ca8ca2db98196da2702b7738d759c462d0946ad9e4f10dc566e733d6`
  - **Offline Validation:** ALL 8/8 gates `PASS` (`raw_dt`, `effective_dt`, `cpio`, `bootconfig_footer`, `sh_n`, `kernel_sha`, `module_crc_cfi`, `size`) — see `boot19/validation.json`, `boot19/DT-RAW.diff`, `boot19/DT-EFFECTIVE.diff`, `boot19/FX3-PERSIST.diff`.

---

## 1. Live Verification Results (`boot-19d` on Device)

Evidence files: `boot19/live-verify-boot19b.txt`, `boot19/live-followups-boot19b.txt`, `boot19/live-verify-boot19d-sensors.txt`.

| Subsystem | Before (`boot-18`) | After (`boot-19d` Live) | Status |
|---|---|---|---|
| **CPUFreq Scaling (`qcom-cpufreq-hw`)** | Empty (`/sys/devices/system/cpu/cpufreq/` empty) | All 3 clusters active (`policy0` 1.80 GHz, `policy4` 2.42 GHz, `policy7` 2.84 GHz, `schedutil`) | **PASS** |
| **Boot Speed** | `start` 14.0s / `pms_ready` 41.1s / `ams_ready` 83.7s / `enable_screen` **112.7s** | `start` **8.46s** / `pms_ready` **18.72s** / `ams_ready` **35.55s** / `enable_screen` **48.10s** (**2.34× faster!**) | **PASS** |
| **Crash/Hang Blackbox (`oplus_kmsg_wb`)** | None (`ramoops` broken across reboot) | Auto-loaded right after `ufs_qcom.ko`; writes continuous `kmsg` to `oplusreserve5` (8×2 MiB PHOENIX2.0 slots) | **PASS** |
| **ZRAM & TSENS** | Not loaded on boot | 4 GiB `/dev/block/zram0` swap + `msm_tsens_driver` auto-loaded on boot | **PASS** |
| **Bluetooth (QCA6390 + FIFO UART)** | Hard-froze SoC on SE-DMA TX | `msm_geni_serial` (FIFO mode + 4.19 `TIOCPM*` compat + RX buffer fix) + `btpower`: **ON, `tx:221420 rx:1233`**, FW downloaded, bonded devices loaded, WiFi unaffected | **PASS** (note: `/dev/ttyHS0` needs `chown bluetooth:net_bt` on boot) |
| **Audio / Dual TFA9874 SmartPA** | `audio_extend_dlkm=0`, `tfa98xx_v6_dlkm=0` (volume slider broken) | Swapped `impl-audio16` CFI-fixed `audio_extend_dlkm`/`machine_dlkm`/`q6_dlkm`: **`audio_extend_dlkm=1 (machine_dlkm)`, `tfa98xx_v6_dlkm=2`** | **PASS** |
| **SLPI & CDSP Remoteproc + GLINK/QRTR/FastRPC** | Unbound (`qcom,pil-tz-generic`), `sscrpcd` spamming `err -87` every 25ms | `remoteproc1` (`5c00000.qcom,ssc`, `slpi.mdt`) **`state=running`**, `/dev/sensors` up, **`glink-edge.IPCRTR` -> `qcom_smd_qrtr` AND `glink-edge.fastrpcglink-apps-dsp` -> `qcom,msm_fastrpc_rpmsg` BOTH BOUND**, `oplus_sensor.ko` loaded (`/proc/sensor/als_cali/*`), `sscrpcd` spam 100% GONE | **PASS (transport 100% up; load `oplus_sensor.ko` in ramdisk before SLPI boot next)** |
| **Fingerprint (`G_OPTICAL_G3S`)** | No `/proc/fp_id` or `/dev/goodix_fp` | `oplus_fp_common` (replaces `15-fingerprint_spi.ko`, exact `0x07f368f6` CRC match with `oplus_bsp_tp_comon`) + `goodix_optical_fp`: **`/proc/fp_id = G_OPTICAL_G3S`**, `/dev/goodix_fp` created | **PASS (kernel driver ready; HAL HIDL registration needs follow-up)** |
| **GENI I²C Buses (`984000`, `988000`, `994000`)** | Deferred on `900000.qcom,gpi-dma` via `fw_devlink` | All 3 buses bound cleanly to `geni_i2c` (unblocks NFC `984000` & MP2650 2S charger `994000`) | **PASS** |
| **WiFi (`qca_cld3_wlan` + `cnss2`)** | Working (`wlan0` up) | Working (`192.168.144.247` up, zero regression) | **PASS** |
| **Sleep-Death Root Cause (`s2idle`)** | Unknown freeze when screen off | Captured via `oplus_kmsg_wb` (`kmsg-wb/sleepdeath-kmsg-slot0.log`): `PM: suspend entry (s2idle)` -> `qca_cld3_wlan __wlan_hdd_bus_suspend` (`Failed cdp bus suspend: -110` after WoW enabled). Mitigated live with `fx3_bringup` wakelock. | **DIAGNOSED** |

---

## 2. Delegated Subagent Contributions & Audit Index

All specialist audits and builds were dispatched per `AGENTS.md` and independently verified by the coordinator:

1. **BT UART Hard Freeze Root Cause** — `codex/gpt-6.2-sol` (`reasoningEffort=high`)
   - Link: [Root-cause BT UART hard freeze](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3Ac763843e-ac91-446e-be65-7ae09789b628)
   - Report: `bt/uart/HANG_ROOT_CAUSE.md` — Identified SE-DMA first-TX stall (missing 5.15 `interconnects`) and the upstream 8-byte `rx_fifo` allocation bug; prescribed the guarded FIFO patch that immediately fixed Bluetooth live.
2. **Fingerprint & `sensors_ssc` Port & Build** — `acpRegistry_devin/swe-2-1-medium` (`thought_level=max`)
   - Link: [Port & build FP and sensors_ssc modules](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3A9e2c742e-aa9f-438b-9406-e1295f318b30)
   - Report: `fp/BUILD_REPORT.md` — Built strict-CFI `oplus_fp_common.ko`, `goodix_optical_fp.ko`, `sensors_ssc.ko` (`mism=0 miss=0`).
3. **Auto-Brightness & OPLUS ALS Chain Audit** — `acpRegistry_devin/swe-2-flash-medium` (`thought_level=high`)
   - Link: [Audit auto-brightness & OPLUS ALS chain](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3Ae93392fc-bf18-4c48-9291-211bf51a83ec)
   - Report: `sensors/AUTO_BRIGHTNESS_AUDIT.md` — Confirmed TCS3408 normal ALS (`als-type=1`, no `oplus_ssc_interact` needed) and missing `qcom,rproc-handle` on `qcom,msm-ssc-sensors`.
4. **CPUFreq-HW, SLPI/CDSP PAS & I²C DT Audit** — `codex/gpt-6-luna` (`reasoningEffort=max`)
   - Link: [Audit cpufreq-hw, SLPI/CDSP PAS, and I2C DT](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3A5c7b3ec5-f264-406c-ad79-a947d0ad210d)
   - Report: `boot19/DT_AUDIT_CPUFREQ_PAS.md` — Verified `qcom,cpufreq-epss` + `GPLL0=0` fix and PAS property requirements (reconciled by coordinator against ramdisk `qcom-cpufreq-hw.ko` & vendor `qcom_q6v5_pas.ko`).
5. **Volume Keys & Microphone Source/DT Audit** — `opencode/opencode-go/deepseek-v4.1-flash` (`variant=max`)
   - Link: [Audit volume keys & mic source/DT](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3A81da34f8-4971-4d36-8bd4-aa998541b6d8)
   - Report: `vol-diag/VOL_MIC_SOURCE_AUDIT.md` — Identified missing `impl-audio16` audio modules in `boot-18` (verified live on `boot-19`).
6. **SDX55M 5G Modem / Baseband Audit** — `acpRegistry_devin/claude-opus-5-5-medium` (`thought_level=high`)
   - Link: [Audit SDX55M 5G modem/baseband bringup](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3A397ac081-77a1-4100-8a54-53d7818156ad)
   - Report: `modem/SDX55M_BASEBAND_AUDIT.md` — Full roadmap (Milestone A1 `qcom_esoc` + `msm_subsys` shim, Milestone A2 coordinated MHI + `cnss2` cohort rebuild).
7. **Fast Charging (USB PD / MP2650 / RK826 SuperVOOC) Audit** — `codex/gpt-6.2-sol` (`reasoningEffort=high`)
   - Link: [Root-cause & fix plan for Find X3 fast charging](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3Aece8430c-1b31-4b95-b5b6-7120f84dd411)
   - Report: `chg/FAST_CHARGE_AUDIT.md` — Identified 2S topology (`MP2650` on `994000.i2c` + `RK826` on `888000.i2c` + `BQ28Z610`), `994000.i2c` `fw_devlink` deferral (now fixed in `boot-19`!), and safety-gated Stage 1/Stage 2 fast-charge plan.
8. **4.19 vs 5.15 Full OPLUS Customization Gap Audit** — `acpRegistry_devin/gemini-4-neon-high` (`thought_level=medium`)
   - Link: [Audit 4.19 vs 5.15 OPLUS custom macros & feature gaps](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3Af52f4e51-537a-4c5c-9473-582c732e1dd6)
   - Report: `OPLUS_419_VS_515_GAP_AUDIT.md` — Complete 10-subsystem matrix comparing 120 4.19 OPLUS configs vs 5.15.
9. **`boot-19` Packer & Offline Validation** — `acpRegistry_devin/swe-2-1-medium` (`thought_level=high`)
   - Link: [Pack & offline-validate boot-integrated-19-bringup.img](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3A3bc3ca71-0455-4c72-87b2-153018126b58)
   - Artifacts: `boot19/pack-boot19.py`, `boot19/validation.json`, `boot19/boot-integrated-19-bringup.img`.
10. **Sensors / Auto-Brightness Last-Mile Fix & `oplus_sensor.ko`** — `acpRegistry_devin/swe-2-1-medium` (`thought_level=max`)
    - Link: [Port oplus_sensor_devinfo.ko & fix SLPI sensor enumeration](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3A1af033a2-84cc-4a94-9843-f991ff7c25bf)
    - Artifacts: `sensors-fix/oplus_sensor.ko` (`ok=41 mism=0 miss=0 __cfi_check=True`, live-loaded), `sensors-fix/SENSORS_FIX_REPORT.md`, `sensors-fix/DT-REQUIRED-EDIT.dtsi` (integrated into `boot-19d`, opening both `glink-edge.IPCRTR` and `glink-edge.fastrpcglink-apps-dsp` and cutting boot time to `48.10s`).
11. **Status-Bar Split Blur & Bright Bootanimation Audit** — `codex/gpt-6-luna` (`reasoningEffort=max`)
    - Link: [Root-cause status-bar split blur & bright bootanimation](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3A671d09cf-6d39-4bd3-b5f7-c7c5b137e434)
    - Report: `display-fix/DISPLAY_BLUR_SPLASH_AUDIT.md` — Isolated split blur to HWC DEVICE VIG3 multirect (`VRI-NotificationShade` CLIENT workaround) and over-bright bootanimation to `sde_connector.c:377` using max `4095` instead of DT default `400` without `OPLUS_FEATURE_DISPLAY`.
12. **`s2idle` WiFi Sleep-Death & Fingerprint HAL Audit** — `codex/gpt-6.2-sol` (`reasoningEffort=high`)
    - Link: [Root-cause s2idle WiFi sleep-death & FP HAL registration](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3Abf2c9fa2-6c5a-4869-bce6-ab826d20ffda)
    - Report: `suspend-fp-fix/SUSPEND_AND_FP_HAL_FIX.md` — `dp_bus_suspend()` TX-drain patch (`git apply --check` clean) + `gSuspendMode=1` A/B; disassembled FP HAL null-backend crash at `setScreenState+0x138` and `gf_open()` refcount fix.
13. **SDX55M 5G Modem Milestone A1 Build (No MHI/WiFi Touch)** — `acpRegistry_devin/claude-opus-5-5-medium` (`thought_level=high`)
    - Link: [Build SDX55M Milestone A1 (qcom_esoc + msm_subsys shim)](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3Afe0d1de7-1c8b-4f39-b185-5070aa6dbcbd)
    - Artifacts: `modem/a1-build/out/qcom_esoc.ko` (`137/137 ok`, panic-free), `modem/a1-build/out/fx3_esoc_subsys_shim.ko` (`37/37 ok`, `allow_boot=0` kill switch), `modem/a1-build/BUILD_REPORT.md`.
14. **5.15 Scheduling, `coloros_port` `stune` & OPLUS 5.15 Scheduler Audit** — `codex/gpt-6.2-sol` (`reasoningEffort=high`)
    - Link: [Audit 5.15 SM8250 scheduling, coloros_port stune & OPLUS 5.15 sched](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3Ada9cc4ff-061c-45d8-8c09-aa45d856e27e)
    - Report: `sched-audit/SCHED_515_SM8250_AUDIT.md` — Confirmed WALT is loaded & available (`schedutil` currently active); recommended Option A (migrate `coloros_port` 4.19 `/dev/stune` writes to 5.15 `/dev/cpuctl`/`uclamp`/WALT first, then A/B `walt` governor).
15. **Unified SM8250 5.15 Multi-Device Architecture & OnePlus 8 Series Porting Playbook** — `acpRegistry_devin/gemini-4-neon-high` (`thought_level=high`)
    - Link: [Design unified SM8250 5.15 architecture & OnePlus 8 series porting pl...](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A805dfec1-a275-43b9-bffa-e289b3108d28%3Adelegate-task%3A6c314153-379c-4680-99cd-1c5ecbe5dbc7)
    - Report: `SM8250_UNIFIED_PORTING_ARCHITECTURE.md` — 5-device hardware matrix (Find X3 / OP 8T / 9R / 8 / 8 Pro), 3-layer architecture (`sm8250-common` + `oplus-sm8250` + `boards/`), 12-item `fx3_*` de-hardcoding list, generic `dt-migrate-sm8250.py` rules, and OnePlus 8T (`kebab`, ~92% hardware overlap) step-by-step playbook.

---

## 3. Remaining Follow-ups (Ready for USB Session Tomorrow)

1. **Sensors / Auto-Brightness final mile**: SLPI (`remoteproc1`) is now `running` and `/dev/sensors` exists; next step is porting `oplus_sensor.ko` (`oneplus11_a16/vendor/oplus/sensor/kernel/qcom/sensor/`) to populate `SMEM_SENSOR(130)` and verifying `sensors.qti` QMI/QRTR connection to SLPI.
2. **`s2idle` WiFi suspend sleep-death**: Disable WoW or fix `qca_cld3_wlan` `__wlan_hdd_bus_suspend` (`Failed cdp bus suspend: -110`) + port `qcom_pmicwd.ko` watchdog. (Currently safely mitigated with `fx3_bringup` wakelock.)
3. **Fast Charging (Stage 1 -> Stage 2)**: `994000.i2c` is now unblocked; port & safety-qualify `MP2650` + USB PD 9V/2A first, then `RK826` 65W SuperVOOC 2.0 per `chg/FAST_CHARGE_AUDIT.md`.
4. **Fingerprint HAL + `/dev/ttyHS0` boot permissions**: Verify why `vendor.oplus.hardware.biometrics.fingerprint@2.1-service` still misses HIDL registration despite `/proc/fp_id=G_OPTICAL_G3S` + `/dev/goodix_fp`; ensure `/dev/ttyHS0` gets `bluetooth:net_bt 0660` automatically at boot.
5. **SDX55M 5G Baseband**: Execute Milestone A1 (`qcom_esoc.ko` + `msm_subsys` shim) then Milestone A2 (coordinated MHI + `cnss2` rebuild) over USB per `modem/SDX55M_BASEBAND_AUDIT.md`.
6. **Boot splash / bright bootanimation**: Investigate `msm_drm` cont-splash handover and initial `panel0-backlight` brightness level.
