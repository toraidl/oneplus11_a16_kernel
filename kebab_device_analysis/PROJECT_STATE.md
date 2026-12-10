# OnePlus 8T (KB2000 / kebab) 5.15 Bring-Up — Project State

> **Scope**: OnePlus 8T (`KB2000` / `OnePlus8T_CH` / `kebab`, Project `19805`, SM8250 Kona + SDX55M + QCA6390), ColorOS 17 (`KB2000_17.0.2.301(CN01)`, Android 17), SELinux `Enforcing`, A/B slots (`boot_a`/`boot_b`).
> **Unified Kernel Repo**: `/home/bruce/kernel_sm8250_5.15` (`git@github.com:toraidl/kernel_sm8250_5.15.git`, `OPLUS_TARGET=kebab`).
> **Isolation**: Strictly isolated from OPPO Find X3 (`fx3_device_analysis/` and root `PROJECT_STATE.md`).

- **Last updated**: 2026-12-10 17:15 CST
- **Current device state**: Recovery (`50a390b0`, slot `_a`, `boot_a` still holds `boot-kebab-v25.img` `67865e63...`; stock rollback `boot_ksu.img` `d7f31ee8...` on host). `boot-kebab-v27-pure.img` was booted twice with `fastboot boot` (bootcount 7 = 31 min Android run, bootcount 8 = 81 s early-window capture) — zero partition writes. See `boot-v27-20261210/ONDEVICE-20261210.md`.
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
| **4.19 → 5.15 DT Migration (`dt_migrate.py`)** | `BUILD-PASSED` | `VERIFIED` | Shared tool | R00–R09 complete (`kernel_sm8250_5.15@5f5b48db0`): RPMh `channel@0`, DISP_HF_AXI, `sde-reg-bus` flatten, all QMP PHYs 3→2 + `0xffffffff` strip + `88e8000` reg-offset/pipe_clk + `88eb000` disabled, `ssusb` ICC nom/svs, `apps-smmu` `qcom,active-only`, `cont_splash` phandle, `kgsl` bus-tables + `gmu` `iommu-dma=disabled`. `fdtoverlay` PASS on both Find X3 (`1,144,833` B) and OnePlus 8T (`823,167` B). |
| **Core Boot / SELinux Enforcing (`boot-kebab-v1`..`v27`)** | `BOOT-PASSED` (v27-pure boots to Android userspace; USB/display still open) | `VERIFIED` | Shared `Image` | Root causes VERIFIED (2026-12-10): (1) v20–v23 `keystore2` stall caused by missing `fx3.odm_manifest_dsds=1` cmdline flag (`pack_boot.py` @ `6814c9adb`) — `/odm/etc/vintf/manifest/manifest_telephony_nfc.xml -> /proc/oplusVersion/manifest` broke `libvintf` (`NULL VINTF MANIFEST!: device`); (2) v24–v25 zero-log caused by `wrapper_v24.c` passing `uargs=NULL` to `finit_module` (`-EFAULT`) + `SYS_read` on `/sys/class/block` (`-EISDIR`). Built & offline-verified `boot-kebab-v26-pure.img` (`1dc917f6…`, Enforcing, pure stock init) and `boot-kebab-v26-diag.img` (`c9404b51…`, Permissive, pure-bypass `wrapper_v26_bypass` `94c24422…` writing kmsg + 10 s `logcat` + VINTF/USB probe to `kernel_log`@20–31 MiB). (3) v26-pure run 2 `composer` SIGSEGV loop + `UDC … -19 (-ENODEV)` + `adsprpc cb=0` storm all traced to `dt_migrate.py` R08 writing `/soc/dma_dev` as `"qcom,msm-dma-dev"` with no `memory-region`, so `qcom_dma_iommu_is_ready()` stayed false and `arm-smmu` deferred `-517` forever (fixed @ `a18b904b8`). Then built and **booted** `boot-kebab-v27-pure.img` (`398132f3…`, Enforcing, pure stock `/init`, `/soc/dma_dev = qcom,iommu-dma + <&linux_cma>`, camera `cam_smmu`/`cam-icp_v1` aligned). On-device 2026-12-10: `qcom_dma_iommu soc:dma_dev: assigned reserved memory node linux,cma` @2.050 s, apps-smmu @2.149 s and kgsl-smmu @2.715 s both `probe_success_exit`, zero `-517` deferrals, ADSP FastRPC healthy (no more `cb=0` storm). USB is a separate defect: `dwc3-msm.ko` loads but no `msm-dwc3`/`dwc3`/PHY probe ever runs, so `UDC` writes still return `-19`; display probes in-kernel (DSI PHY/ctrl, SDE, splash) but `surfaceflinger` + `vendor.qti.hardware.display.composer` still die every ~26–51 s. See `boot-v26-20261210/README.md`, `boot-v27-20261210/README.md`, `boot-v27-20261210/ONDEVICE-20261210.md`. |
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

1. **P0 — USB/ADB: SOLVED on v39-pure (`2cda7d83…`)** — Enforcing, stock `/init`, no wrapper: `adb devices` at +75 s. Chain: R11 `qcom,msm-probe-core-init` (DTB) + `usbpd` IIO tolerance + `dwc3-msm` peripheral attach (both module patches under `boot-v39-pure-20261210/patches/`, `cohort-reconcile.py` PASS). Historical detail: v27 kernel+DTB + patched `wrapper_v26_bypass` (`f2b76a47…`), Permissive, dumps `devices_deferred` / `/sys/class/{extcon,udc}` / dwc3-PHY-smb5-pdphy bind lists / SF+composer `wchan`+`stack` into `kernel_log` `20–31 MiB`. v28-diag confirmed `vadc@3100 → smb5 → pdphy → ssphy/ssusb`; R10 (`kernel_sm8250_5.15@ec08e6cd1`) disabled the 4.19-only ADC channels, and on v32 `vadc@3100` + `smb5` both bind (`devices_deferred` now shows only `ssphy`/`ssusb ← pdphy`). Next measured failure: `qpnp-pdphy …: usbpd_create failed: -19` because `policy_engine.c:4734` needs 14 IIO channels from the smb5 IIO provider and the 4.19 DTBO's pdphy node has no `io-channels`/`io-channel-names`. Find X3 is unaffected (its DTBO does not inject `extcon` into `ssusb`, so `of_property_read_bool(node,"extcon")` is false). Options in `boot-v32-diag-20261210/FINDINGS.md`: rebuild `usbpd.ko` (tolerant IIO loop) or `dwc3-msm.ko` (treat extcon -EPROBE_DEFER as absent).
2. **P0 — Display: kernel side complete, userspace HANGS (not a crash loop)**: SDE/DSI/panel/splash/SMMU/GPU all probe, but `surfaceflinger` (pid 1101) and `composer` (pid 1230) stay alive without ever registering `SurfaceFlingerAIDL`; the `state: Z` bursts (66–106 lines/second) are Watchdog `crash_dump64` children, so `logcat -b crash` will be empty. Capture `wchan`/`stack` via v28-diag and re-test under Permissive (Enforcing denies `init.qti.display.sh` getattr and `vendor_display_notch_prop` read).
3. **P0 (Fallback) — Preserve evidence before any partition write**: `kernel_log` (`/dev/block/sde68`, 33,161,216 B) ring header is `PHOENIX2.0` @4 MiB with 8 × 2 MiB slots keyed by `bootcount % 8`; early-boot evidence survives only if the phone is rebooted within ~2–3 min of a run (the ADSP/composer spam overwrites a slot in ~4 min).
4. **P1 — Gate 2 Crash Infrastructure**: Deploy Find X3's `llkd.rc` guard (`khungtask.enable=1`) and previous-slot snapshot collector adapted to `kernel_log` (`/dev/block/sde68`).
5. **P1 — Gate 3 Shared Subsystems (`/vendor/lib/modules/5.15/`)**: Stage Find X3-verified Touch (`S3908`), Wi-Fi/BT (`QCA6390` factory `.ko`), 5G Modem (`SDX55M` + F-b `rmnet.ko` + shutdown fix), Audio/Haptics/Sensors, then 8T-specific Goodix G5/G6 FP, Alert Slider, Camera, and 2S Charging.
