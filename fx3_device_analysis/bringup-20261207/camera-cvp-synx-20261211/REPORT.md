# Find X3 (PEDM00) 5.15 Camera + CVP + SYNX + Flash Bring-Up Report & Baking Plan

- **Date**: 2026-12-11
- **Device**: OPPO Find X3 (`PEDM00`, SM8250 / Kona), `5.15.197-o-g5f6c469e916c-dirty`, SELinux `Enforcing` (`fx3sel.permissive=0`)
- **Status**: `FEATURE-PASSED` / `VERIFIED` (running on flashed `fp-ofp-r5` baseline via KSU bind-mount `/data/adb/modules/fx3-cam-synx-cvp`; ready for `vendor.img` baking)
- **Active Flashed Base**:
  - `boot.img`: `fx3_device_analysis/bringup-20261207/fp-ofp-fix-20261211/r5/boot-fp-ofp-fix-r5-20261211.img` (`384705a435aadd0100ea9246e4348310bcefb1f2e13aba5ce6302d060dbddc44`)
  - `vendor.img`: `fx3_device_analysis/bringup-20261207/fp-ofp-fix-20261211/r5/vendor-fp-ofp-r5-20261211.img` (`8898ff50458508c24167045d19745c06817c2c04c6dfb4aec552f2445406302d`)

---

## 1. Verified 9-Module Cohort & SHA-256 Manifest

All 9 modules passed `fx3_device_analysis/bringup-20261207/camera-impl/verify-modules.py` (`module-validation.json`: `vermagic` exact match, `__cfi_check=true`, `unresolved=[]`, `crc_mismatches=[]`, `unversioned=[]`, `ambiguous_providers=[]`):

| Module | Role | Build Path | SHA-256 |
|---|---|---|---|
| `camera.ko` | Spectra 480 + SYNX + Flash proc + 4.19 CSIPHY C-PHY compat | `camera-impl/out/camera.ko` | `cea2df84877f08694d55eef4383de988874919d79d9a66cd986c729c2fa3a496` |
| `leds-qpnp-flash-v2.ko` | PM8150L Flash/Torch LED (`max_current=3750`) | `camera-impl/out/leds-qpnp-flash-v2.ko` | `f244ed4a9e77848114355ef645d830d6356b306b9263368fd43fbc804946d7ba` |
| `synx-driver.ko` | Global SYNX cross-subsystem fence broker (`/dev/synx_device`) | `synx-impl/out/synx-driver.ko` | `2b25d5313828024960fd2c3d6db04ed6e4e9ea0bd5722ce8c0c4ce170d4df290` |
| `videocc-sm8250.ko` | Kona V2 Video/CVP clock controller (`video_cc_mvs1*`) | `cvp-impl/out/videocc-sm8250.ko` | `6afce704c906d49633db8100baafbcb091c78d387c2e05b650ae7770ac4d1fcc` |
| `msm-cvp.ko` | Iris2 / VPU5 CVP driver (`/dev/cvp`, OPLUS fence + secure ARP heap + HW PC) | `cvp-impl/out/msm-cvp.ko` | `801be9612f61d31fe7fdad74869cb36a225a70149c79c788510bccefc424a17c` |
| `camcc-sm8250.ko` | Kona V2 Camera CC (`qcom,camcc-kona-v2`) | `camera-impl/out/camcc-sm8250.ko` | `97af6d56bdac6e3616c58dd04d519b42abf5138063b985ceec093bf1396fac05` |
| `qcom-i2c-pmic.ko` | PM8008 I2C bridge | `camera-impl/out/qcom-i2c-pmic.ko` | `181e551164e22449d94bc5ab14fcfb0e0fa1d8e44e5ed9a6440e6ebc3c3af0d5` |
| `qcom_pm8008-regulator.ko` | PM8008 camera LDOs | `camera-impl/out/qcom_pm8008-regulator.ko` | `9d683303a6d16fb26242922327f439e1e89701c1057e7fb3f35f532bd5d8179e` |
| `pm8008-pinctrl-gpio.ko` | PM8008 camera GPIOs | `camera-impl/out/pm8008-pinctrl-gpio.ko` | `7425b7fab46cdda5e45983255758cb46fd31705069b5b8c96fc1494f0080dcc8` |

> Authoritative 9-module hash list in [SHA256SUMS](SHA256SUMS).

---

## 2. Root-Cause Chain & Resolution Summary

### 2.1 Flash LED & `/proc/qcom_flash`
- **Issue**: `led:switch_0/max_current` and `/proc/qcom_flash` were missing/misconfigured for OPLUS torch & camera flash HAL expectations.
- **Fix** (`patches/0001-leds-qpnp-flash-v2-fx3-max-current-and-cleanup.patch`, `patches/0002-camera-kernel-synx-flash-and-csiphy-419-cphy.patch`): Restored PM8150L switch `max_current` (`3750` mA) and wired `oplus_cam_flash_proc_init()` in `cam_flash_dev.c`. Verified `echo 1 > /proc/qcom_flash` drives `torch_0=110` / `switch_0=1` and `echo 0` shuts off cleanly.

### 2.2 SYNX Cross-Subsystem Fence Broker (`synx-driver.ko` <-> `camera.ko` <-> `msm-cvp.ko`)
- **Issue**: CamX `SATOfflinePreview_CVP` and `RealTimeFeatureZSLPreviewRaw` failed with `CreateSynxObject() Could not create synx object!` and `SYNX-UMD` failures because 5.15 lacked Kona's `synx-driver.ko` and `camera.ko` was compiled without `CAMERA_KONA_SYNX=1`.
- **Fix**: Ported Kona `synx-driver.ko` (`synx-impl/`), enabled `CAMERA_KONA_SYNX=1` in `camera-impl/build-modules.sh` and `config/kona.mk`, aligned `cvp_handle_cmd_response` / `synx` CFI function-pointer signatures (`__cfi_check` hash `0x416d29b2ffc87066` verified). Device logs confirm `synx: registered bind ops type 0 for cam_sync` and `/dev/synx_device` (`0660 root:camera u:object_r:vendor_synx_device:s0`).

### 2.3 CVP OPLUS Fence Pipeline (`CVP_KMD_SEND_FENCE_CMD_PKT` `0x10001045`)
- **Issue**: Stock `libcvp2.so` submits frames via `0x10001045` (`CVP_KMD_SEND_FENCE_CMD_PKT`). Without `-DOPLUS_FEATURE_CAMERA_COMMON=1`, `msm-cvp.ko` neither initialized `fence_thread_data` (`Wrong inst 0`) nor set `FENCE_BIT` to route `HAL_SESSION_DME_FRAME_CMD_DONE`.
- **Fix** (`patches/0003-msm-cvp-515-port-oplus-fence-secheap-hwpc.patch`): Enabled `-DOPLUS_FEATURE_CAMERA_COMMON=1` and fixed 5 porting bugs: restored `<synx_api.h>`, fixed `cvp_fence_wait()` reversed list traversal + missing `list_del()` UAF, removed unexported 5.15 `sched_setscheduler()`, fixed `IS_ERR(thread)` / `do_exit()` -> `return rc;`, prevented single-frame failure from killing worker kthreads, and added queue cleanup on close.

### 2.4 CVP Frame 0 Hard Reset (`poweron reason hard_reset`) -> Secure ARP DMA Heap
- **Diagnosis**: Binary-searched via runtime `fence_stage` (`1 -> 2 -> 3`) and isolated the instant hard reset to the first `HFI_CMD_SESSION_CVP_DME_FRAME` (`0x401103a`) DMA submission. Ruled out LLCC syscache and ruled out `qcom_scm_mem_protect_video_var` (verified against 4.19 Find X3 `cvp_hfi.c:3986` where Kona CVP's `__protect_cp_mem()` is intentionally a no-op `rc = 0;`, while calling `QCOM_SCM_MP_VIDEO_VAR` returns `rc=-5`).
- **Root Cause**: `msm_smem.c`'s `alloc_dma_mem()` ignored `SMEM_SECURE | SMEM_NON_PIXEL` and allocated the 1 MiB `INTERNAL_PERSIST_1` ARP buffer from non-secure `qcom,system-uncached`, then mapped it into the secure SMMU context bank `cvp_sec_nonpixel` (SID `0x2124`), triggering an XPU/TZ fault and instant SoC reset on Frame 0.
- **Fix**: Routed `SMEM_SECURE | SMEM_NON_PIXEL` to `qcom,secure-non-pixel` (and `SMEM_SECURE` pixel to `qcom,secure-pixel`). Verified via untruncated FW log: `alloc_dma_mem heap=qcom,secure-non-pixel size=1048576 flags=0x15 rc=0` and `BufferChk ImgEnd 500000, bufAddr 26700000+len 100000, CpaEnd 4b000000, isYUV 0, PROTECTED`. Hard resets dropped to zero.

### 2.5 CVP Frame 0 HW Engine Timeout (`CvpICA` Power Handshake) -> `enable_hw_pc=1`
- **Diagnosis**: After eliminating the hard reset, Frame 0 timed out at 500 ms (`session queue wait timeout`) with `NOC_VLD=0x0` and 0 SMMU faults. Fixing a 3-byte struct-padding bug in `cvp_hfi.c:__flush_debug_queue()` (`sizeof(*pkt)` = 28 instead of `offsetof(..., rg_msg_data) + 1` = 25, which had been dropping ~75% of FW logs as `invalid msg size`) revealed the exact stall point: `Starting HW ... CvpICA` -> `PC on is_needed 1 and refcount 0`.
- **Root Cause**: Skipping `__enable_hw_power_collapse()` left `mvs1_gdsc` in software-controlled mode (`REGULATOR_MODE_NORMAL`) instead of handing off `REGULATOR_MODE_FAST` to CVP hardware after PAS auth, causing FW inter-frame power-collapse handshake to wait forever.
- **Fix**: Kept pre-FW skip during cold boot, enabled `enable_hw_pc=1` (calling `__enable_hw_power_collapse()` post-PAS-auth and on resume), restored default `fence_stage=4`, and demoted per-frame logs to `CVP_DBG`. Verified `CvpICA` + `CvpFDU` (`HCD` + `FTEXTURE`) complete Frame 0 in **~1.9 ms** with `Hang Counts: #FDU 0 #MPU 0 #ODU 0 #ICA 0`.

### 2.6 IMX766 / IMX766_UW C-PHY `SOF freeze` & `com.oplus.camera` Black Screen
- **Diagnosis**: Cross-sensor matrix proved all 3 D-PHY sensors (`IMX615` front, `S5K3M5` tele, `GC5035` microscope) streamed cleanly while both C-PHY sensors (`IMX766` main PHY3, `IMX766_UW` ultrawide PHY0) hit `__cam_req_mgr_process_sof_freeze: last_req_id:2` every ~1.2 s, forcing `com.oplus.camera` default SAT (`cameraId 7`) into `PrepareForRecovery()` black-screen loops. `dmesg` caught `CAM_START_PHYDEV: 3, Type: DPHY` on C-PHY `IMX766`.
- **Root Cause**: 4.19 user-space `cam_csiphy_acquire_dev_info` has `uint32_t reserved` (always 0) where 5.15 reads `csiphy_3phase`, and 4.19 `cam_csiphy_info` passes `uint8_t csiphy_3phase; uint8_t combo_mode` at offset 4..5 where 5.15 reads `uint16_t mipi_flags`. As a result, 5.15 configured CSIPHY 3/0 as 2-phase D-PHY and skipped C-PHY data-rate tables.
- **Fix** (`patches/0002-camera-kernel-synx-flash-and-csiphy-419-cphy.patch`): Added `struct cam_419_csiphy_info` parsing under `cam_uapi_legacy()` in `cam_csiphy_core.c` (`__cam_csiphy_parse_lane_info_cmd_buf`) and aligned `cam_csiphy_1_2_1_hwreg.h` (`csiphy_3ph_v1_2_1_reg`, `data_rate_delta_table_1_2_1`, `csiphy_common_reg_1_2_1`) to Find X3 4.19 stock tables.
- **User-space APS audit**: Disassembling `/product/lib64/libAPSClient-cmd-jni.so` (`getMetadataPtr` @ `0x7ae6c`) proved `CameraMetadataNativeWrapper` `ClassNotFoundException` cleanly falls back to `APSClient.getMetadataPtr(Object)J`. `libNativeWinBuffExchange.so` / `libHeifEncoderWrapper.so` in `/system_ext/lib64/` are isolated from `product-clns-9`, but standard JPEG preview/capture succeeds via Java fallback; exposing them via `public.libraries` is deferred unless HEIF capture requires it.

---

## 3. Device Verification Evidence (2026-12-11, `Enforcing`, Zero Sysfs Tweaks)

| Test Case | Logical ID / PHY | Result | Measured Metrics |
|---|---|---|---|
| Engineer Rear Main (`IMX766`) | `Device 0` / PHY 3 (`CPHY`) | **PASS** | `Frames produced: 46`; `verify_cam0.png` mean `50.70`, std `43.48`, nonzero `100.0%`; 0 `SOF freeze` |
| Engineer Rear UW (`IMX766_UW`) | `Device 2` / PHY 0 (`CPHY`) | **PASS** | `Frames produced: 45`; `verify_cam2.png` mean `85.20`, std `46.14`, nonzero `100.0%`; 0 `SOF freeze` |
| Engineer Front (`IMX615` + CVP/SYNX) | `Device 1` / PHY 2 (`DPHY`) | **PASS** | Cold-boot `Frames produced: 112`, `20.1 FPS` (300+ frames); `front_cold_2.png` mean `147.98`, std `23.44` |
| Engineer Tele (`S5K3M5`) | `Device 3` / PHY 1 (`DPHY`) | **PASS** | `Frames produced: 43`, `21.7 FPS`; 0 recovery |
| Engineer Microscope (`GC5035`) | `Device 4` (`DPHY`) | **PASS** | `Frames produced: 25`, `20.0 FPS`; 0 recovery |
| `com.oplus.camera` Rear SAT Preview | `Device 7` (`7.012.64`) | **PASS** | `16.6 FPS` (390+ frames); `verify_oplus_cam_1/2.png` mean `49.27/49.86`, frame diff `12.37`; 0 `PrepareForRecovery` / `APS_MISS_FRAME` |
| `com.oplus.camera` Rear Capture | `IMG20261211165240.jpg` | **PASS** | `3072x4096`, `6.15 MB`, mean `46.24`, std `52.43`, nonzero `99.9%` |
| `com.oplus.camera` Front Switch & Capture | `Device 1` -> `IMG20261211165317.jpg` | **PASS** | Preview `18.5-21.3 FPS` (mean `135.21`); photo `4928x6560`, `8.84 MB` (mean `136.21`); switch back to rear `17.6 FPS` |
| `com.oplus.camera` Video Preview | `VIDEO_CAPTURE` (`Device 0`) | **PASS** | `Frames produced: 60`, `31.1 FPS` (150+ frames), 0 kernel errors |
| Torch / Flash | `/proc/qcom_flash` | **PASS** | `max_current=3750`; `echo 1` -> `torch_0=110` / `switch_0=1`; `echo 0` -> `switch_0=0` |
| Kernel Stability | `dmesg` | **PASS** | 0 `SOF freeze`, 0 `msm_cvp` errors, 0 `SYNX` errors, 0 SMMU faults, 0 `CFI` / `BUG` / panic |

---

## 4. Next Step — Baking into `vendor.img` (`vendor-cam-synx-cvp-20261211.img`)

1. **Base image**: `fx3_device_analysis/bringup-20261207/fp-ofp-fix-20261211/r5/vendor-fp-ofp-r5-20261211.img` (`8898ff50458508c24167045d19745c06817c2c04c6dfb4aec552f2445406302d`).
2. **Files to update inside `/vendor/lib/modules/5.15/`**:
   - Replace `camera.ko` (`cea2df84...`) and `leds-qpnp-flash-v2.ko` (`f244ed4a...`).
   - Add `synx-driver.ko` (`2b25d531...`), `videocc-sm8250.ko` (`6afce704...`), and `msm-cvp.ko` (`801be961...`) (`0644`, `u:object_r:vendor_file:s0`, plus matching `vendor_fs_config` & `vendor_file_contexts` entries).
   - Update `modules.dep`:
     - `camera.ko: leds-qpnp-flash-v2.ko synx-driver.ko`
     - `synx-driver.ko:`
     - `videocc-sm8250.ko:`
     - `msm-cvp.ko: synx-driver.ko`
3. **Init update (`/vendor/etc/init/hw/init.fx3-5.15.rc`)**:
   - Extend `fx3_camera_modules` (loaded synchronously at `sys.boot_completed=1` before `ctl.restart vendor.camera-provider-2-4`) to load `synx-driver` before `camera` and also load `videocc-sm8250 msm-cvp`:
     `qcom-i2c-pmic qcom_pm8008-regulator pm8008-pinctrl-gpio camcc-sm8250 leds-qpnp-flash-v2 synx-driver camera videocc-sm8250 msm-cvp`.
   - Confirm `/vendor/ueventd.rc` already has `/dev/synx_device 0660 root camera` and `/dev/cvp* 0660 system camera` (verified present in `8898ff50`).
4. **Gates & Cutover**:
   - Run Gate **G0** extract-verify on the packed EROFS image (preserve all baseband, Wi-Fi, Goodix FOD, and SELinux label counts: `same_process_hal_file=147`, `vendor_qti_init_shell_exec=14`, `vendor_firmware_file=61`).
   - Disable KSU overlay (`touch /data/adb/modules/fx3-cam-synx-cvp/disable && sync`) before flashing via `recovery -> fastbootd` (`fastboot flash vendor ...`).
   - Verify Gate **G1** (`fx3-health-check.sh`), Gate **G2** (cellular data), `NO_OVERLAY_OK`, all 5 physical lenses + `com.oplus.camera` (0.6x / 1x / 2x / microscope / front / MP4 recording / HEIF check), then remove `/data/adb/modules/fx3-cam-synx-cvp`.
