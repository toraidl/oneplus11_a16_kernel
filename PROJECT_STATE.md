# Find X3 (PEDM00) 5.15 Bring-Up — Project State (Single Source of Truth)

> **Authority**: Only the **single Coordinator thread** (or the user) may edit this file. Subagents and workers submit reports/diffs; they never update global project state directly.
> **Scope**: OPPO Find X3 (`PEDM00`, SM8250 / Kona + SDX55M `Q_V1_P14` + QCA6390), Android 16 / ColorOS port, Linux `5.15.197-o-g5f6c469e916c-dirty`, SELinux `Enforcing` (`fx3sel.permissive=0`).
> **Note on repo name**: Remote is `oneplus11_a16_kernel.git`, but the active engineering mainline in this workspace is **Find X3 5.15** (`fx3_device_analysis/`). `PROGRESS.md` (1.17 MB) is append-only historical archive; this file is the live state table.

- **Last updated**: 2026-12-09 15:10 CST
- **Governance snapshot tag**: `pre-governance-20261209` (`e63350a69`)
- **Current master HEAD**: `be1695ea4` (includes hardened Stage1b `fx3_rmnet_ctl` source `09cfd764`)
- **Device currently flashed**:
  - `boot`: `boot-integrated-52-dce-wait.img` (`d3e946c0...`, see [IMAGE_MANIFEST.md](IMAGE_MANIFEST.md))
  - `vendor`: `vendor-hardened-stage1b.img` (`d3314b0f...`, flashed 2026-12-09 14:38 CST)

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
| **Baseband Control (ESOC / MHI / SIM)** | `FEATURE-PASSED` | `VERIFIED` | `qcom_esoc` + `mhi_pci_generic` + `qcrild` delayed to `boot_completed=1` | Cold boot: `remoteproc3 (esoc0)=running`, 32 MHI devices (`mhi1_IP_HW0`, `mhi1_RMNET_CTL`), `Q_V1_P14`, `SIM=LOADED`. **Blocker (P1)**: warm-SSR broken (`mhi-pci-generic: Recovery failed: -25`); any `esoc0` vote drop requires physical cold boot. |
| **Baseband Data Plane (`ctnet` / QMAP)** | `FEATURE-PASSED` | `VERIFIED` | `vendor-fb-rmnet-agg.img` (`161549fc`, `rmnet.ko` `aa8c6568` + `mhi_pci_generic` `efcd9c80` + `fx3_rmnet_ctl` `09cfd764`) | **FIXED & `VERIFIED` (2026-12-09 17:27)**: Two-layer root cause resolved: (1) 4.19↔5.15 `IFLA_RMNET_FLAGS` bit shift; (2) missing 4.19 QMAP UL aggregation (`bit 31` + `IFLA_RMNET_UL_AGG_PARAMS` + 10ms bypass / 1ms limit / `hrtimer`). On `161549fc`: `ping` 5/5, DNS 3/3, **300/300 @ 2ms (0% loss, 34.8ms)**, **600/600 @ 1ms (0% loss, 35.0ms)**, **`curl https://www.baidu.com` → `HTTP/1.1 200 OK`**, `mhi_tx=1401` (`data2_tx=1471`, UL aggregation active!), **`backlog=0p, dropped=0`**, `tx_inband_ack=115==rx_dfc_ind=115`, `tx_ctl_fallback=0`, `radio_fatal_markers=0`, `dmesg_modem_fatal=0`, `fx3-health-check.sh` **`PASS (FAIL=0, WARN=0)`**. Pending user video playback + 1× Wi-Fi ON→OFF (G3/G4) + G6 soak to promote to `REGRESSION-PASSED`. |
| **Voice / VoLTE / NR5G Call** | `INVESTIGATING` | `REPRODUCED` | `boot52` (`d3e946c0`) | SIP reaches `ALERTING`; main break is audio parameter forwarding / media init (`VoiceMMode1` hostless patch in `boot47` not hit). |
| **Reboot / Shutdown (`adb reboot` / UI)** | `REGRESSION-PASSED` | `VERIFIED` | `vendor-fa-shutdownfix.img` (`e528c1a8`, `mhi_pci_generic.ko` `efcd9c80`) | **FIXED & `VERIFIED` (2026-12-09 17:15)**: Root cause was `mhi_pci_recovery_work` leaking `MHI_PCI_DEV_PREPARED` (double unprepare -> NULL deref Oops) + `mhi_pci_shutdown` doing graceful BAR MMIO on dead PCIe link. With `efcd9c80`, BOTH controlled `adb reboot` (24 s with active modem `MHI=32`) AND Android UI reboot are **VERIFIED PASS**. |
| **Display (WRPTR / 60-120Hz / AOD)** | `FEATURE-PASSED` | `VERIFIED` | `boot52` (`d3e946c0`, includes WRPTR 0004 fix) | Dialer/UI display stable; brightness "black screen" was slider at 19%. **Open**: AOD→`adb reboot` still wedges without panic — always use physical cold reboot or recovery→fastbootd. |
| **Camera (6 DLKMs)** | `BOOT-PASSED` | `VERIFIED` | `modules.dep` 6 entries + `fx3_camera_modules` at `boot_completed=1` | Modules load cleanly (`camera`, `camcc_sm8250`, `pm8008_*`, `qcom_i2c_pmic`, `leds_qpnp_flash_v2`). Never `rmmod camera` live (freezes device). End-to-end camera capture regression not yet re-verified on `d3314b0f`. |
| **Charging / Fuel Gauge (0x55)** | `PATCHED` | `HYPOTHESIS` | Offline branches `t3/charging-*`, `t3/fx3-gauge-*` | Offline typed facade & 0x55 identity probe work sits on 9 unmerged `t3/*` branches (see §4). Not yet integrated into `master`. |
| **Sensors / Auto-Brightness / Volume Keys / FP** | `BOOT-PASSED` | `VERIFIED` | Enforcing vendor + `boot29..38` fixes | Core boot integration present; full user-facing regression (auto-brightness, volume keys, FP unlock) queued after baseband data plane stabilizes. |

---

## 3. Current Active P0 & P1 Queue

1. **P0 — Baseband Data Plane Window Test (`d3314b0f`)**: User physical cold boot → run `/data/local/tmp/wait_data.sh` in the first 0–25 s after default network appears → determine whether in-band ACK frame format or DFC flow control (Stage 2a/3) is needed.
2. **P1 — Baseband Warm-SSR (`mhi-pci-generic -25`)**: Investigate & fix warm-SSR so `pm-service` vote drop no longer bricks modem until cold boot.
3. **P2 — Subsystem Regression & Integration**: Re-verify WiFi + Cellular coexistence (G1–G6), Voice media path, Camera capture, Auto-Brightness, and integrate audited `t3/*` charging/gauge work.

---

## 4. Pending Hygiene Inventory (Preserved, Not Deleted)

- **Unmerged `t3/*` branches (`ahead=1..2`, 9 branches, all 2026-12-08 charging/gauge/GENI)**:
  `t3/6b9aad01`, `t3/audit-smb5-port-design`, `t3/charging-facade-provider`, `t3/design-gauge-identity-probe`, `t3/eed52c29`, `t3/fx3-charging-provider-registry`, `t3/fx3-gauge-kbuild-gate`, `t3/fx3-provider-registry`, `t3/geni-sameboot-capture`.
- **Dirty `ahead=0` worktree preserved for safety**: `t3/d095dc71` (`/home/bruce/.t3/worktrees/kernel_build/t3-d095dc71-28633ca6fadb2346` has staged index entries; do not remove until audited).
- **Cleaned `ahead=0` branch**: `t3/e5d9-apriv-bracket-candidate` (deleted 2026-12-09).
- **Dirty working tree files in `/home/bruce/kernel_build`**: 154 modified tracked files (mostly 12-04~12-08 `review-battery`, `modem-fix`, `camera-impl`) and ~1,989 untracked logs/build outputs remain untouched until each subsystem owner audits or archives them.
