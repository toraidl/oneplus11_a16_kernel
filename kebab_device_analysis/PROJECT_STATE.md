# OnePlus 8T (KB2000 / kebab) 5.15 Bring-Up — Project State

> **Scope**: OnePlus 8T (`KB2000` / `OnePlus8T_CH` / `kebab`, Project `19805`, SM8250 Kona + SDX55M + QCA6390), ColorOS 17 (`KB2000_17.0.2.301(CN01)`, Android 17), SELinux `Enforcing`, A/B slots (`boot_a`/`boot_b`).
> **Unified Kernel Repo**: `/home/bruce/kernel_sm8250_5.15` (`git@github.com:toraidl/kernel_sm8250_5.15.git`, `OPLUS_TARGET=kebab`).
> **Isolation**: Strictly isolated from OPPO Find X3 (`fx3_device_analysis/` and root `PROJECT_STATE.md`).

- **Last updated**: 2026-12-09 20:45 CST
- **Current device state**: Stock/4.19 (`4.19.325-perf+ #170`, slot `_a`, `ro.boot.dtb_idx=9`, `ro.boot.dtbo_idx=3`)
- **First-boot strategy**: `fastboot boot` only (non-destructive, zero partition writes until Gate 1–3 verified)

---

## 1. Evidence & State Legend

- **Evidence grade**: `VERIFIED` | `REPRODUCED` | `HYPOTHESIS` | `REJECTED` | `REGRESSION`
- **Lifecycle state**: `NOT-STARTED` → `DISCOVERED` → `PATCHED` → `BUILD-PASSED` → `BOOT-PASSED` → `FEATURE-PASSED` → `REGRESSION-PASSED` → `INTEGRATED`

---

## 2. Subsystem Bring-Up Matrix

| Subsystem | State | Grade | Shared with Find X3? | Notes & Open Items |
|---|---|---|---|---|
| **Stock Baseline & DTB/DTBO Extraction** | `VERIFIED` | `VERIFIED` | Board-specific | `boot_ksu.img` (`d7f31ee8...`) `dtb[9]` (`kona v2.1 SoC 19805`) + `dtbo_ksu.img` (`57d79aa1...`) `dtbo[3]` (`kona MTP 19805`, `0x4d5d`) verified. |
| **Crash Capture (`kernel_log` / `sde68`)** | `BUILD-PASSED` | `VERIFIED` | **Shared `.ko`** | `oplus_kmsg_wb.ko` (`kernel_sm8250_5.15@2f426ff3a`) auto-probes `oplusreserve5 -> opporeserve5 -> kernel_log`. Compiled with `clang-r450784e` (Strict CFI + ThinLTO). |
| **4.19 → 5.15 DT Migration (`dt_migrate.py`)** | `BUILD-PASSED` | `VERIFIED` | Shared tool | R01–R09 complete (incl. 6 Kona NoC `interconnect@*`, `bcm_voter`, `gcc`/`dispcc`/`gpucc`, `kgsl zap-shader`, `gmu` iommus, dynamic phandles `0x61b..0x623`). `fdtoverlay` PASS on both Find X3 (`1,142,644` B) and OnePlus 8T (`820,978` B). |
| **Core Boot / SELinux Enforcing (`boot-kebab-v1`..`v23`)** | `FAILED` (v1–v19) / early-boot + display probe OK (v20–v22) / userspace stall at keystore2 | `VERIFIED` | Shared `Image` | Three DT fixes verified on device in sequence: RPMh channel@0 (v20: UFS/mounts/second-stage to 156 s), DISP_AHB→HF_AXI clock (v21: `gcc_iface` error gone), sde-reg-bus flatten (v22: MDSS probed, DSI component add OK). Remaining stall is userspace: init blocks at `vdc cryptfs mountFstab` (5.306 s) waiting vold; vold FBE decrypt waits forever for keystore2 registration (keymaster HAL instance2 silent after ion ENOTTY; instance1 TA lookup+send then SIGABRT — same pattern on working FX3). v23 permissive=1 identical → SELinux ruled out. Device rolled back to stock `boot_ksu.img` (`d7f31ee8…`, verified boot_completed=1). External follow-up: first reviewer (Devin Opus 5.5) quota-exhausted; switched at operator request to Devin SWE-2.1 (`swe-2-1-medium`) read-only analysis of the keystore2/keymaster/qseecom registration chain (note FX3 loads qcom-scm with `fx3_shmbridge_nodt=1`, kebab stock init loads it with empty args). No flashes pending until that analysis picks a test. See `boot-v23-20261209/README.md`. |
| **Display (`AMB655X` 1080×2400 60/120Hz DSC)** | `PATCHED` | `VERIFIED` | **100% Shared** | Audited `boot52` `msm_drm.ko`: all `S6E3HC3` patches (`0002`, `0012`, `0014`) are strictly gated on `strstr(panel->name, "S6E3HC3")`; `0001`/`0003`/`0004` are generic DSI CMD fixes. Safe to reuse directly on `AMB655X`. |
| **Touch (`Synaptics S3908` @ `0x4B`)** | `NOT-STARTED` | — | **100% Shared** | Same `oplus_bsp_tp_tcm_oncell` stack as Find X3. |
| **Wi-Fi / BT (`QCA6390` + `998000` FIFO UART)** | `NOT-STARTED` | — | **100% Shared** | Same PCIe RC0 + `qca_cld3_wlan.ko` + `msm_geni_serial` FIFO stack. |
| **5G Baseband (`SDX55M` + QMAP UL agg)** | `NOT-STARTED` | — | **100% Shared** | Directly inherits Find X3 12-09 verified `rmnet.ko` + `mhi_pci_generic.ko` shutdown fix. |
| **Audio (`2x TFA9874` + `WCD938x` + `FSA4480`)** | `NOT-STARTED` | — | **100% Shared** | Use 8T's own `/odm/firmware/` `tfa98xx.cnt`. |
| **Fingerprint (`Goodix G5/G6`, GPIO77 / PWR125)** | `NOT-STARTED` | — | **Shared `.ko`** | DT-driven; verify `G_OPTICAL_19805_G6_*` enum in `goodix_optical_fp.ko`. |
| **Sensors (`SLPI glink-edge` + `oplus_sensor`)** | `NOT-STARTED` | — | **100% Shared** | `kona-19805-sensor.dtsi` (`als-type=2`, `als-row-coe=466`). |
| **Alert Slider (`qupv3_se2_i2c` dual Hall)** | `NOT-STARTED` | — | OnePlus-specific | P2: port `oplus_tri_state_key.ko` under `OPLUS_FEATURE_TRI_STATE_KEY=yes`. |
| **Camera (`PM8008` + 6 DLKMs)** | `NOT-STARTED` | — | **Shared `.ko`** | `pm8008_*` DLKMs already built in Find X3; verify `kona-oem-camera-lemonades_t0.dtsi`. |
| **Charging / Fuel Gauge (2S 65W)** | `NOT-STARTED` | — | **100% Shared** | Same `BQ28Z610 + DA9313 + MP2650 + RK826` topology (no wireless charger). |

---

## 3. Active Queue

1. **P0 — Implement `tools/sm8250/dt_migrate.py`**: Generate migrated 5.15 DTB for `kebab` (`dtb.9.dtb`) and verify `fdtoverlay` against `dtbo.3.dtbo` with zero symbol/phandle errors.
2. **P0 — Audit `msm_drm.ko` for `AMB655X`**: Ensure `S6E3HC3` workarounds are gated by panel compatible.
3. **P0 — Pack & `fastboot boot` `boot-kebab-v1.img`**: Verify Gate 1 (`uname -r`, ADB, `kernel_log` writeback, `AMB655X` display, `S3908` touch).
4. **P1 — Enforcing Vendor Split (`/vendor/lib/modules/5.15/`)**: Stage shared Wi-Fi/BT/Modem/FP/Sensor/Camera modules.
