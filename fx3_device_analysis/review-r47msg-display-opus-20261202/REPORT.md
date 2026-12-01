# r47m-sg on 5.15: why the vendor SDM/HWC composer crashes in `HWCSession::Init`, and fix design

Read-only analysis (Opus 5.5). No device, no build, no edits outside this report.
Evidence run: `fx3_device_analysis/e4f-r47msg-run-20261201T161919Z` (5.15.197 `#8`, Image `e1b813fd…`).

## TL;DR

- **The 5.15 kernel has no display driver at all.** `CONFIG_DRM_MSM` is not set, and `simpledrm` and every other DRM driver are off. No vendor `msm_drm` module is in the initramfs. So no `/dev/dri/card*` node can exist.
- The vendor display core opens the KMS device by **driver name**: `drm_utils::DRMMaster::Init()` calls `drmOpen("msm_drm", NULL)`. That call fails, so `DRMMaster::Init` returns `-ENODEV`. The failure then runs up the chain: `HWInfoDRM::Init` fails, then `CoreImpl::Init` fails, then `CoreInterface::CreateCore` fails and leaves `HWCSession::core_intf_ == NULL`.
- The SIGSEGV comes from a **vendor missing-error-path bug**. The compiler inlined `InitSupportedDisplaySlots()` into `Init()`. That function logs `Failed to create CoreInterface` and returns. Then the inlined `CreatePrimaryDisplay()` calls `core_intf_->GetDisplaysStatus()` without a null check. The load of the vtable pointer at **`Init+1864` (0x4ee10, `ldr x21,[x20]` with `x20 = this->core_intf_ = 0`)** is the fault.
- Stock 4.19 `#155` boots because `techpack/display` registers a DRM driver literally named **`msm_drm`** on `qcom,sde-kms`. The stock dmesg shows `Initialized msm_drm 1.3.0 … on minor 0`.
- Even with `CONFIG_DRM_MSM=y`, upstream 5.15 would not help:
  - Its driver name is `msm`, not `msm_drm`.
  - It does not bind `qcom,sde-kms`.
  - It has none of the SDE properties or ioctls that SDM uses.
  - Its DSI and DPU code has **no DSC**. The FX3 Samsung S6E3HC3 panel is DSC (10 bpc, 2 encoders).
- Behind the composer there are **two more hard blockers**, and they would be hit next:
  1. **No kgsl.** There is no `/dev/kgsl-3d0`. SurfaceFlinger RenderEngine and the Adreno EGL/Vulkan blobs need it, and there is no SwiftShader in the ROM.
  2. **No usable ION system heap.** gralloc uses `libion` with heap 25 (`SYSTEM`). The 5.15 `/dev/ion` is the qseecom.ko shim, and it exposes only heaps 19, 26 and 27.
- **Recommended path, ranked:**
  1. **(c) as the immediate step.** Set `vendor.display.enable_null_display=1`. This needs no kernel change and carries no TEE risk. It gets the composer past `Init` and exposes the next blocker.
  2. **(a) as the real fix.** Port the vendor SDE display stack. Do this by building QCOM's **5.15 `display-drivers`** (already in `oneplus11_a16`), not by forward-porting the 4.19 techpack. It keeps the exact `msm_drm`/SDE ABI, has a kona catalog, and has DSI PHY v4.1 and ctrl v2.4. Forward-port only the FX3 deltas: the 7 nm DSI PLL, 3 properties, and the panel/iris options.
  3. Alongside (a), add the 5.15 `graphics-kernel` kgsl (it has a650) and a proper ION compat for heap 25.
  4. (b) is impractical.
  5. (d) is impossible.

---

## 1. Backtrace mapping (exact failing step)

### 1.1 Crash and kill chain on 5.15 (reserve5 tail, valid=true, 9494 records)

| Line in [reserve5-log.txt](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47msg-run-20261201T161919Z/post/reserve5-log.txt) | t (µs) | Event |
|---|---|---|
| 7723 / 7729 | 10 243 711 / 10 251 205 | `vendor.qti.hardware.display.composer` started, pid 810 |
| 8322 | 10 898 029 | `surfaceflinger` started (pid 959) |
| 8547 | 11 954 037 | SF: `composer3.IComposer/default` not in VINTF |
| 8548–8549 | 11 960 190 | `composer@2.1::IComposer/default` not found. The composer never registered, because it died inside `Init`, before its service registration. |
| **8558** | **12 134 942** | **composer (pid 810) received SIGSEGV** |
| 8561–8564 | 12 137 982 | SIGKILL surfaceflinger. Cause: the composer rc has `onrestart restart surfaceflinger`. |
| 8566–8569, 8710 | 12 154 642 | SIGKILL zygote (720) and zygote_secondary (721), through SF's onrestart chain |
| 10332 | 13 054 879 | `init.svc.vendor.qti.hardware.display.composer=restarting`, which starts the restart loop |

Crash summary: [display-composer-crash.txt](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47msg-run-20261201T161919Z/live/display-composer-crash.txt). It shows `SEGV_MAPERR`, fault addr `0x0` (read), `#00 sdm::HWCSession::Init()+1864`, `#01 main.cfi+480`.

Caveats on the other evidence files:

- Its line `Display: /dev/dri/card0 present` **cannot be from 5.15**, because no DRM driver is configured (section 2). Treat it as stock-fallback data.
- `tombstones/tombstone_0[4-8].txt` are all stale stock 4.19 tombstones (commcenterd and camera). None of them is the 5.15 composer.
- `live/live-logcat.txt` covers only 60 ms, all of it AVC spam. The SDM `DLOGE` lines were lost, so the proof below is static.

### 1.2 Composer binary
The binary is `/vendor/bin/hw/vendor.qti.hardware.display.composer-service` (sha256 `8c4868db…`, byte-identical to the PEDM00 extraction). Its symbols come from `.gnu_debugdata`. `sdm::HWCSession::Init()` = `0x4e6c8`, so `+1864` = **`0x4ee10`**.

Disassembly was done with `llvm-objdump` (clang-r416183c). String references were resolved from the adrp/add pairs.

```
4e948  "vendor.display.enable_null_display"   -> null_display_mode_ (global [x23+3560])
4eb28  ldr w8,[x23,#3560] ; cbz w8,4ec30        ; ---- inlined InitSupportedDisplaySlots()
4eba4  (null branch) "InitSupportedNullDisplaySlots"
4ec30  add x20,x19,#304                        ; x20 = &this->core_intf_
4ec4c  bl CoreInterface::CreateCore(&buffer_allocator_, nullptr, &socket_handler_, &core_intf_, 0x1001008)
4ec50  cbz w0,4ec88                             ; success path
4ec74  "HWCSession::%s: Failed to create CoreInterface"  /  "InitSupportedDisplaySlots"
4ec80  blr (DLOGE)
4ec84  b 4ed00                                  ; <-- returns from the void helper, Init() continues
4ed00  ...                                      ; ---- inlined CreatePrimaryDisplay()
4ed34  ldr w9,[x23,#3560] ; cbz w9,4ee00        ; null_display_mode_ == 0 -> real path
4ee00  ldr x20,[x19,#304]                       ; x20 = this->core_intf_  (== NULL)
4ee10  ldr x21,[x20]                            ; *** SIGSEGV, fault addr 0x0 (Init+1864) ***
4ee20  ldr x8,[x21,#40] ; blr x8                ; core_intf_->GetDisplaysStatus(&hw_displays_info)
4ee58  "HWCSession::%s: Failed to get connected display list. Error = %d" / "CreatePrimaryDisplay"
4eeb4  bl HWCDisplayBuiltIn::Create (0x82978)   ; never reached
```

At the source level this is QTI `hwc_session.cpp`:

- `InitSupportedDisplaySlots()` returns `void` after `DLOGE("Failed to create CoreInterface")`.
- `CreatePrimaryDisplay()` then dereferences `core_intf_` in the non-null-display branch.

The vendor code has no null check, so a kernel without `msm_drm` turns an `-ENODEV` into a SIGSEGV.

### 1.3 Why `CreateCore` fails (libsdmcore → libdrmutils → kernel)

| Step | Binary / address | What it does |
|---|---|---|
| `CoreInterface::CreateCore` | `libsdmcore.so` `0x9ced8` | `new CoreImpl` → `CoreImpl::Init` |
| `CoreImpl::Init` | `libsdmcore.so` `0x462e4`. Calls `HWInfoDRM::Init` at `0x46444`. | Loads `libsdmextension.so`, then HWInfo, then CompManager, then ColorManager |
| `HWInfoDRM::Init` | `libsdmcore.so` `0x79894`. Calls `DRMLibLoader::GetInstance` and `DRMMaster::GetInstance` at `0x798d8`. | On failure it logs `HWInfoDRM::Init: Failed to acquire DRMMaster instance` (`0x79954`). The next step would be `GetDRMManagerInterface` from `libsdedrm.so`. |
| **`DRMMaster::Init`** | `libdrmutils.so` `0x4a6c`. At `0x4a8c` it calls `bl drmOpen(x0="msm_drm" @0x200e, x1=NULL)`. If the result is < 0, it logs `drmOpen failed with error %d` and does `mov w0,#-19`. | libdrm scans `/dev/dri/card*` and matches `DRM_IOCTL_VERSION.name == "msm_drm"`. **On 5.15 there is no card node, so it returns -1 and the caller gets -ENODEV.** |

**Answer to Q1:** the failing initialization step is the **opening of the KMS device itself**, `drmOpen("msm_drm")` in `DRMMaster::Init`. That fails because no DRM driver named `msm_drm` is registered on 5.15. The failure is not a missing property, connector, fence or allocator; it happens before any of those are queried. The null dereference is the vendor's unchecked `core_intf_` in the inlined `CreatePrimaryDisplay()`.

On stock 4.19 the driver exists. [msm_drv.c:1742](/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/kernel/msm-4.19/techpack/display/msm/msm_drv.c:1742) has `.name = "msm_drm"`, bound on `qcom,sde-kms` at line 2101. The stock log ([dmesg-display.txt:2592](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47msg-run-20261201T161919Z/live/dmesg-display.txt:2592)) shows `[drm] Initialized msm_drm 1.3.0 20130625 for ae00000.qcom,mdss_mdp on minor 0`.

---

## 2. What 5.15 exposes vs what the vendor stack expects

### 2.1 5.15 (r47m-sg) facts

- **Config** ([.config](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/kernel/.config)):
  - Line 3847: `CONFIG_DRM=y`, with KMS_HELPER, MIPI_DSI, PANEL and BRIDGE also `y`.
  - Line 3892: `# CONFIG_DRM_MSM is not set`.
  - Line 4011: `# CONFIG_DRM_SIMPLEDRM is not set`.
  - Line 5076: `DMABUF_HEAPS=y`, but line 5080: `# CONFIG_DMABUF_HEAPS_SYSTEM is not set` (CMA heap also off).
  - There is no ION and no KGSL option at all.
  - `CONFIG_TRIM_UNUSED_KSYMS=y`, with the whitelist from `oneplus11_a16/.../out/kona-thinlto/.../abi_symbollist.raw`.
- **Modules loaded:** about 50. None of them is display-related: no dispcc, gpucc, mdss-pll, msm_drm, kgsl, qcom_dma_heaps or mem_buf.
- **Display lines in the 5.15 boot log:**
  - Line 12: the `disp_rdump_region` / `cont_splash_region` overlap warning.
  - Lines 20–21: `secure_display_region`.
  - Line 69: `cont_splash_region@9c000000` (35 840 KiB).
  - Line 757: `mdss_core_gdsc: supplied by pm8150a_s4_level`.
  - Lines 694/697: the GPU gdscs.
  - There is **no** `[drm]`, `dsi_*`, `sde_*`, `mdss_pll`, `kgsl` or `adreno` line.
- **Device nodes:**
  - `/dev/dri/*`: none possible.
  - `/dev/kgsl-3d0`: none.
  - `/dev/ion` (10,124) exists ([live-identity.txt](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47msg-run-20261201T161919Z/live/live-identity.txt)). It is the QSEE shim inside `qseecom.ko` ([0003-qseecom-module-full-source.patch](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/patches/0003-qseecom-module-full-source.patch), around lines 3510–3786). It only serves `ION_IOC_ALLOC` and `ION_IOC_HEAP_QUERY` for heaps **19 `qsecom_ta`, 27 `qsecom`, 26 `user_contig`**.
  - No `/dev/dma_heap/system`.
- **Upstream msm DRM in the tree (not built):**
  - Driver name `"msm"` ([msm_drv.c:1109](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/kernel/drivers/gpu/drm/msm/msm_drv.c:1109)).
  - Binds only `qcom,*-mdss` and `qcom,sm8250-dpu` (msm_drv.c:1425–1430, dpu_kms.c:1279–1283).
  - Ioctls 0x00–0x0C only (msm_drv.c:1073–1083).
  - DSI and DPU have no DSC support.

### 2.2 The DT the 5.15 kernel boots
Base [dtb-v3e-qos.dtb](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb) (`f7686af1…`), decompiled to `/tmp/sdmre/orig.dts`, plus the stock DTBO (effective view [orig-base0-plus-stock-dtbo.effective.dts](/home/bruce/kernel_build/fx3_device_analysis/adc5-channel-audit-20261129/orig-base0-plus-stock-dtbo.effective.dts)). All display nodes are still the **4.19 vendor binding**:

| Node | Binding | 5.15 driver today |
|---|---|---|
| `qcom,mdss_mdp@ae00000` (dts 20761) | `qcom,sde-kms` with full `qcom,sde-*` catalog; `smmu_sde_unsec/sec_cb` (secure CB vmid 0xa); **`qcom,sde-data-bus`/`reg-bus` are msm-bus vectors** | none |
| `qcom,dispcc@af00000` (3131) | `qcom,kona-dispcc`, kona dt-binding indices, only `cfg_ahb_clk` | none (upstream/CLO `dispcc-sm8250` matches `qcom,sm8250-dispcc`) |
| `qcom,gpucc@3d90000` (3143) | `qcom,gpucc-kona` | none |
| `mdss_dsi_ctrl0/1` (21137/21181), `dsi_phy0/1` (21225/21252), `mdss_dsi_pll_7nm_v4_1` ×2 (21279/21295), `mdss_dp_pll_7nm` (21310) | 4.19 split PLL nodes | none |
| `qcom,dp_display` (20981), `sde_rscc` (21053), `sde_rotator` (21090), `qcom,msm-hdcp` (7292) | vendor | none |
| DTBO: `qcom,dsi-display-primary` (eff. 39182, label `primary`, `pxlw,soft-iris-enable`), `-secondary`, `qcom,wb-display@0` (39225) | vendor | none |
| Panel `qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07` (eff. 27953) | S6E3HC3, **cmd mode, DSC 10 bpc/8 bpp, 2 encoders, slice 540×36**; timings 1080×2412 @120/90/60 (and 1440×3216); `bl_ctrl_dcs`, max 4095 | none |
| `qcom,kgsl-3d0` (25212), `kgsl-smmu` (25722), `qcom,msm-ion` (10362, heap 25 SYSTEM, 9, 10 secure_display, 13, 19, 22, 26, 27) | vendor | none (ION shim only) |

The base DTB has already been edited for 5.15 elsewhere. GCC was changed from `qcom,gcc-kona` (stock eff. 3712) to `qcom,gcc-sm8250` (3084), and UFS got `interconnects`. So DT edits for display or GPU are within established practice.

### 2.3 Stock 4.19 reference (what SDM sees on #155)
From [dmesg-display.txt](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47msg-run-20261201T161919Z/live/dmesg-display.txt):

- `disp_cc-kona` registered.
- `mdss_pll` DSI 0/1 and DP registered (`dsi_pll_clock_register_7nm`).
- `sde_rsc` probed.
- DSI phy/ctrl probe.
- `dsi_display_dev_probe: UEFI display[0] name: qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07`.
- `msm_drm ae00000.qcom,mdss_mdp` binds these components:
  - `dp_display`
  - `wb-display@0`
  - `dsi-display-primary` and `dsi-display-secondary`
  - `sde_rscc`
- `sde hardware revision:0x60000000` (line 2517).
- `Initialized msm_drm … minor 0` (line 2592).
- `cont_splash enabled in 1 of 1 display(s)` (line 2593).
- `kgsl-3d 3d00000` (line 1905); SF loads `a650_sqe.fw` / `a650_gmu.bin`.

### 2.4 What the shipped vendor userspace requires

| Requirement | Evidence | 5.15 today |
|---|---|---|
| DRM device whose `version.name == "msm_drm"` | libdrmutils `DRMMaster::Init` `0x4a8c` | **missing** |
| SDE KMS objects and custom properties (planes, CRTCs, connectors, encoders, `capabilities` blobs) | `libsdedrm.so` strings. Plane: `input_fence`, `src_config`, `multirect_mode`, `fb_translation_mode`, `csc_v1`, `scaler_v2`, `excl_rect_v1`, `inverse_pma`, `rotation`. CRTC: `output_fence`, `output_fence_offset`, `core_clk/ab/ib`, `llcc_*`, `dram_*`, `idle_pc_state`, `security_level`, `dim_layer_v1`, `dest_scaler`, `capture_mode`, `idle_time`. Connector: `topology_control`, `frame_trigger_mode`, `qsync_mode`, `bl_scale`, `sv_bl_scale`, `hdr_properties`, `ext_hdr_properties`, `mode_properties`, `supported_colorspaces`, `RETIRE_FENCE`. PP: `SDE_DSPP_*`, `SDE_VIG_*`. Oplus: `CONNECTOR_CUST`, `PLANE_CUST`, `CRTC_CUST`. | missing |
| Vendor ioctls `DRM_MSM_REGISTER_EVENT 0x41`, `DEREGISTER_EVENT 0x42`, `RMFB2 0x43`, `POWER_CTRL 0x44`; Pixelworks `IRIS_OPERATE_CONF/TOOL 0x50/0x51` | 4.19 [msm_drv.c:1671-1685](/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/kernel/msm-4.19/techpack/display/msm/msm_drv.c:1671), [msm_drm.h:434-437](/home/bruce/android_kernel_oneplus_sm8250/include/uapi/drm/msm_drm.h:434), [msm_drm_iris.h:12](/home/bruce/android_kernel_oneplus_sm8250/include/uapi/drm/msm_drm_iris.h:12) | missing |
| Primary built-in DSI connector, connected and primary | `GetDisplaysStatus` → `CreatePrimaryDisplay` (`0x4ee74`/`0x4eebc` "Primary display is not connected") | missing |
| sysfs/debugfs: `/sys/class/drm/card0/card0-DSI-1/panel_flag`, `/sys/class/backlight/panel%d-backlight/`, `/sys/kernel/oplus_display/power_status`, `/sys/kernel/debug/dri/0/debug/*`, `/sys/devices/virtual/hdcp/msm_hdcp/min_level_change` | libsdmcore strings | missing (mostly non-fatal) |
| gralloc: `libion` with `ion_alloc_fd` on heap 25 SYSTEM (plus secure display 10 for protected content) | `libgralloccore.so` `IonAlloc::*`, `ion_open`, `ion_alloc_fd` | **shim rejects 25** |
| EGL/Vulkan: `libgsl.so` opens `/dev/kgsl-3d0` and `/dev/ion`; `ro.hardware.egl=adreno`, `ro.hardware.vulkan=adreno`; no SwiftShader in the ROM (only `libEGL_angle`, which needs a Vulkan driver) | vendor build.prop 162–163 | **missing** |
| HDCP (DP only) through qseecom | `sde_hdcp_2x.c` / `msm_hdcp` | not needed for DSI boot |

---

## 3. Ranked fixes

### Rank 1 (immediate, staging): (c) headless / null-display composer
- **What changes:** set `vendor.display.enable_null_display=1` before the composer starts (~10.2 s). The binary honours it:
  - At `0x4eb28` it skips `CreateCore` and takes `InitSupportedNullDisplaySlots`.
  - At `0x4ed34` it emplaces a dummy primary `HWDisplayInfo`.
  - `HWCDisplay::Init` prints `Enabling null display mode for display type %d` and uses `sdm::DisplayNull` (libsdmutils).
- **Delivery:**
  - An init rc fragment `on early-init` + `setprop vendor.display.enable_null_display 1`, shipped through the same channel `fx3-early-adb` already uses to inject files (bind-mount into `/vendor/etc/init` or `/odm/etc/init`).
  - Or a `setprop` from the early root shell once the property service is up and before the composer starts.
  - init itself may set `vendor_display_prop`.
- **First proof:**
  - No composer SIGSEGV.
  - logcat shows the "Enabling null display mode" line.
  - `lshal` shows `android.hardware.graphics.composer@2.4::IComposer/default`.
  - SF gets past `getService`.
- **Limits:** this is not a display fix. There is no picture. SurfaceFlinger will next fail in:
  - RenderEngine/EGL, because `/dev/kgsl-3d0` is missing;
  - or gralloc allocation, because ION heap 25 is missing.

  Combined with kgsl and ION compat (needed anyway for rank 2), it can give a **headless `sys.boot_completed=1`** with ADB, without any DRM work.
- **Risk to TEE/QSEE:** none. No kernel or module change.

### Rank 2 (the real fix): (a) port the vendor SDE display stack, based on QCOM's 5.15 `display-drivers`
Do **not** forward-port the 190 k-line 4.19 techpack. Start from [display-drivers](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers) (TECHPACK_DISPLAY.LA.3.0, already a 5.15 out-of-tree module, about 250 k lines). It already provides:

- the same identity: `.name = "msm_drm"` ([msm_drv.c:1882](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/msm_drv.c:1882)), `qcom,sde-kms` (line 2309);
- the same ioctls ([sde_drm.h:898-902](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/include/uapi/display/drm/sde_drm.h:898)) and iris 0x50/0x51 ([msm_drm_iris.h:14](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/include/uapi/display/drm/msm_drm_iris.h:14));
- a kona catalog: `SDE_HW_VER_600` / `IS_KONA_TARGET` ([sde_hw_catalog.h:43,73](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/sde/sde_hw_catalog.h:43), sde_hw_catalog.c:5007);
- `qcom,dsi-phy-v4.1` ([dsi_phy.c:96](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/dsi/dsi_phy.c:96)) and `qcom,dsi-ctrl-hw-v2.4` (dsi_ctrl.c:78);
- `qcom,dsi-display`, `qcom,wb-display` and `qcom,dp-display`;
- DSC helpers, and interconnect-based bus voting (bus names optional: [sde_power_handle.c:385-396](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/sde_power_handle.c:385)).

**ABI cross-check.** I intersected every identifier in `libsdedrm.so` with the string literals of both kernels. 119 SDM-used names exist in the FX3 4.19 driver. Of those, **only 3 are absent from the 5.15 driver**:

- `idle_time` (4.19 [sde_crtc.c:5470](/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/kernel/msm-4.19/techpack/display/msm/sde/sde_crtc.c:5470))
- `CONNECTOR_CUST` (sde_connector.c:2853)
- `PLANE_CUST` (sde_plane.c:3597)

All three are easy to add. libsdedrm looks properties up by name.

The kernel exports also look sufficient: every DRM core symbol I sampled is in the r38 trimmed `__ksymtab`, because the whitelist is the qcom/kona GKI list.

**What must change (scope):**

1. **Module build.** Build `msm_drm.ko` out-of-tree against `M=oneplus11_a16/kernel_platform/msm-kernel` and the r38 `kbuild-out`, exactly as `qcom-scm.ko`/`qseecom.ko` were built. Add a `CONFIG_ARCH_KONA` stanza and a new `config/gki_konadisp.conf` to [msm/Kbuild](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/Kbuild).
   - Start from [gki_waipiodisp.conf](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/config/gki_waipiodisp.conf) with `DISPLAY_BUILD=m`, SDE, DSI, DSI_PARSER, SDE_RSC and SDE_WB.
   - For first light, switch these off: `DRM_MSM_DP`, `HDCP_QSEECOM`, `MSM_MMRM`, `DRM_SDE_VM`, `PXLW_IRIS`, `DRM_OPLUS`, the SDE rotator, and hw-fence.
2. **7 nm DSI PLL.** 5.15 `dsi_pll_init` accepts only `dsi_pll_4nm` and `dsi_pll_5nm` ([dsi_pll.c:274-280](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/dsi/dsi_pll.c:274)). If `pll-label` is missing, it simply skips the PLL.
   - Port the 4.19 standalone PLL driver ([techpack/display/pll](/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/kernel/msm-4.19/techpack/display/pll): `pll_drv.c`, `pll_util.c`, `dsi_pll_7nm.c` 2841 lines; DP PLL later) as `mdss-pll.ko`, binding the unchanged `qcom,mdss_dsi_pll_7nm_v4_1` nodes.
   - Its output clock names `dsi{0,1}_phy_pll_out_{byte,dsi}clk` already match the parent names of `dispcc-sm8250` (msm-kernel `dispcc-sm8250.c:176,242`).
3. **Display/GPU clock controllers.** Use the `dispcc-sm8250.ko` and `gpucc-sm8250.ko` that the kona-thinlto build **already produced** (`oneplus11_a16/kernel_platform/out/kona-thinlto/dist/`). Two options:
   - (i) Add a `qcom,kona-dispcc` / `qcom,gpucc-kona` compatible and an `of_xlate` that maps kona indices to sm8250 indices. This needs no DT specifier edits.
   - (ii) Rewrite the DT specifiers.

   Derived dispcc map, from `qcom,dispcc-kona.h` vs `qcom,dispcc-sm8250.h`, for the indices used in the DT: 0–27 are unchanged; ESC0 38→28, ESC1 40→30, **MDP 42→32**, MDP_LUT 44→34, NON_GDSC_AHB 45→35, PCLK0 46→36, PCLK0_SRC 47→37, PCLK1 48→38, PCLK1_SRC 49→39, ROT 50→40, RSCC_AHB 52→42, RSCC_VSYNC 53→43, VSYNC 54→44. Generate gpucc the same way.

   The dispcc node also needs `bi_tcxo` and `bi_tcxo_ao` clocks (only `cfg_ahb_clk` today). That is one small DT edit.
4. **DT, minimal.**
   - Optionally add `interconnects` and `interconnect-names` for `qcom,sde-data-bus`/`qcom,sde-reg-bus` (MDP0/MDP1→EBI, APPSS→DISPLAY_CFG via `qnoc-kona.ko`). Without them SDE probes, but it casts no bandwidth vote once it takes over from cont-splash. That carries an underflow risk at 120 Hz.
   - Disable `smmu_sde_sec_cb` and the DP/HDCP nodes for the first run.
5. **FX3 deltas.**
   - Add the 3 properties above.
   - Port the minimal oplus sysfs nodes SDM touches (`panel_flag`, `oplus_display/power_status`); missing nodes are non-fatal reads.
   - Port the FX3 panel quirks from 4.19 `techpack/display/oplus` only as needed. For first light, cont-splash handoff means panel on-commands are not exercised.
   - Iris5 (soft-iris) later. The composer links `libpwirishalwrapper`, and its `PxlwIrisWrapper::GetInstance` path at `0x4f14c` must be checked for tolerance of a missing iris.
6. **Companions needed to reach boot_completed** (shared with rank 1):
   - **kgsl** from [graphics-kernel](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel). It has a650 ([adreno-gpulist.h:1121](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno-gpulist.h:1121)) and uses icc `gpu_icc_path`. Use the 5.15 DT reference [kona-gpu.dtsi](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/proprietary/graphics-devicetree/gpu/kona-gpu.dtsi). The zap shader `a650_zap` goes through PAS.
   - **ION compat for heap 25** (see risk below).

**First proof:**

- dmesg shows `[drm] Initialized msm_drm … for ae00000.qcom,mdss_mdp on minor 0`.
- `bound soc:qcom,dsi-display-primary`.
- `sde hardware revision:0x60000000`.
- `cont_splash enabled in 1 of 1`.
- `/dev/dri/card0` exists, and `cat /sys/kernel/debug/dri/0/name` shows `msm_drm`.
- The composer logs `Created primary display type = 0, sdm id = …` (string at `0x4f390`).

**Risk to TEE/QSEE:**

- None from the display/PLL/dispcc modules themselves (no Image rebuild if the imports gate passes against the r38 `Module.symvers`; qseecom.ko and qcom-scm.ko unchanged).
- Medium from three points of contact:
  - (1) SDE secure CB and secure-display hyp-assign through `qcom-scm.ko` and `secure_buffer.ko`. Disable this at first.
  - (2) kgsl zap-shader PAS SCM calls and the `gfx3d_secure` CB.
  - (3) **`/dev/ion` ownership.** qseecomd needs heaps 19, 27 and 26 exactly as now. Move the ION shim out of `qseecom.ko` into an `fx3-ion.ko` that serves 19/26/27 unchanged and adds 25 (system pages, e.g. through `qcom_dma_heaps.ko` `qcom,system`, which is already built). Re-gate QSEE (`App id`, keystore2 found) on the same run.

**Size:** XL, but bounded. Most of the code is already 5.15-ready. The new porting work is the PLL, the clock compat, about 3 properties, Kbuild/config, ION compat, and the kgsl config and DT.

### Rank 3: (b) adapt upstream 5.15 `drm/msm` (DPU) to the vendor SDM ABI
- **What changes:** rename the driver to `msm_drm` and add a `qcom,sde-kms` DT binding (or rewrite the whole display DT to the upstream mdss/dpu/dsi binding). Then re-implement everything in §2.4:
  - every SDE property and `capabilities` blob format;
  - vendor ioctls 0x41–0x45 and events;
  - SDE fences (input/output/retire);
  - DSPP/PP features, WB, RSC;
  - **DSC in DSI/DPU**, which does not exist in 5.15 and would mean backporting 5.18+/6.x DSC plumbing;
  - a Samsung S6E3HC3 DSC cmd-mode panel driver;
  - plus kgsl and ION as above.
- **First proof:** same as (a).
- **Risk:** low TEE coupling, but very high functional risk. In effect it re-writes SDE against an ABI defined only by a closed blob. Not recommended. Upstream DRM would only make sense with an all-open userspace (drm_hwcomposer + Mesa freedreno), and that is not in this ROM.

### Rank 4: (d) stock 4.19 for display, 5.15 for TEE — not possible
- Only one kernel owns EL1 and the MDSS/GPU/SMMU hardware at a time. SM8250 has no usable partitioning hypervisor: QHEE is locked, and there is no pKVM or Gunyah for a second OS.
- 4.19 `.ko` files cannot load into 5.15 (vermagic, struct layouts, KMI).
- The TEE itself (QSEE) is kernel-independent. What r47 proved is the 5.15 *client* path. Stock 4.19 already has a working TEE client.
- Therefore "4.19 display + 5.15 TEE" reduces either to "boot stock 4.19" (which defeats the 5.15 goal) or to porting the 4.19 display driver to 5.15, which is option (a).

---

## 4. Next run: first experiment and minimal patch plan

### 4.1 E5a: null-display probe (no kernel change; same r47m-sg image `39f2523e…`)
1. Inject `on early-init` + `setprop vendor.display.enable_null_display 1`, through the existing early-adb channel.
2. **Logging fixes.** The last run lost all SDM lines, because `flags_health_check` AVC spam overran the logcat ring.
   - Start `logcat -b main,system,crash,events -v monotonic -f /data/local/tmp/fx3/e5a-logcat.txt -r 8192 -n 4` as soon as `/data` is mounted (~6.6 s).
   - Also run `logcat -G 16M` early.
   - Keep the reserve5 tail logger.
3. **Collector checks**, at 13 s, 20 s and 30 s:
   - Device nodes and display state:
     ```sh
     ls -l /dev/dri /dev/kgsl-3d0 /dev/ion /dev/dma_heap
     ls /sys/class/drm
     getprop | grep -E 'vendor.display.enable_null_display|init.svc.(vendor.qti.hardware.display.(composer|allocator)|surfaceflinger|zygote)|sys.boot_completed'
     lshal | grep -i composer
     service list | grep -i -E 'surface|composer'
     ```
   - Pull new `/data/tombstones/*` and keep only files whose `Kernel Release` is `5.15.197`.
   - `grep -E 'SDM|HWCSession|HWCDisplay|DRMMaster|HWInfoDRM|CoreImpl|gralloc|IonAlloc|ion|SurfaceFlinger|RenderEngine|libEGL|Adreno|gsl|kgsl|DEBUG'` over the logcat file.
4. **Pass / identify criteria:**
   - (a) `Enabling null display mode` appears, the composer stays `running`, and IComposer is registered.
   - (b) Record the *next* fatal. It is expected to be SF `RenderEngine`/EGL (`/dev/kgsl-3d0` ENOENT) or gralloc `ion_alloc_fd` failing for heap mask `1<<25`.
   - (c) qseecomd, keystore2 and vold remain `running`. This is the TEE regression gate.
5. Stop after one reviewed run (AGENTS.md). Preserve the evidence.

Optional addition to the same run: also capture `ls /dev/dri` without the property. The static proof already establishes that `drmOpen("msm_drm")` fails, so a crash repro is not needed.

### 4.2 Minimal patch plan for the top real fix, (a)
Order the work so each stage is independently gateable, and keep qseecom.ko and qcom-scm.ko byte-identical until stage C.

- **A. Offline import gate.** Build `msm_drm.ko`, `mdss-pll.ko`, the patched `dispcc-sm8250.ko` and `gpucc-sm8250.ko`, and `msm_kgsl.ko` against r38 `kbuild-out` plus peer `Module.symvers`. Gate: every undefined symbol resolves to the r38 `__ksymtab` or to peer modules, with CRCs matched. If something is missing, record it; a kernel Image export patch would re-open the TEE gate.
- **B. display-drivers kona build.**
  - Add the `gki_konadisp.conf` and `.h`, and the `ARCH_KONA` Kbuild stanza.
  - Add the three properties `idle_time`, `CONNECTOR_CUST` and `PLANE_CUST`, copied from 4.19 `sde_crtc.c:5470`, `sde_connector.c:2853` and `sde_plane.c:3597`.
  - Turn off DP, HDCP, MMRM, SDE_VM, IRIS, OPLUS, rotator and hw-fence.
- **C. Clocks and PLL.**
  - Port `mdss-pll.ko` (4.19 `pll_drv.c`, `pll_util.c`, `dsi_pll_7nm.c`; drop msm_bus).
  - `dispcc`/`gpucc` compat plus kona→sm8250 `of_xlate` table (section 3, item 3).
  - DT: add `bi_tcxo` and `bi_tcxo_ao` to the dispcc node; set `status="disabled"` on `smmu_sde_sec_cb`, `dp_display`, `msm-hdcp` and `sde_rotator`.
- **D. ION compat.** `fx3-ion.ko` owns `/dev/ion`. Heaps 19, 26 and 27 are bit-identical in behaviour to the current shim. Add heap 25 SYSTEM (and HEAP_QUERY). Remove the misc registration from qseecom.ko.

  This is the only stage that changes the TEE path: rebuild qseecom.ko with the shim removed. Gate on qseecomd `running`, `Loaded image: APP id`, and keystore2 found.
- **E. kgsl.**
  - Build graphics-kernel for a650.
  - DT: add `interconnects = <&gem_noc MASTER_GFX3D &mc_virt SLAVE_EBI1>` and `interconnect-names = "gpu_icc_path"` to `qcom,kgsl-3d0`, following [kona-gpu.dtsi:57-58](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/proprietary/graphics-devicetree/gpu/kona-gpu.dtsi:57).
  - Ship `a650_zap` through PAS.
  - Gate: `/dev/kgsl-3d0` exists and SF RenderEngine initializes.
- **F. Runs.**
  - **E5b** = E5a property + D + E. Goal: headless `boot_completed`.
  - **E5c** = drop the property and load B + C. Goal: `Initialized msm_drm` and `Created primary display`, with cont-splash handoff and a picture.
  - **E5d** = add interconnect votes, DP/HDCP, secure CB, iris and the oplus panel features.

---

## 5. Source index

- **Composer:**
  - [vendor.qti.hardware.display.composer-service](/home/bruce/coloros_port/build/portrom/images/vendor/bin/hw/vendor.qti.hardware.display.composer-service) (`8c4868db…`), `Init` `0x4e6c8`, fault `0x4ee10`.
  - rc: [vendor.qti.hardware.display.composer-service.rc](/home/bruce/coloros_port/build/portrom/images/vendor/etc/init/vendor.qti.hardware.display.composer-service.rc) (`onrestart restart surfaceflinger`).
- **Libraries:**
  - [libsdmcore.so](/home/bruce/coloros_port/build/portrom/images/vendor/lib64/libsdmcore.so) (`95b23d35…`): CreateCore `0x9ced8`, CoreImpl::Init `0x462e4`, HWInfoDRM::Init `0x79894`.
  - [libdrmutils.so](/home/bruce/coloros_port/build/portrom/images/vendor/lib64/libdrmutils.so) (`d9d70a0f…`): DRMMaster::Init `0x4a6c`, `"msm_drm"` at `0x200e`.
  - [libsdedrm.so](/home/bruce/coloros_port/build/portrom/images/vendor/lib64/libsdedrm.so) (`30d69a4b…`).
  - [libgralloccore.so](/home/bruce/coloros_port/build/portrom/images/vendor/lib64/libgralloccore.so) (`d475c4a9…`).
- **Reproduce:** `llvm-objcopy --dump-section .gnu_debugdata=x.xz <elf> /dev/null; xz -dc x.xz | llvm-nm -C`, then `llvm-objdump -d --start-address=0x4e6c8 --stop-address=0x4f400`. Use the tools from `/home/bruce/kernel_build_findx3pro/prebuilts-master/clang/host/linux-x86/clang-r416183c/bin`.
- **5.15 kernel:**
  - [.config](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/kernel/.config) (lines 3847, 3892, 4011, 5076–5081, 816–817).
  - [drivers/gpu/drm/msm/msm_drv.c](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/kernel/drivers/gpu/drm/msm/msm_drv.c).
  - qseecom ION shim [0003 patch](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/patches/0003-qseecom-module-full-source.patch).
- **Vendor 4.19 display:**
  - FX3 [techpack/display](/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/kernel/msm-4.19/techpack/display). The FX3 kernel repo's own `techpack/display` is empty.
  - OP8 tree [techpack/display](/home/bruce/android_kernel_oneplus_sm8250/techpack/display) (same driver).
  - [dispcc-kona.c](/home/bruce/android_kernel_oneplus_sm8250/drivers/clk/qcom/dispcc-kona.c).
  - kgsl [drivers/gpu/msm](/home/bruce/android_kernel_oneplus_sm8250/drivers/gpu/msm).
- **5.15 vendor ports:**
  - [display-drivers](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers).
  - [graphics-kernel](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel).
  - [mm-drivers](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/mm-drivers).
  - msm-kernel [dispcc-sm8250.c](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/clk/qcom/dispcc-sm8250.c) and [kona.dtsi](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/arch/arm64/boot/dts/vendor/qcom/kona.dtsi).
  - Built modules: `oneplus11_a16/kernel_platform/out/kona-thinlto/dist/{dispcc,gpucc}-sm8250.ko`, `qcom_dma_heaps.ko`, `mem_buf.ko`.
  - Intermediate 5.4 reference (SM8350): `/home/bruce/kernel_build_findx3pro/kernel/msm-5.4/techpack/display`.
- **DT:**
  - [dtb-v3e-qos.dtb](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb), decompiled with r47 `scripts/dtc/dtc` to `/tmp/sdmre/orig.dts`. Lines cited: 3084, 3131, 3143, 10362, 20761, 20946–20970, 21137–21310, 25212.
  - DTBO-effective [orig-base0-plus-stock-dtbo.effective.dts](/home/bruce/kernel_build/fx3_device_analysis/adc5-channel-audit-20261129/orig-base0-plus-stock-dtbo.effective.dts). Lines cited: 27953, 39182, 39225.
- **Run evidence:**
  - [reserve5-log.txt](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47msg-run-20261201T161919Z/post/reserve5-log.txt).
  - [FINDING.md](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47msg-run-20261201T161919Z/FINDING.md).
  - Stock reference [dmesg-display.txt](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47msg-run-20261201T161919Z/live/dmesg-display.txt) (`4.19.325-perf+ #155`).
