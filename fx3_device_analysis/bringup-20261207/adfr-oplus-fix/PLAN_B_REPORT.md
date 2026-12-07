# Plan B — OPlus ADFR enablement in the Find X3 5.15 `msm_drm.ko`

Date: 2026-12-07  
Implementation directory: `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/`  
Deliverable: `out/msm_drm.ko` + this report. No device access, no flashing, no DTBO edit, no git operation.

## Status at a glance

| Item | Result |
|---|---|
| Candidate module | `out/msm_drm.ko` |
| SHA-256 | `0b0c6de8ce6ee7d888ad263c866ab8190fff995f7007b7ee6656e86bab8833c8` |
| Size (stripped) | 5,899,008 bytes (5.63 MiB) |
| Vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` |
| Compile warnings/errors | 0 / 0 (`build.log`) |
| Unresolved symbols | 0 |
| CRC mismatches | 0 |
| Existing exported-symbol CRCs vs shipping `a3594c90…` | 38 / 38 identical, 0 changed |
| New exported symbols | 67 (none duplicate a loaded provider) |
| Boot-19 repack delta | `-8,757,248` bytes (image shrinks; cap respected) |
| Runtime status | **Unverified on hardware; see blocking notes below** |

### Blocking findings before any flash

1. **New `get_boot_mode` dependency needs a ramdisk load-order/depmod change.**  
   The enabled OPlus code imports `get_boot_mode()` from `boot_mode.ko`. The current boot-19 ramdisk loads `msm_drm.ko` (line 72 of `lib/modules/5.15/modules.load`) **before** `boot_mode.ko` (line 96), and the current `modules.dep` line for `msm_drm.ko` does not list `boot_mode.ko`. With the old ramdisk, `msm_drm.ko` can fail to load with an unresolved `get_boot_mode`.  
   Required packaging action (one of):
   - move `boot_mode.ko` before `msm_drm.ko` in `lib/modules/5.15/modules.load`, and
   - run `depmod` so `msm_drm.ko:` lists `boot_mode.ko device_info.ko`; if the loader uses `modprobe`, the regenerated `modules.dep` is sufficient.  
   `device_info.ko` is already loaded before `msm_drm.ko` (line 24), but it must also appear in `modules.dep` after depmod.

2. **The 120 Hz ↔ 60 Hz garbling is not proven fixed by this module alone.**  
   The module now contains and initializes the OPlus ADFR implementation, but the Find X3 DT only supplies `oplus,adfr-config = <0x07>` and `oplus,adfr-fakeframe-config`. It does not supply the TE1 pinctrl states, the ADFR mux GPIO property, `h-sync-skew`, the min-fps/high-precision tables, or `oplus,ddic-scaler-need-wait-te` that this 5.15 (kalama/OP11) ADFR generation uses. `qcom,vsync-switch-gpio` (GPIO 100) is not referenced by this driver generation at all. See §8 for the exact runtime gap and the recommended follow-up.  
   The only probe-fatal issue found statically (missing `te1_active`/`te1_suspend` pinctrl states aborting `dsi_panel_get`) **is fixed** by the optional-state fallback in `patches/0005-…`. The module is therefore safe to load, but it must be validated on-device before claiming the refresh-rate bug is fixed.

---

## 1. Scope, environment and constraints

- Device target: OPPO Find X3 `PEDM00`, kona / SM8250, Android 17 / ColorOS 17, kernel `5.15.197-o-g5f6c469e916c-dirty`.
- `msm_drm` is an external module loaded from the boot ramdisk at `/lib/modules/5.15/msm_drm.ko`.
- Work was confined to `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/`.
- Not done: `adb`/fastboot/device access, flashing, boot image packing, DTBO/DT edits, git add/commit/push, changes to `display-fix/cont-splash/`, `review-e5at-…/src/`, `oneplus11_a16/`, or any other repository path.
- Build inputs:
  - source snapshot: `/home/bruce/kernel_build/fx3_device_analysis/review-e5at-cold-post-on-20261202/src/display-drivers`
  - preserved E5BH display diagnostics patch: `/home/bruce/kernel_build/fx3_device_analysis/review-e5bh-display-diag-dbv-20261203/patches/0001-msm-drm-e5bh-display-diag-and-s6e3hc3-dbv.patch`
  - kernel: `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel`
  - pinned kernel output: `/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out`
  - export provider set: `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/all-exports.symvers`
  - clang: `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin`

## 2. Baseline reproduction (done before enabling OPlus)

The shipping recipe (`display-fix/cont-splash/build.sh`) was copied and re-pathed into this directory. It builds:

1. the pinned E5AT snapshot + E5BH diagnostics (baseline), then
2. the three existing cont-splash patches (`0001`–`0003`), then
3. the new OPlus ADFR patches (`0004`–`0005`).

Baseline evidence:

| Build | SHA-256 | Size (bytes) | Vermagic | Exports | oplus_adfr strings |
|---|---|---|---|---|---:|---:|
| Shipping module `msm_drm.shipping-reference-a3594c.ko` | `a3594c901ac2a87b1a7a0116d838e438f1e4fdc3f3219b21636e4239dee5eeac` | 4,219,128 | `5.15.197-o-g5f6c469e916c-dirty …` | 38 | 0 |
| Shipping recipe rebuilt (`work/msm_drm.shipping-reproduced.ko`) | `32cc8edf6ae6cb46f000842d17258e8d21d0f5d21322ef11163de086f5009475` | 4,219,136 | same | 38 | 0 |
| Fresh baseline, E5AT+E5BH only (`work/msm_drm.reproduced-baseline.ko`) | `490842deb1cb95a272f19fa44cc50d61203e7d97cce61cac9d1b1b6b06eca1a8` | 39,984,008 (unstripped) | same | 38 | 0 |
| Fresh baseline, stripped (`work/msm_drm.reproduced-baseline.stripped.ko`) | `e06ffacaa6d4f229b7bc1b79e55400be97bfa347fb18305b38af6e1ba71114ef` | 4,217,152 | same | 38 | 0 |
| Boot-19 active module (`work/msm_drm.boot19-baseline.ko`) | `116b63682192c019939c38f3cf9ce619b96a88854cce6e9bdad4a1c2ba27f685` | 40,025,632 | `5.15.197-g8b939bbf6d30-dirty …` | 38 | 0 |

Baseline checks passed:

- 38 exported symbol **names and CRCs** are identical to the shipping module `a3594c90…` (extracted from the shipping module's `__crc_*` symbols).
- Same 38 exports as the boot-19 active module.
- Zero `oplus_adfr` strings; zero functional `adfr` strings. Raw `strings -a | grep -i adfr` is 1,457 for the unstripped baseline and 49 for the stripped baseline, but every hit is a build-path/BTF string containing the directory name `adfr-oplus-fix`; filtering the build path leaves 0.
- The shipping recipe rebuild differs from the shipping module by 8 bytes (4,219,136 vs 4,219,128), which is build-path/timestamp nondeterminism; vermagic, export names and CRCs match. The fresh baseline differs in stripped size by 1,976 bytes from shipping for the same reason.
- `work/baseline-build.log`: 0 errors, 0 warnings.

Because the baseline characteristics reproduce, the candidate was allowed to proceed.

## 3. Change set

### 3.1 Config diff actually applied

`config/gki_konadisp.conf`:

```diff
--- a/config/gki_konadisp.conf
+++ b/config/gki_konadisp.conf
@@ -8,3 +8,8 @@
 export CONFIG_QCOM_MDSS_PLL=y
 export CONFIG_DRM_SDE_RSC=y
 export CONFIG_DISPLAY_BUILD=m
+export CONFIG_DRM_OPLUS=y
+export OPLUS_FEATURE_DISPLAY_ADFR=y
+export OPLUS_FEATURE_DISPLAY_HIGH_PRECISION=y
+export OPLUS_FEATURE_DISPLAY_TEMP_COMPENSATION=y
+export OPLUS_FEATURE_DISPLAY_ONSCREENFINGERPRINT=y
```

`config/gki_konadispconf.h` (full diff; the long block of `OPLUS_DISP_Q_*` / `*_TRACKPOINT_REPORT` stubs is the compile-time shim described in §4):

```diff
--- a/config/gki_konadispconf.h
+++ b/config/gki_konadispconf.h
@@ -17,4 +17,69 @@
 #define CONFIG_GKI_DISPLAY 1
 
 /* The vendor kernel defines this globally, including for external modules. */
-#undef OPLUS_FEATURE_DISPLAY
+#ifndef OPLUS_FEATURE_DISPLAY
+#define OPLUS_FEATURE_DISPLAY 1
+#endif
+
+#ifdef OPLUS_FEATURE_DISPLAY
+#define OPLUS_FEATURE_DISPLAY_ADFR 1
+#define OPLUS_FEATURE_DISPLAY_HIGH_PRECISION 1
+#define OPLUS_FEATURE_DISPLAY_TEMP_COMPENSATION 1
+#define OPLUS_FEATURE_DISPLAY_ONSCREENFINGERPRINT 1
+#endif /* OPLUS_FEATURE_DISPLAY */
+/*
+ * The closed OPlus exception telemetry service is not part of this external
+ * module build.  Keep its display call sites compile-time inert; they are
+ * diagnostics only and must not introduce a dependency on unavailable
+ * kernel-internal exception infrastructure.
+ */
+#ifndef EXCEPTION_TRACKPOINT_REPORT
+#define EXCEPTION_TRACKPOINT_REPORT(fmt, ...) do { } while (0)
+#endif
+#ifndef INFO_TRACKPOINT_REPORT
+#define INFO_TRACKPOINT_REPORT(fmt, ...) do { } while (0)
+#endif
+/* Diagnostic IDs used only in payload strings for the inert telemetry hooks. */
+#ifndef OPLUS_DISP_Q_ERROR_UNDERRUN
+#define OPLUS_DISP_Q_ERROR_UNDERRUN 0
+#endif
+#ifndef OPLUS_DISP_Q_ERROR_PTR_TIMEOUT
+#define OPLUS_DISP_Q_ERROR_PTR_TIMEOUT 0
+#endif
+#ifndef OPLUS_DISP_Q_ERROR_ESD_CHECK_FAIL
+#define OPLUS_DISP_Q_ERROR_ESD_CHECK_FAIL 0
+#endif
+#ifndef OPLUS_DISP_Q_ERROR_CMD_TRANS_FAIL
+#define OPLUS_DISP_Q_ERROR_CMD_TRANS_FAIL 0
+#endif
+#ifndef OPLUS_DISP_Q_ERROR_CTRL_HW
+#define OPLUS_DISP_Q_ERROR_CTRL_HW 0
+#endif
+#ifndef OPLUS_DISP_Q_ERROR_DCDC_CHECK_FAIL
+#define OPLUS_DISP_Q_ERROR_DCDC_CHECK_FAIL 0
+#endif
+#ifndef OPLUS_DISP_Q_ERROR_DMA_IRQ_TRIGGER_FAIL
+#define OPLUS_DISP_Q_ERROR_DMA_IRQ_TRIGGER_FAIL 0
+#endif
+#ifndef OPLUS_DISP_Q_ERROR_PHY_HW
+#define OPLUS_DISP_Q_ERROR_PHY_HW 0
+#endif
+#ifndef OPLUS_DISP_Q_ERROR_POWER_CHECK_FAIL
+#define OPLUS_DISP_Q_ERROR_POWER_CHECK_FAIL 0
+#endif
+#ifndef OPLUS_DISP_Q_INFO_DYN_MIPI
+#define OPLUS_DISP_Q_INFO_DYN_MIPI 0
+#endif
+#ifndef OPLUS_DISP_Q_INFO_DYN_MIPI_INVALID
+#define OPLUS_DISP_Q_INFO_DYN_MIPI_INVALID 0
+#endif
+#ifndef OPLUS_DISP_Q_INFO_DYN_OSC
+#define OPLUS_DISP_Q_INFO_DYN_OSC 0
+#endif
+#ifndef OPLUS_DISP_Q_INFO_DYN_OSC_INVALID
+#define OPLUS_DISP_Q_INFO_DYN_OSC_INVALID 0
+#endif
+#ifndef OPLUS_DISP_Q_INFO_TEST
+#define OPLUS_DISP_Q_INFO_TEST 0
+#endif
+
```

Exact patch files in `patches/`:

| Patch | Purpose |
|---|---|
| `0001-display-default-and-first-frame.patch` | existing cont-splash patch (unchanged) |
| `0002-cont-splash-seamless-handoff.patch` | existing cont-splash patch (unchanged) |
| `0003-esd-panel-dead-recovery-fix.patch` | existing cont-splash patch (unchanged) |
| `0004-display-oplus-adfr-config.patch` | enables `CONFIG_DRM_OPLUS` + the four OPlus display subfeatures and adds the telemetry/ID shims |
| `0005-kona-5.15-adfr-build-and-pinctrl-fixes.patch` | kona/5.15 compile fixes, touchpanel compat header, `is_secondary`, aging-panic calls, TE1 pinctrl fallback |

The three existing cont-splash patches still apply with `--fuzz=0` and still compile; `verify.py` re-asserts their source markers and the five compiled `FX3_SPLASH:` strings are present in `out/msm_drm.ko`.

### 3.2 Why exactly these four features

The minimum practical set for this tree is `OPLUS_FEATURE_DISPLAY` + all four subfeatures. This is not a preference: the OPlus files are compiled as a block by `msm/Kbuild` under `OPLUS_FEATURE_DISPLAY`, and the files/headers reference subfeature-gated identifiers without local guards. Evidence from the attempt logs:

| Feature | Hard dependency evidence |
|---|---|
| `OPLUS_FEATURE_DISPLAY` | `msm/Kbuild:166-185` lists all `oplus/*.o` objects under this macro; `CONFIG_DRM_OPLUS` selects them. |
| `OPLUS_FEATURE_DISPLAY_ADFR` | Target feature; `oplus_adfr.c` is in the Kbuild block. |
| `OPLUS_FEATURE_DISPLAY_HIGH_PRECISION` | `oplus_adfr.c` uses `DSI_CMD_ADFR_HIGH_PRECISION_FPS_*`, `DSI_CMD_HPWM_ADFR_*` and `priv_info->oplus_adfr_sw_stabilize_frame_config_table` with no local guard; the enum/struct members exist only under `OPLUS_FEATURE_DISPLAY_HIGH_PRECISION` (`msm/dsi/dsi_defs.h:367-390, 898-906`). Attempt 2 failed on exactly these identifiers. |
| `OPLUS_FEATURE_DISPLAY_TEMP_COMPENSATION` | `msm/Kbuild:169-185` always compiles `oplus_display_temp_compensation.c` under `OPLUS_FEATURE_DISPLAY`; that file has **zero** subfeature guards and uses `DSI_CMD_READ_TEMP_COMPENSATION_REG` / `DSI_CMD_TEMPERATURE_COMPENSATION`, which exist only under the TEMP_COMPENSATION guard. Attempt 2 failed on these. |
| `OPLUS_FEATURE_DISPLAY_ONSCREENFINGERPRINT` | `msm/dsi/dsi_display.c:53` includes `oplus_onscreenfingerprint.h` only under the ONSCREENFINGERPRINT macro, while calls such as `oplus_ofp_get_aod_state()` at `:1236` and `oplus_get_doze_disable_time()` at `:1246` are under `OPLUS_FEATURE_DISPLAY` only; `oplus_display_private_api.c:3446` references `&oplus_attr_LCM_CABC.attr` unconditionally while the attribute is defined under ONSCREENFINGERPRINT. Attempt 2 failed on both. |

The same four-feature set is what the OP11 5.15 reference enables (`oneplus11_a16/vendor/qcom/opensource/display-drivers/config/gki_kalamadisp.conf:21-24`, and `gki_kalamadispconf.h:27-30`). `CONFIG_DRM_OPLUS=y` (not `=m`) is correct for this external build because `msm_drm-$(CONFIG_DRM_OPLUS) += …` appends the objects to the single `msm_drm.ko`; `=m` would create separate modules that the current ramdisk does not load.

## 4. Compile/link errors and fixes

Logs: `work/adfr-attempt1-build.log` … `work/adfr-attempt7-build.log`; final clean log `build.log`.

| Attempt | Symptom (file:line) | Root cause | Fix |
|---:|---|---|---|
| 1 | `msm/sde/sde_encoder.c:3848` implicit `EXCEPTION_TRACKPOINT_REPORT`; `:3849` undeclared `OPLUS_DISP_Q_ERROR_UNDERRUN`; `msm/sde/sde_encoder_phys_cmd.c:1908-1909` same for `PTR_TIMEOUT` | The closed OPlus telemetry service and its `OPLUS_DISP_Q_*` IDs are not part of this external module build | Inert `EXCEPTION_TRACKPOINT_REPORT` / `INFO_TRACKPOINT_REPORT` macros and `OPLUS_DISP_Q_*`/`OPLUS_DISP_Q_INFO_*` IDs in `gki_konadispconf.h` (`0004`). Diagnostics become no-ops; no functional path is removed. |
| 2 | `msm/dsi/dsi_display.c:1236/1246` implicit `oplus_ofp_get_aod_state` / `oplus_get_doze_disable_time`; `oplus/oplus_adfr.c:595-621,722` missing `DSI_CMD_*HIGH_PRECISION*` and `priv_info->oplus_adfr_sw_stabilize_frame_config_table`; `oplus/oplus_display_temp_compensation.c:538,681,697-698,853` missing temp-compensation enums; `oplus/oplus_display_interface.c:165-195` missing `DSI_CMD_HBM_*`/`AOR_*`; `oplus/oplus_display_private_api.c:3459` undeclared `oplus_attr_LCM_CABC`; `oplus/oplus_onscreenfingerprint.c:18` missing `touchpanel_event_notify.h` | The four subfeature macros were not yet defined, so the `dsi_defs.h` enum/struct members and header paths were invisible; the touchpanel notifier provider is not in this module set | Define all four subfeatures in `gki_konadispconf.h` (`0004`); add `oplus_touchpanel_event_notify_compat.h` and switch the include (`0005`). |
| 3 | `oplus/oplus_onscreenfingerprint.c:2464`, `oplus/oplus_display_panel_common.c:2591,3007` “no member named `is_secondary`”; `oplus/oplus_display_esd.c:130,162` undeclared `OPLUS_DISP_Q_ERROR_ESD_CHECK_FAIL` | `is_secondary` existed only under `CONFIG_PXLW_IRIS`; the ESD telemetry ID was not yet in the shim | Make `is_secondary` unconditional in `struct dsi_panel` (`0005`); add the ESD ID to the shim (`0004`). |
| 4 | `modpost: "get_eng_version" … undefined` | The vendor tree declares `unsigned int get_eng_version(void)` but no loaded module exports it; the AGING-build panic branches are the only users | First attempted a config-level stub (see attempt 5). |
| 5 | `include/soc/oplus/boot/oplus_project_data_ocdt.h:108` “expected identifier”; `oplus_project.h:26` “too many arguments provided to function-like macro invocation” | The attempt-4 `#define get_eng_version() 0` collided with the real function declaration `unsigned int get_eng_version(void);`; the force-included config header broke the header parse | Remove the stub; replace the three `if (get_eng_version() == AGING)` panic branches with `if (false)` (`0005`): `msm/sde/sde_encoder.c:3850`, `msm/dsi/dsi_ctrl.c:2779`, `msm/msm_smmu.c:520`. Only the AGING-policy “panic on error” branches are disabled; the normal recovery/else paths remain. |
| 6 | No compile error. Static audit: `oplus/oplus_adfr.c:2396` looks up `"te1_active"`; the live DT only has `pinctrl-names = "panel_active", "panel_suspend"`, so the lookup fails and `oplus_panel_pinctrl_init()` propagates the error through `dsi_panel_pinctrl_init()` → `dsi_panel_get()`, aborting panel probe | The kalama/OP11 ADFR generation expects two extra pinctrl states that the kona DT never had | Treat missing TE1 states as optional; set the pointers to NULL and return 0; guard `pinctrl_select_state()` on a non-NULL state (`0005`). The MDP TE-source switch does not depend on these pin states. |
| 7 / final | Clean build | — | 0 errors, 0 warnings (`build.log`). |

## 5. Build and artifact

The end-to-end entry point is `./build.sh` (see [build.sh](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/build.sh)). It performs the baseline build, applies `0001`–`0005`, builds the candidate, strips debug info, and runs `verify.py`.

Core command (same flags as the shipping recipe):

```bash
export PATH="$CLANG_BIN:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
make -C "$KERNEL_SRC" -j8 V=1 M="$MOD_SRC" \
  KBUILD_EXTRA_SYMBOLS="$EXPORTS" \
  CONFIG_ARCH_KONA=y CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y \
  DISPLAY_ROOT="$BUILD_SRC" KERNEL_SRC="$KERNEL_SRC" \
  O="$KERNEL_OUT" modules
llvm-strip --strip-debug out/msm_drm.ko
```

Artifacts:

| Artifact | Path | SHA-256 | Size |
|---|---|---|---:|
| Final module | `out/msm_drm.ko` | `0b0c6de8ce6ee7d888ad263c866ab8190fff995f7007b7ee6656e86bab8833c8` | 5,899,008 |
| Unstripped candidate | `work/msm_drm.candidate-unstripped.ko` | `a7832caff1c5f5bddeb2452e8ab43f0a3bea141e29b61c763ae6f32cb121bbbc` | 57,904,376 |
| Full candidate build log | `build.log` | `012da3588d6307653117a94b9c1f4e83c0d2d3c760a2c51d4bdd527d341efa53` | 1,230,460 |
| Offline verification JSON | `work/offline-verify.json` | `b0d5b52f252b8ba272d27a27ac0ac1c39dbbc3170be77d122d6701cb3b5ac0b5` | — |
| Baseline build log | `work/baseline-build.log` | `6f625cc2769b0b5378af2f85e279da037a2959beb923a8cf5b19b9c23595e462` | 1,034,306 |
| Baseline Module.symvers | `work/baseline.Module.symvers` | `fa7c5e60a0383a4eb0705bc492a166f31d174b30c8ff8389512be51517eee7f3` | — |
| Candidate Module.symvers | `work/candidate.Module.symvers` | `98b4b150d8ad42439898e0abf74b367276438865134c775b78f9348cd692bd25` | — |

`./build.sh` was run twice end-to-end. Both runs completed with `rc=0`; the module size and symbols are identical. Byte hashes differ between runs because the kernel build injects `BUILD_TIMESTAMP=…` into the compile flags (the string is part of the module). The hash reported above is the final run.

## 6. Static verification

`verify.py` is a copy/adaptation of `display-fix/cont-splash/verify.py`. It parses the module, checks vermagic/CFI/strip state, resolves every undefined symbol and `__versions` CRC against the kernel + ramdisk + `all-exports.symvers`, compares exports against the boot-19 baseline and the shipping module, checks the cont-splash source markers, and repacks boot-19 to check capacity.

| Check | Result |
|---|---|
| Vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` — matches shipping/current kernel |
| Module size (stripped) | 5,899,008 bytes |
| Debug sections after `llvm-strip --strip-debug` | none |
| `__cfi_check` | present |
| Undefined symbols | 629 |
| Unresolved symbols | **0** |
| `__versions` imports | 630 |
| CRC mismatches | **0** |
| Exported symbols | 105 |
| Baseline exports retained | **38 / 38**, no removals |
| Existing export CRC changes | **0** (38/38 identical to shipping `a3594c90…`) |
| New exported symbols | 67, listed in Appendix A |
| New exports duplicating a loaded provider | **0** (checked against kernel + ramdisk + all-exports; also checked the 25 vendor modules) |
| oplus_adfr strings | 0 baseline → **388** candidate |
| adfr strings (raw) | 0 shipping; 49 stripped baseline (all build-path/BTF); **977** candidate |
| adfr strings (build path filtered) | 0 baseline; **917** candidate |
| oplus strings (raw) | 1 shipping; 50 stripped baseline; **2,407** candidate |
| Module depends | `qcom_iommu_util, mem_buf_dev, pinctrl-msm, qcom-scm, device_info, boot_mode` |
| Boot-19 deps loaded after `msm_drm` | `boot_mode` — **packaging action required, see top** |
| Boot-19 `modules.dep` missing deps | `device_info`, `boot_mode` — regenerate with depmod |
| Boot-19 repack | image 91,197,440 vs 99,954,688 → **-8,757,248** bytes; cap 100,663,296 |
| Boot-19 headroom | 708,608 bytes (not the limiting factor: the candidate is stripped and much smaller than the 40 MB active module) |
| Size delta vs fresh baseline stripped | +1,681,856 bytes (4,217,152 → 5,899,008) |

Note on the string counts: the implementation directory is literally named `adfr-oplus-fix`, so the module's BTF/debug-path string table contains `/…/adfr-oplus-fix/work/build-source/…` for every source file. Raw `grep -i adfr` is therefore dominated by build paths even for the baseline. The path-filtered numbers above and `grep -c oplus_adfr` are the meaningful functional checks.

## 7. Runtime surface that will now be consumed

### 7.1 Sysfs

`oplus_display_private_api_init()` creates `/sys/kernel/oplus_display` and a symlink `panel` to the DSI device. The group is built from `oplus_display_attrs[]` in `oplus/oplus_display_private_api.c`. The nodes relevant to this change:

| Group | Nodes |
|---|---|
| Always (under `OPLUS_FEATURE_DISPLAY`) | `audio_ready`, `seed`, `panel_serial_number`, `dump_info`, `panel_dsc`, `power_status`, `display_regulator_control`, `panel_id`, `sau_closebl_node`, `write_panel_reg`, `dsi_cmd`, `dim_alpha`, `dim_dc_alpha`, `dimlayer_bl_en`, `dimlayer_set_bl`, `debug`, `esd_status`, `notify_panel_blank`, `ffl_set`, `spr`, `dither`, `roundcorner`, `dynamic_osc_clock`, `max_brightness`, `ccd_check`, `iris_rm_check`, `panel_pwr`, `dsi_log_switch`, `trace_enable`, `backlight_smooth`, `pwm_turbo`, `ffc_mode`, `hbm_max`, `pwm_onepulse`, `shutdownflag`, `main_panel_name` |
| ADFR (`OPLUS_FEATURE_DISPLAY_ADFR`) | `adfr_config`, `mux_vsync_switch`, `test_te` |
| HIGH_PRECISION | `high_precision_rscc_set` |
| TEMP_COMPENSATION | `temp_compensation_config`, `ntc_temp`, `shell_temp` |
| ONSCREENFINGERPRINT | `fp_type`, `hbm`, `aor`, `dimlayer_hbm`, `notify_fppress`, `aod_light_mode_set`, `ultra_low_power_aod_mode`, `longrui_aod`, `LCM_CABC` |

The ADFR node to read back on-device is `/sys/kernel/oplus_display/adfr_config` (expected `0x7` after init, or `0x0` in factory mode). `ADFR_INFO`/`ADFR_DEBUG` messages go to the kernel log (`dmesg | grep -i adfr`).

### 7.2 DT properties

Find X3 live DT values (checked against `boot19/work/pack/final-effective.dts` and the stock `/home/bruce/kernel_build/fx3_device_analysis/dtbo/dtbo.0.dts`):

| Property | Find X3 value | What the enabled code does |
|---|---|---|
| `oplus,adfr-config` | `<0x07>` on all three panel variants | `oplus_adfr_init()` sets `config = 7` = GLOBAL(bit0) + FAKEFRAME(bit1) + VSYNC_SWITCH(bit2); bit3 (mux mode) is clear, so the code selects the **TE-source** mode. |
| `oplus,adfr-fakeframe-config` | present (12 references) | Per-mode fakeframe command config is parsed; fakeframe logic is active. |
| `oplus,adfr-mux-vsync-switch-gpio` | **absent** | Not requested because the config selects TE-source mode, not mux mode. |
| `oplus,adfr-test-te-gpio` | **absent** | `oplus_adfr_register_test_te_irq()` skips registration; test-TE sysfs set returns an error/no-op. |
| `oplus,adfr-min-fps-mapping-table`, `oplus,adfr-high-precision-fps-mapping-table`, `oplus,adfr-osync-*` | **absent** | Parsed with defaults/zero; min-fps, high-precision mapping and osync tables are effectively empty. |
| `qcom,mdss-dsi-adfr-pre-switch-command` / `-state` | present on the SDC/OA timings | Parsed as a DSI command set (`dsi_panel.c:2248/2487`). It is sent by `oplus_adfr_pre_switch_send()` only when `oplus,ddic-scaler-need-wait-te` is set, or by the mux path; see §8. |
| `qcom,mdss-dsi-panel-vsync-source` | `1` on SDC timings, absent on OA timings | Parsed into `dsi_display_mode.vsync_source` (`dsi_display.c:7743`). In this tree it is only consumed by `oplus_adfr_te_source_vsync_switch_get_modes_helper()` when the parsed value is out of range; it does not directly program the MDP TE source. |
| `qcom,vsync-switch-gpio` | `<&tlmm 100 0>` (GPIO 100) | **Not read by this driver generation.** `strings` on the candidate has 0 occurrences; the stock Find X3 6.6 `msm_drm.ko` also has 0 occurrences of `vsync-switch-gpio`. This property is not the mechanism used by the 5.15 OPlus code. |
| `qcom,mdss-dsi-h-sync-skew` | `0` on the display timings | `h_skew = 0` for all modes. The ADFR TE heuristic (`h_skew == OPLUS_ADFR` → TE, else TP) therefore selects TP for same-resolution refresh switches. |
| `oplus,ddic-scaler-need-wait-te` | **absent** | `dsi_display.c:9471` leaves the pre-switch command block disabled in the DMS/PPS path. |
| `oplus,dsi-pinctrl-names` | **absent** | `oplus_panel_pinctrl_init()` skips the OPLUS panel pinctrl group. |
| `pinctrl-names` on `qcom,dsi-display-primary` | `"panel_active", "panel_suspend"` | No `te1_active`/`te1_suspend` states. The new fallback makes this non-fatal; TE1 pin muxing still happens through the `panel_active` group (`sde_te1_active` phandle is in `pinctrl-0`). |
| `oplus,ofp-longrui-aod-config`, `oplus,dsi-fod-brightness`, `oplus,dsi-dc-brightness`, `oplus,mdss-dsi-vendor-name`, `oplus,mdss-dsi-manufacture` | present | Parsed by the enabled ONSCREENFINGERPRINT/backlight code; no new failure path found. |

## 8. The runtime gap (why the bug is not proven fixed)

The enabled code is the kalama/OP11 5.15 ADFR generation, not the original Find X3 driver. Its TE-switch contract expects one of:

1. **TE-source mode** (`config` bit3 clear): separate `te1_active`/`te1_suspend` pinctrl states in the panel's pinctrl device, and an `h_skew` value that distinguishes SA from OA. The Find X3 DT has neither: `pinctrl-names` is only `panel_active`/`panel_suspend`, and `qcom,mdss-dsi-h-sync-skew` is `0` on every timing.
2. **Mux mode** (`config` bit3 set): `oplus,adfr-mux-vsync-switch-gpio`. The Find X3 DT does not have this property; it has the differently named `qcom,vsync-switch-gpio`, which this code does not read.

With `config = 0x07`, mode is TE-source. `oplus_adfr_timing_te_source_vsync_switch()` therefore runs, but with `h_skew = 0` it resolves `te_source = TP (0)` for a same-resolution 120↔60 switch. The initial `sde_enc->te_source` also comes from `qcom,panel-te-source = <0>` (`display->te_source = 0`), so the MDP TE source does not change on the switch. The DDIC-side `qcom,mdss-dsi-adfr-pre-switch-command` is only sent when `oplus,ddic-scaler-need-wait-te` is set (absent) or in mux mode (not selected). The result is that the module may load and the ADFR code may run, but the specific TE/mux transition that the diagnosis blames is not exercised by the current DT.

This is a **runtime/design finding**, not a compile failure. The module is safe to load, but do not treat it as a proven fix for the 120→60 garbling. Recommended follow-up, in increasing invasiveness:

1. **On-device observation first** (after applying the boot_mode packaging fix): run `dmesg | grep -i adfr`, read `/sys/kernel/oplus_display/adfr_config` and `/sys/kernel/oplus_display/mux_vsync_switch`, switch 120→60, and capture `dmesg`/`sde_evtlog`. If the panel still garbles, the gap above is confirmed.
2. **DT-only experiment** (coordinator decision, not done here): add `oplus,ddic-scaler-need-wait-te;` to the panel node to exercise the pre-switch command; or add the `te1_active`/`te1_suspend` pinctrl states and `pinctrl-names` entries (the base DT already has `sde_te1_active`/`sde_te1_suspend` nodes, so this is a small overlay change).
3. **Code adaptation** (follow-up task): either
   - teach `oplus_adfr_init()` to accept `qcom,vsync-switch-gpio` as an alias for `oplus,adfr-mux-vsync-switch-gpio` and force mux mode for the Find X3 config, or
   - use the per-timing `qcom,mdss-dsi-panel-vsync-source` value to drive `sde_enc->te_source` instead of the `h_skew` heuristic (the DT already encodes `1` for SDC/TE1 and `0` for OA/TE0), or
   - port the stock Find X3 6.6 `oplus_adfr` TE/`oa-use-fixed-te` handling (reference: `/home/bruce/coloros_port/build/portrom_old/images/vendor_dlkm/lib/modules/msm_drm.ko`, which contains `oplus_adfr_is_oa_use_fixed_te` and does not reference `qcom,vsync-switch-gpio` either).

The alias/mux option is the smallest code change; the per-timing `qcom,mdss-dsi-panel-vsync-source` option has the most direct DT evidence (the property is already populated as `1` for SDC/TE1 and `0` for OA/TE0). Either must be validated on hardware before committing to a fix.

## 9. Residual risks and deliberate omissions

1. **No hardware validation.** Everything in this report is static. Panel probe, ADFR init, sysfs creation, the TE path, and the 120↔60 transition are untested. The pinctrl fallback is based on the live DT (`pinctrl-names`), not a device run.
2. **Boot-time dependency order.** `get_boot_mode` from `boot_mode.ko` is a new hard dependency; the current ramdisk loads it after `msm_drm.ko` and does not list it in `msm_drm.ko`'s `modules.dep` line. This must be fixed in packaging or the module will not load. See the top of this report for the exact action.
3. **67 new exports.** No existing export CRC changed, and no loaded module/provider currently imports or exports these names. They are the OPlus display API (`oplus_display_*`, `dsi_panel_set_backlight`, `sde_connector_update_backlight`, ADFR log-level variables, etc.). A future module that assumes the old 38-symbol export set is unaffected; a future module that also defines one of these names could collide. Appendix A lists all of them.
4. **Inert telemetry.** `EXCEPTION_TRACKPOINT_REPORT` and `INFO_TRACKPOINT_REPORT` are no-ops; OPlus exception telemetry payloads are lost. No display function depends on them.
5. **Touchpanel notifier is a no-op.** `oplus_touchpanel_event_notify_compat.h` keeps the `touchpanel_event` ABI and makes register/unregister return 0. Fingerprint press notifications driven by the touchpanel are not delivered to the display code; the display sysfs FP nodes (`fp_type`, `hbm`, `notify_fppress`, etc.) remain available. If touch-driven FOD behavior is required, the real `touchpanel_event_notify.h` provider must be added to the module set and the compat header removed.
6. **Aging panic branches disabled.** The three `if (get_eng_version() == AGING) { SDE_DBG_DUMP(..., "panic"); }` branches are now `if (false)`. Only AGING-build panic diagnostics are lost; the normal recovery/else path is unchanged. A future AGING build needs the `oplus_project` export or a supported alternative.
7. **Size/headroom.** The stripped candidate is 5,899,008 bytes, +1,681,856 vs the fresh stripped baseline (4,217,152). The current boot-19 image contains a 40 MB unstripped `msm_drm.ko`, so replacing it shrinks the image by ~8.76 MB compressed and stays far under the 100,663,296-byte cap. If a future boot recipe uses a stripped 4.2 MB baseline and relies on the 708,608-byte headroom, this module would exceed that headroom; the coordinator must keep using the stripped-module replacement path or re-check capacity.
8. **`is_secondary` layout.** The field was moved out of `CONFIG_PXLW_IRIS` to be unconditional. This changes the internal `struct dsi_panel` layout only; no exported ABI or other module sees it. PXLW iris builds still compile because the field remains available.
9. **Other OPlus features are enabled.** TEMP_COMPENSATION and ONSCREENFINGERPRINT are required to compile the block, but their runtime paths (thermal compensation, FOD/HBM/AOD) are untested on this DT. Their DT properties are mostly absent/defaulted; the code should degrade, but that is static reasoning only.
10. **No DTBO edit, no boot image, no git.** As required.

## 10. Artifact list and hashes

`SHA256SUMS` in this directory covers the report, all five patches, `build.sh`, `verify.py`, `out/msm_drm.ko`, and `build.log`. Additional evidence retained in `work/` includes the baseline/candidate modules, both build logs, both `Module.symvers`, the offline verification JSON, and the attempt logs.

Key paths:

- [build.sh](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/build.sh)
- [verify.py](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/verify.py)
- [out/msm_drm.ko](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/out/msm_drm.ko)
- [build.log](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/build.log)
- [work/offline-verify.json](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/work/offline-verify.json)
- [patches/0004-display-oplus-adfr-config.patch](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/patches/0004-display-oplus-adfr-config.patch)
- [patches/0005-kona-5.15-adfr-build-and-pinctrl-fixes.patch](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/patches/0005-kona-5.15-adfr-build-and-pinctrl-fixes.patch)

## Appendix A — 67 new exported symbols

All CRCs below are from `work/candidate.Module.symvers`. None of these names is currently imported or exported by the kernel, the boot-19 ramdisk modules, or the 25 vendor-partition modules; none duplicates a provider in `all-exports.symvers`. The 38 shipping exports retain their exact CRCs (verified against the `__crc_*` symbols in `msm_drm.shipping-reference-a3594c.ko`).

| Symbol | CRC | Imported by loaded modules |
|---|---|---|
| `__oplus_get_power_status` | `0xbbd7955e` | none |
| `__oplus_set_power_status` | `0x127e3d55` | none |
| `_sde_connector_update_bl_scale_` | `0x80f92077` | none |
| `_sde_crtc_get_kms_` | `0xfe452487` | none |
| `backlight_smooth_enable` | `0x72761f5e` | none |
| `cmd_set_prop_map` | `0xf41caada` | none |
| `cmd_set_state_map` | `0x784be18c` | none |
| `dc_apollo` | `0xca7bf926` | none |
| `dc_apollo_enable` | `0x7b61a900` | none |
| `dsi_ctrl_cmd_transfer` | `0xaee47a72` | none |
| `dsi_ctrl_validate_host_state` | `0xeb774e94` | none |
| `dsi_host_alloc_cmd_tx_buffer` | `0xbf37663a` | none |
| `dsi_panel_set_backlight` | `0x5091548a` | none |
| `dsi_panel_tx_cmd_set` | `0x46374952` | none |
| `dsi_pwr_enable_regulator` | `0x528046e5` | none |
| `dsi_pwr_enable_regulator_v2` | `0x92e23c3a` | none |
| `g_oplus_sw_reset_ctrl_flag` | `0x0702e596` | none |
| `g_oplus_vreg_ctrl_config` | `0xa67217a0` | none |
| `get_kms_` | `0x3bfae2a5` | none |
| `get_main_display` | `0x4c8309ad` | none |
| `get_sec_display` | `0x4749aee5` | none |
| `lcd_closebl_flag` | `0x6732531e` | none |
| `oplus_adfr_display_id` | `0xa02ccb73` | none |
| `oplus_adfr_log_level` | `0x00539320` | none |
| `oplus_backlight_delta` | `0x2ba4c195` | none |
| `oplus_backlight_time` | `0xa92744ca` | none |
| `oplus_debug_max_brightness` | `0x4cf70d0b` | none |
| `oplus_dimlayer_bl` | `0x3f9012c9` | none |
| `oplus_dimlayer_bl_alpha` | `0xe04bcf6f` | none |
| `oplus_dimlayer_bl_alpha_value` | `0xa5f52173` | none |
| `oplus_dimlayer_bl_enable` | `0x3aed0b1e` | none |
| `oplus_dimlayer_bl_enable_real` | `0x84cd6a8b` | none |
| `oplus_dimlayer_bl_enabled` | `0x874c952c` | none |
| `oplus_display_get_resolution` | `0x3f984823` | none |
| `oplus_display_register_client` | `0xf0bf1d97` | none |
| `oplus_display_set_power` | `0x57bb35f7` | none |
| `oplus_display_set_vendor` | `0xaf1db2fa` | none |
| `oplus_display_trace_enable` | `0xcf30d92c` | none |
| `oplus_display_unregister_client` | `0x3ee65e46` | none |
| `oplus_dither_enable` | `0x86c755f8` | none |
| `oplus_dsi_log_type` | `0xe733a5ca` | none |
| `oplus_enhance_mipi_strength` | `0x9d1cc59c` | none |
| `oplus_event_data_notifier_trigger` | `0x84912f92` | none |
| `oplus_ffl_trigger_finish` | `0x1ab5bfcd` | none |
| `oplus_get_panel_brightness` | `0x7e01ec19` | none |
| `oplus_interpolate` | `0xecab1c5f` | none |
| `oplus_is_factory_boot` | `0x129a7dcd` | none |
| `oplus_is_silence_reboot` | `0xba7751c2` | none |
| `oplus_last_backlight` | `0x1822446c` | none |
| `oplus_lcd_log_level` | `0xb8f9cbec` | none |
| `oplus_ofp_display_id` | `0xd32627e8` | none |
| `oplus_ofp_log_level` | `0xd6a98ba7` | none |
| `oplus_panel_backlight_notifier` | `0xe49642a8` | none |
| `oplus_panel_event_data_notifier_trigger` | `0x54c829f4` | none |
| `oplus_panel_parse_config` | `0xb70a0c85` | none |
| `oplus_panel_process_dimming_v2` | `0x0e05d37e` | none |
| `oplus_panel_process_dimming_v2_post` | `0x7aa6a5f7` | none |
| `oplus_panel_process_dimming_v3` | `0x36f23a0b` | none |
| `oplus_panel_update_seed_backlight` | `0x417f0f46` | none |
| `oplus_request_power_status` | `0x50a3965c` | none |
| `oplus_sde_evtlog_dump_read` | `0x15aac9ea` | none |
| `oplus_seed_backlight` | `0x960e4045` | none |
| `oplus_start_ffl_thread` | `0x7083c59e` | none |
| `oplus_temp_compensation_log_level` | `0x2d7ae32b` | none |
| `oplus_underbrightness_alpha` | `0x528dc1c8` | none |
| `oplus_wait_for_vsync` | `0x748f76f0` | none |
| `sde_connector_update_backlight` | `0xb183bebe` | none |

## Appendix B — exact patch application test

A pristine copy of the baseline source was created, then `0004` and `0005` were applied with `patch --fuzz=0 -p1`. `diff -ruN` against the built `work/build-source/display-drivers` (excluding objects, `.ko`, `.cmd`, `.d`, `.mod*`, `Module.symvers`, `modules.order`) produced **0 lines**: the patches exactly reproduce the source that produced `out/msm_drm.ko`. The three cont-splash patches also apply with `--fuzz=0` and remain in the final source.

