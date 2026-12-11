# Find X3 (PEDM00) 5.15 Bring-Up — Project State (Single Source of Truth)

> **Authority**: Only the **single Coordinator thread** (or the user) may edit this file. Subagents and workers submit reports/diffs; they never update global project state directly.
> **Scope**: OPPO Find X3 (`PEDM00`, SM8250 / Kona + SDX55M `Q_V1_P14` + QCA6390), Android 16 / ColorOS port, Linux `5.15.197-o-g5f6c469e916c-dirty`, SELinux `Enforcing` (`fx3sel.permissive=0`).
> **Note on repo name**: Remote is `oneplus11_a16_kernel.git`, but the active engineering mainline in this workspace is **Find X3 5.15** (`fx3_device_analysis/`). `PROGRESS.md` (1.17 MB) is append-only historical archive; this file is the live state table.

- **Last updated**: 2026-12-11 17:08 CST
- **Governance snapshot tag**: `pre-governance-20261209` (`e63350a69`)
- **Current master HEAD**: `585a6d5ae` (updating with camera/CVP/SYNX milestone)
- **Device currently flashed (Active Baseline — `fp-ofp-r5`)**:
  - `boot`: `fx3_device_analysis/bringup-20261207/fp-ofp-fix-20261211/r5/boot-fp-ofp-fix-r5-20261211.img` (`384705a435aadd01...`, flashed 2026-12-11)
  - `vendor`: `fx3_device_analysis/bringup-20261207/fp-ofp-fix-20261211/r5/vendor-fp-ofp-r5-20261211.img` (`8898ff50458508c2...`, flashed 2026-12-11 09:50 CST)

---

## 1. Evidence & State Legend

- **Evidence grade**: `VERIFIED` (logs/device proven) | `REPRODUCED` (reliably reproduced) | `HYPOTHESIS` (unproven) | `REJECTED` (disproven) | `REGRESSION` (broke working baseline)
- **Lifecycle state**: `DISCOVERED` → `INVESTIGATING` → `PATCHED` → `BUILD-PASSED` → `BOOT-PASSED` → `FEATURE-PASSED` → `REGRESSION-PASSED` → `INTEGRATED`

---

## 2. Subsystem Status Matrix

| Subsystem | State | Grade | Active Baseline / Artifact | Verified Facts & Open Blockers |
|---|---|---|---|---|
| **Core Boot / SELinux Enforcing** | `REGRESSION-PASSED` | `VERIFIED` | `boot52` (`d3e946c0`) + `vroot2` vendor | Boots cleanly to launcher under `Enforcing` (`fx3sel.permissive=0`). Split module layout enforced ([MODULE_LAYOUT.md](fx3_device_analysis/MODULE_LAYOUT.md)). |
| **Crash Capture (`opporeserve5`)** | `INTEGRATED` | `VERIFIED` | `oplus_kmsg_wb` + `fx3-boot-snapshot.sh` | Active ring buffer in `/dev/block/sdf17` (8 slots × 2 MiB). Do NOT use ramoops/pstore. See [CRASH_LOG_DESIGN.md](fx3_device_analysis/bringup-20261207/freeze-20261208/CRASH_LOG_DESIGN.md). |
| **Wi-Fi (QCA6390)** | `FEATURE-PASSED` | `VERIFIED` | Factory `qca_cld3_wlan.ko` (`b6adc329`) + stock `WCNSS_qcom_cfg.ini` (`202fbf62`) | Connects cleanly with `/dev/wlan -> /dev/null` and `vendor_firmware_file` label. **Decision**: Do NOT recompile `qca_cld3_wlan.ko` from OnePlus 11 A16 source (`a9e57efc` = `REGRESSION`, logo hang). Pending full G3/G6 with cellular. |
| **Baseband Control (ESOC / MHI / SIM)** | `FEATURE-PASSED` | `VERIFIED` | `qcom_esoc.ko` (`db550ad5`) + `mhi_pci_generic.ko` (`5fb69df3`, `fx3-sdx55m-r6`) | Cold & warm boot (`adb reboot` ×3): `remoteproc3=running`, 32 MHI devices, `Q_V1_P14`, `SIM=LOADED`. `fx3_esoc_register_client_hook`, `ESOC_PRIMARY_REBOOT` `AP2MDM_STATUS=0`, `ssctl_instance=0` + `power_off` before `ESOC_FORCE_PWR_OFF`, and `msm_pcie_pm_control(SUSPEND/RESUME)` wired. Phase 1 kernel `remoteproc3 stop/start` PASS (`0` `-25` errors); Phase 3 dynamic Warm-SSR (`remoteproc3/crash`) keeps AP/ADB alive (`0` panic) but hits `msm_pcie_link_train errno=-1` at 179 ms gap (tracked as P1 follow-up). |
| **Baseband Data Plane (`ctnet` / QMAP)** | `REGRESSION-PASSED` | `VERIFIED` | `vendor-esoc-ssr-r2-20261210.img` (`681dc179`, baked `netmgr_config.xml` `7cfe301c` + `rmnet.ko` `22f5d4f3` + `fx3_mhi_net.ko` `3d5bd204` + `fx3_rmnet_ctl.ko` `48148595`) | **FIXED & `VERIFIED` (2026-12-10)**: Root cause was `netmgr_config.xml` `fusion_sda865_sdx55` negotiating 4.19 HW offload (QMAP v5, `kfc_mode=4`, `dl_marker=2`, `mhip=1`, `rmnet_perf=3`, `rmnet_shs=1`). Switched `fusion_sda865_sdx55` to pure software QMAP v1 (`protocol=5`, `kfc_mode=0`, `dl_marker=0`, `mhip=0`, `7cfe301c...`) and baked into `vendor.img`. Verified >358 MB RX, 83,202 UL packets (`pending packets: 0`), real video playback, airplane mode toggle (`rmnet_data3` `ping 5/5`, `curl 200 OK`), and **3/3 consecutive `adb reboot`** under active traffic. |
| **Voice / VoLTE / NR5G Call** | `INVESTIGATING` | `REPRODUCED` | `boot52` (`d3e946c0`) | SIP reaches `ALERTING`; main break is audio parameter forwarding / media init (`VoiceMMode1` hostless patch in `boot47` not hit). |
| **Reboot / Shutdown (`adb reboot` / UI)** | `REGRESSION-PASSED` | `VERIFIED` | `vendor-esoc-ssr-r2-20261210.img` (`681dc179`, `qcom_esoc.ko` `db550ad5` + `mhi_pci_generic.ko` `5fb69df3`) | **VERIFIED PASS (2026-12-10)**: 3/3 consecutive `adb reboot` under active cellular traffic (`reboot,shell`, `remoteproc3=running`, 32 MHI devices, `Q_V1_P14`, `ping 5/5`, `curl 200 OK`, `0` `Recovery failed: -25`) + airplane mode toggle PASS. |
| **Display (WRPTR / 60-120Hz / AOD / FOD HBM)** | `FEATURE-PASSED` | `VERIFIED` | `boot-fp-ofp-fix-r5-20261211.img` (`384705a4`, `msm_drm.ko` `ca02f78f`) | Dialer/UI display stable; `fp_type` kept at `BIT(0)` (`oplus_ofp_is_supported()==false`) to avoid r3's 18-site OFP/ADFR/underflow & outdoor HBM regressions, with legacy FOD HBM + `UI_READY` isolated to `oplus_ofp_notify_fp_press*` + internal `oplus_display_notifier_call_chain()`. Screen-off/wake (`Dozing`<->`Awake`) verified clean (`0` underflow). **Open**: AOD→`adb reboot` still wedges without panic — always use awake `adb reboot` or physical cold reboot / recovery→fastbootd. |
| **Camera / CVP / SYNX / Flash (9 DLKMs)** | `FEATURE-PASSED` | `VERIFIED` | `camera.ko` (`cea2df84`) + `msm-cvp.ko` (`801be961`) + `synx-driver.ko` (`2b25d531`) + `leds-qpnp-flash-v2.ko` (`f244ed4a`) + `videocc-sm8250.ko` (`6afce704`) (+ `camcc`/`pm8008`×3) via KSU overlay `/data/adb/modules/fx3-cam-synx-cvp` on `fp-ofp-r5` | **FIXED & `VERIFIED` (2026-12-11)**: All 5 physical sensors (`IMX766` main, `IMX766_UW` ultrawide, `IMX615` front, `S5K3M5` tele, `GC5035` microscope), `com.oplus.camera` (7.012.64) SAT rear preview/capture (`16.6 FPS`, `3072×4096`), front switch preview/capture (`18.5–21.3 FPS`, `4928×6560`), video preview (`31.1 FPS`), and `/proc/qcom_flash` torch (`max_current=3750`) verified under `Enforcing` with `0` `SOF freeze`, `0` `msm_cvp` errors, `0` SMMU/CFI faults. Key fixes: SYNX bind ops, OPLUS CVP fence pipeline, `qcom,secure-non-pixel` ARP heap (killed Frame 0 hard reset), post-PAS `enable_hw_pc=1` (killed Frame 0 ICA stall, ~1.9 ms/frame), 4.19 `cam_419_csiphy_info` C-PHY compat + Find X3 `1_2_1` regs (killed IMX766 `SOF freeze`). **Pending**: bake 5 updated/new `.ko`s + `modules.dep` + `init.fx3-5.15.rc` into `vendor.img` and disable KSU overlay. Never `rmmod camera` live. See [REPORT.md](fx3_device_analysis/bringup-20261207/camera-cvp-synx-20261211/REPORT.md). |
| **Charging / Fuel Gauge (0x55)** | `PATCHED` | `HYPOTHESIS` | Offline branches `t3/charging-*`, `t3/fx3-gauge-*` | Offline typed facade & 0x55 identity probe work sits on 9 unmerged `t3/*` branches (see §4). Not yet integrated into `master`. |
| **Optical Fingerprint (Goodix FOD)** | `FEATURE-PASSED` | `VERIFIED` | `boot-fp-ofp-fix-r5-20261211.img` (`384705a4`: `qseecom.ko` `75b6280e` + `msm_drm.ko` `ca02f78f`) + `vendor-fp-ofp-r5-20261211.img` (`8898ff50`: baked `goodix_optical_fp.ko` `673fb95f`) | **FIXED & `VERIFIED` (2026-12-11)**: (1) `qseecom.ko` QTEE SHM Bridge + `ureq==ursp` aliasing fix; (2) `msm_drm.ko` isolated legacy FOD `notify_fppress` HBM + internal `oplus_display_notifier_call_chain()` (`fp_type=BIT(0)` preserved, zero display/HBM regression); (3) `goodix_optical_fp.ko` subscribed via `oplus_display_register_client()` and baked into `/vendor/lib/modules/5.15/goodix_optical_fp.ko` (zero runtime `service.d` workaround). Live enrollment verified on device (`mFingerprintEnabled=true`, `HAL deaths: 0`, `/dev/goodix_fp` `system:system`). See [REPORT.md](fx3_device_analysis/bringup-20261207/fp-ofp-fix-20261211/REPORT.md). |
| **Sensors / Auto-Brightness / Volume Keys** | `BOOT-PASSED` | `VERIFIED` | Enforcing vendor + `boot29..38` fixes | Core boot integration present; full user-facing regression (auto-brightness, volume keys) queued. |

---

## 3. Current Active P0 & P1 Queue

1. **DONE — Baseband Data Plane & Warm Reboot (`681dc179`)**: Pure software QMAP `netmgr_config.xml` (`7cfe301c`) + `qcom_esoc`/`mhi_pci_generic` ESOC/PCIe PM lifecycle closure verified across video playback, airplane mode, and 3/3 consecutive `adb reboot`.
2. **DONE — Optical Fingerprint (Goodix FOD) End-to-End Baseline (`384705a4` + `8898ff50`)**: `qseecom.ko` SHM Bridge fix + isolated `msm_drm.ko` legacy FOD HBM/`UI_READY` notifier + baked `goodix_optical_fp.ko` in `vendor-fp-ofp-r5-20261211.img`; live fingerprint enrollment & clean reboot persistence verified with `Enforcing`, `remoteproc3=running`, `wlan0=UP`, `0` HAL deaths.
3. **DONE (Live KSU Overlay) → P0 Bake — Camera / CVP / SYNX / Flash Full Bring-Up**: All 5 sensors + `com.oplus.camera` preview/capture/video + torch verified (`Enforcing`, `0` errors). **Next immediate step**: bake `camera.ko` (`cea2df84`), `leds-qpnp-flash-v2.ko` (`f244ed4a`), `synx-driver.ko` (`2b25d531`), `videocc-sm8250.ko` (`6afce704`), `msm-cvp.ko` (`801be961`) + `modules.dep` + `init.fx3-5.15.rc` into `vendor-cam-synx-cvp-20261211.img` (from `8898ff50`), flash via `recovery -> fastbootd`, disable KSU overlay, and verify G0/G1/G2 + 0.6x/2x/microscope/MP4/HEIF.
4. **P1 — Baseband Dynamic Warm-SSR PCIe Resume Timing**: Add SDX55M PBL PCIe EP readiness wait/retry around `msm_pcie_pm_control(MSM_PCIE_RESUME)` in `mhi_pci_esoc_power_on()` (179 ms gap caused `ltssm_link_train errno=-1`).
5. **P2 — Subsystem Regression & Integration**: Re-verify WiFi + Cellular coexistence (G1–G6), Voice media path, Auto-Brightness, and integrate audited `t3/*` charging/gauge work.

---

## 4. Pending Hygiene Inventory (Preserved, Not Deleted)

- **Unmerged `t3/*` branches (`ahead=1..2`, 9 branches, all 2026-12-08 charging/gauge/GENI)**:
  `t3/6b9aad01`, `t3/audit-smb5-port-design`, `t3/charging-facade-provider`, `t3/design-gauge-identity-probe`, `t3/eed52c29`, `t3/fx3-charging-provider-registry`, `t3/fx3-gauge-kbuild-gate`, `t3/fx3-provider-registry`, `t3/geni-sameboot-capture`.
- **Dirty `ahead=0` worktree preserved for safety**: `t3/d095dc71` (`/home/bruce/.t3/worktrees/kernel_build/t3-d095dc71-28633ca6fadb2346` has staged index entries; do not remove until audited).
- **Cleaned `ahead=0` branch**: `t3/e5d9-apriv-bracket-candidate` (deleted 2026-12-09).
- **Dirty working tree files in `/home/bruce/kernel_build`**: 154 modified tracked files (mostly 12-04~12-08 `review-battery`, `modem-fix`, `camera-impl`) and ~1,989 untracked logs/build outputs remain untouched until each subsystem owner audits or archives them.
