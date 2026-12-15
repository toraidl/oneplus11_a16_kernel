# SM8250 Linux 5.15 Unified Boot (`ksulkm-mhir7`) Dual-Device Live Verification & Overnight `s2idle` Report

```text
Test ID: sm8250-boot-unified-ksulkm-mhir7-live-and-overnight-20261215
Source Commit: 7cef09999b56a7c867cdd8c943503a8909cb2655
Boot Image SHA256 (Find X3 / boot):   84408c6faa0e61ef641166ed540a4c6426009f5e02d8333d6654346a9ee344ac
Boot Image SHA256 (OnePlus 8T / boot_a): 22662d3af1f1873b2de786c4b7a4e5b7a926ec171fa850fb1215ca9e600795f4
Vendor Image SHA256 (Find X3):  89cfc34dfa4ee3b40f7528a98ef1d58a4f94b5034486c2679119cbba0c490296 (vendor-fx3-5.15-noksu-20261214.img)
Vendor Image SHA256 (OnePlus 8T): 8e8c49bee980fba1507879c1e55ee5f97adfa666a50a6787f7a1e57742231eec (vendor-kebab-5.15-noksu-20261214.img)
Key Module SHA256s:
  - fx3_mhi_pci.ko (r7, KSU module fx3_mhi_pci_r7): 4dc37423f94077755bdee2a704aeaeca140b063ccdba5d3dd29cf5c7f09bd272
  - kernelsu.stripped.ko (LKM v3.3.2 / 32767):      6af26c5d5227a2f1...
  - oplus_kmsg_wb.ko (boot load_first, stripped):   234f01f07e37ec1d... (from 439134d90c3be212)
  - dwc3-msm.ko (shared stripped):                  4d022ed658b51457...
  - qseecom.ko (shared stripped):                   fa461ddb7bac92b3...
Boot Method: recovery->reboot (cold boot after 2026-12-14 23:07 warm-reboot hang forensics)
Gates Run: G0 (8-gate offline) / G1 (live full read-only) / Overnight s2idle + MHI r7 soak (8h–9.5h)
Result: PASS (Online Subsystems & Overnight s2idle/MHI r7) | OPEN CAVEAT: 5.15 warm `adb reboot` hang under cpuidle DTB
Evidence Path: sm8250_boot_unified/verify-20261215/
```

---

## 1. Flash, Backup & Readback Summary (2026-12-14 23:07 CST)

Both devices were backed up in full (`96 MiB`) to `/sdcard` (without overwriting existing `boot_backup_pre_unified_20261214.img`), flashed via ADB Wi-Fi `dd bs=4096 conv=fsync`, and read back after `drop_caches` with 100% SHA-256 parity:

| Device | Partition | Backups Preserved on `/sdcard` | Flashed Image (`out/sm8250-boot-unified-20261214/`) | Readback SHA-256 |
|---|---|---|---|---|
| **OPPO Find X3 (`PEDM00`)** | `/dev/block/by-name/boot` (`sde11`, `12451 × 4096 B`) | `boot_backup_pre_unified_20261214.img` (`79cffe89...`), `boot_backup_20261214_2306.img` (`0d3b6f8a...`) | `boot-fx3-5.15-unified-ksulkm-mhir7-20261214.img` (`50,999,296 B`) | `84408c6faa0e61ef641166ed540a4c6426009f5e02d8333d6654346a9ee344ac` (**100% MATCH**) |
| **OnePlus 8T (`KB2000`)** | `/dev/block/by-name/boot_a` (`sde11`, `12570 × 4096 B`) | `boot_backup_pre_unified_20261214.img` (`7b50783d...`), `boot_a_backup_20261214_2306.img` (`bdff527a...`) | `boot-kebab-5.15-unified-ksulkm-mhir7-20261214.img` (`51,486,720 B`) | `22662d3af1f1873b2de786c4b7a4e5b7a926ec171fa850fb1215ca9e600795f4` (**100% MATCH**) |

---

## 2. Full Read-Only Live Verification (2026-12-14 23:36 CST)

Booted cleanly from Recovery (`misc` clean / zeroed) into Android: Find X3 reached `sys.boot_completed=1` at `+43s` (`uptime=42.31s`), OnePlus 8T at `+69s` (`uptime=62.90s`). Raw captures: [`fx3_verify_20261214.txt`](fx3_verify_20261214.txt), [`kebab_verify_20261214.txt`](kebab_verify_20261214.txt).

| Subsystem / Check | OPPO Find X3 (`PEDM00`) | OnePlus 8T (`KB2000`) | Verdict |
|---|---|---|---|
| **Partition SHA-256 Readback** | `84408c6f...9ee344ac` (`12451 × 4096 B`) | `22662d3a...600795f4` (`12570 × 4096 B`) | **PASS** |
| **Kernel / SELinux / `#BOOTCONFIG`** | `5.15.197-o-g5f6c469e916c-dirty`, `Enforcing`, `bootconfig module_blacklist=mhi_pci_generic`, 18 unified `#BOOTCONFIG` lines | Identical kernel, `Enforcing`, `bootconfig module_blacklist=mhi_pci_generic`, 18 unified `#BOOTCONFIG` lines | **PASS** |
| **KernelSU LKM & Modules** | `ksud 3.3.2 (uapi: 7)`, `Kernel Version: 32767`, `184` loaded modules (`oplus_kmsg_wb` + `kernelsu` live) | `ksud 3.3.2 (uapi: 7)`, `Kernel Version: 32767`, `188` loaded modules (`oplus_kmsg_wb` + `kernelsu` live) | **PASS** |
| **Baseband MHI r7 (`fx3_mhi_pci`)** | `mhi_pci_generic` blacklisted; `fx3_mhi_pci` (`sys_link_mode=2`, `max_link_recover=5`) bound to `0002:01:00.0`; `remoteproc0..3=running`; `32` MHI devs; `Q_V1_P14`; `SIM=LOADED,ABSENT`; QRTR NAS/UIM/WDS/DMS online | Same `fx3_mhi_pci` r7 binding; `remoteproc0..3=running`; `32` MHI devs; `Q_V1_P14`; `SIM=ABSENT,ABSENT`; QRTR NAS/UIM/WDS/DMS online | **PASS** |
| **Data Plane (`rmnet_mhi0`)** | `<POINTOPOINT,UP,LOWER_UP>`, `backlog 0b 0p`, `dropped 0`, `tx_ctl_fallback=0`, `in_reset=0` | `<POINTOPOINT,UP,LOWER_UP>`, `backlog 0b 0p`, `dropped 0`, `tx_ctl_fallback=0`, `in_reset=0` | **PASS** |
| **PSCI `cpuidle` & Power Domains** | `psci_idle` / `menu`; `silver-c4` & `gold-c4` active; `cluster-pd` + `cpu-pd0..7` bound; `wake_lock` empty | `psci_idle` / `menu`; `silver-c4` & `gold-c4` active; `cluster-pd` + `cpu-pd0..7` bound; `wake_lock` empty | **PASS** |
| **Wi-Fi / NFC / Alert Slider** | `wlan0 UP` (`0%` ping loss); NFC not yet baked on fx3 | `wlan0 UP` (`0%` ping loss); `/dev/nq-nci` `mState=on`; `tri_state=3` | **PASS** |
| **GPU / Video / Audio / Haptics / Touch / USB** | `Adreno650v3`, `/dev/video32..33`, 61 `/dev/snd`, `i2c@a8c000=400kHz` (`0x61a80`), `/proc/vibrator/touch_style`, `touchpanel`/`qpnp_pon` | Same + `a600000.ssusb` `runtime_status=suspended` | **PASS** |
| **Camera / Sensors** | `/dev/video*` (4), `/dev/synx_device`, `/dev/cvp`, `/proc/qcom_flash`; `37/37` h/w sensors (`tcs3408` ALS) | `/dev/video*` (4), `/dev/synx_device`, `/dev/cvp`; `54/54` h/w sensors (`OPLUS Fusion Light Sensor`) | **PASS** |
| **Optical Fingerprint (Goodix FOD)** | `/dev/goodix_fp` `system:system`, `fps_hal`/`fpay_hal` running (`0` deaths), `cali=1` (see §4) | `/dev/goodix_fp` `system:system`, `fps_hal`/`fpay_hal` running (`0` deaths), `cali=0` (see §4) | **PASS (Note)** |
| **Critical `dmesg` Errors** | `0` (`panic`/`Oops`/`BUG`/`CFI`/`SMMU`/`underflow`/`SOF freeze`/`-25`) | `0` | **PASS** |

---

## 3. Overnight Deep Sleep (`s2idle` + PSCI `cpuidle` + MHI r7) Soak (2026-12-14 23:35 → 2026-12-15 07:36 / 09:01 CST)

Raw captures: [`kebab_overnight_20261215.txt`](kebab_overnight_20261215.txt), [`fx3_overnight_20261215.txt`](fx3_overnight_20261215.txt).

| Metric | OnePlus 8T (`KB2000`, No SIM) | OPPO Find X3 (`PEDM00`, 5G NR_SA SIM) |
|---|---|---|
| **Sample Window / Total Uptime** | `23:35 → 07:36` (`8h 01m`, `28,870s`) | `23:35 → 09:01` (`9h 26m`, `33,994s`; unplugged `01:03` at `83%`) |
| **Monotonic Awake (`dmesg`) / Deep Sleep** | Awake `20m 13s` (`1,213s`) / **Deep Sleep `7h 41m` (`95.8%`)** | Awake `1h 05m` (`3,891s`) / **Deep Sleep `8h 21m` (`88.6%`)** |
| **`s2idle` Cycles (`suspend_stats`)** | **`success = 288`** (`failed_freeze=31`, `failed_suspend=10`; avg ~96s/cycle) | **`success = 1,017`** (`failed_freeze=375`, `failed_suspend=155`, `failed_suspend_late=1`; avg ~30s/cycle) |
| **Screen-Off Idle Drain** | `58% → 42%` over `8.0h` = **`2.0%/h`** (`~40 mA` on `2,017 mAh` 2S est.) | `01:03 → 07:03`: `83% → 65%` over `6.0h` = **`3.0%/h`** (`1,318 → 1,031 mAh ≈ 47.8 mA` on `1,604 mAh` 2S est.) |
| **Standby Battery Temperature** | **`20.2°C`** (cool) | **`17.2°C – 19.1°C`** overnight (cool) |
| **5G Baseband (`fx3_mhi_pci` r7)** | **`M0: 299 / M3: 298`**, `MISSION MODE`, `pending=0`, `32` devs, `remoteproc3=running` | **`M0: 1,169 / M3: 1,168`**, `MISSION MODE`, `pending=0`, `32` devs, `CHN-CT NR_SA` (`ssRsrp=-92 dBm`), `rmnet_mhi0` `5,020 pkt / 918 KB`, `dropped=0, backlog=0p` |
| **PSCI `cpuidle` Residency** | `silver-c4` `889–968s` / core; `gold-c4` `399–989s` / core | `silver-c4` `3,193–3,387s` / core; `gold-c4` `2,751–3,491s` / core |
| **USB / Wi-Fi / Wake Locks** | `DWC3=suspended`, `wlan0 UP` (WoW wake `55.5ms→9.8ms`), `wake_lock` empty | `DWC3=suspended`, `wlan0 UP` (WoW wake `898ms→10.8ms` on `.2.169`), `wake_lock` empty |

**Key Takeaway**:
- Enabling PSCI `cpuidle` + MHI r7 cut 8T overnight standby drain by >50% (`~4.4%/h → 2.0%/h`) and eliminated standby heating on both devices while surviving `298` (8T) and `1,168` (Find X3) live M3↔M0 baseband suspend/resume transitions with zero drops or freezes.
- Remaining `~40–48 mA` (2S `~310–370 mW`) standby floor correlates with `apss=0 / mpss=0 / adsp=0` in `batterystats` (QCA6390 PCIe0 still blocking SoC CXSD/AOSD) plus `[timerfd]` periodic wakeups (`288` on 8T, `1,014` on Find X3) and wireless ADB `qcom_rx_wakelock`.

---

## 4. Fingerprint `mFingerprintEnabled=false` & `fault=20` Read-Only Closure

Read-only inspection of `dumpsys fingerprint`, `dumpsys biometric`, `settings`, `/data/system/users/0/settings_fingerprint.xml`, `/proc/<fps_hal>/fd`, and historical captures confirmed **no fingerprint driver or HAL regression**:
1. **`mFingerprintEnabled = false`**: Both devices currently have **0 enrolled templates** (`count: 0`, `<fingerprints/>` empty) and `oplus_customize_fingerprint_unlock_switch=0` (disabled on `2026-12-11`). `BiometricService` reports `Sensor ID(0)` `oemStrength=15, modality=2, state=0` (`PreAuthInfo Status: 7 = BIOMETRIC_ERROR_NONE_ENROLLED`), with `fps_hal` holding open handles to `/dev/goodix_fp`, `/dev/qseecom`, `ion`, and `dmabuf` (`0` HAL deaths).
2. **`persist.sys.gaia.fingerprint_dev_init_fault = 20`**: Historical persistent counter capped at `20` inside `/data/property/persistent_properties` (present even in stock 4.19 `capture-stock155` and prior `v46`/`v47`/`v60` captures); `/data/persist_log/gaia/exception_log/` is empty.

---

## 5. Open Caveat — 5.15 Warm `adb reboot` Hard Lockup Forensics (2026-12-14 23:07 CST)

- **Incident**: Immediately after flashing `unified-ksulkm-mhir7` on 2026-12-14 `23:07` (when both devices were already running `unified-ksulkm-mhir7`), issuing awake `adb reboot` wedged both devices within `< 500 ms` of `sys.powerctl='reboot,shell'` without kernel panic (ring buffers froze at `fx3 slot 1: 799.878s` and `kebab slot 7: 394.113s`); physical hard reset recovered both to Recovery with intact boot partitions.
- **Offline Elimination**:
  - Kernel `Image` (`5c1e7667`), DTB (`f728c2d8` / `35c84bbc`), and all `138` kept 8T `.ko`s (post `--strip-debug`) are byte-identical vs `i2c400k-cpuidle-mhir7`.
  - Disassembly of `qcom-scm.ko` (`qcom_scm_shutdown` / `qcom_scm_kexec_reboot_notifier`) proved removing `diag_skip_kexec_poweroff_actions=1` only affects `"kexec reboot"`, not `reboot,shell`.
  - Disassembly + ELF `.data`/`.bss` inspection of `pinctrl-msm.ko` proved removing `options pinctrl-msm fx3_diag_*` kept all 7 range/skip defaults identical and only silenced `_dev_info` tracing (`fx3_diag_trace_direction=0`).
  - Furthermore, `fx3 slot 0` at `22:52` (still running pre-unified `i2c400k-cpuidle-mhir7`) already exhibited the exact same early shutdown writeback cutoff (`1615.123s`, `+118 ms` after `reboot,shell`) and stalled `~83s` before resetting.
- **Primary Suspect & Next Action**: PSCI `cpuidle` DTB (`cluster-e3 0x4100c244`) shutdown/reboot race while `CONFIG_QCOM_WDT` is disabled. Because overnight soak proved PSCI `cpuidle` cuts standby drain by >50%, the next engineering step is fixing the reboot path while preserving `cpuidle` (e.g., disabling deep cpuidle states in a `reboot_notifier` and/or A/B testing with the pre-cpuidle comparison build). Until fixed, avoid 5.15 warm `adb reboot` and use Recovery or physical cold reboot.
