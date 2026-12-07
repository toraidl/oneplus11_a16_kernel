# Plan B — Enable OPlus ADFR in the Find X3 5.15 `msm_drm.ko`

## 0. Role

You are a senior Qualcomm MSM display kernel engineer. Your job is to enable the
already-present OPlus display/ADFR code in the external `msm_drm` driver module
that this project loads on an OPPO Find X3 (kona / SM8250), fix the build fallout,
and deliver a statically verified `msm_drm.ko`. You do not touch the device.

## 1. Background and root cause

Device: OPPO Find X3 `PEDM00` (`adb` serial `7f95dee9`, LAN `192.168.2.169:5555`),
Android 17 / ColorOS 17, kernel `5.15.197-o-g5f6c469e916c-dirty`, using this
project's ported 5.15 kernel. `msm_drm` is an **external module** (`.ko`) loaded
from the boot ramdisk at `/lib/modules/5.15/msm_drm.ko`.

Known defect: switching refresh rate 120 Hz -> 60 Hz in Settings garbles the
panel; switching back to 120 Hz recovers. Diagnosis (already done, do not redo):

- 120 Hz runs on `hwcId=0` = `timing@sdc_fhd_120` (SDC / TE1, `qcom,mdss-dsi-panel-vsync-source = <1>`).
- Selecting 60 Hz makes the framework pick `hwcId=13` = `timing@oplus_fhd_60` (OA / TE0).
- The shipped `msm_drm.ko` contains **no** `oplus_adfr` logic and no
  `/sys/kernel/oplus_display/` node, so it never sends
  `qcom,mdss-dsi-adfr-pre-switch-command`, never toggles
  `qcom,vsync-switch-gpio` (GPIO 100) and never reprograms the TE source.
  DDIC ends up in OA 60 Hz / TE0 while MDP/DSI still sync on SDC 120 Hz / TE1.
- The Find X3 DTBO already carries everything needed:
  `/home/bruce/kernel_build/fx3_device_analysis/dtbo/dtbo.0.dts`
  - `oplus,adfr-config = <0x07>;` (line ~7523)
  - `qcom,vsync-switch-gpio = <&tlmm 0x64 0x00>;` (GPIO 100)
  - `qcom,mdss-dsi-panel-vsync-source = <0x01>;` and
    `qcom,mdss-dsi-adfr-pre-switch-command = [...]` on the six SDC timings.
  So **no DTBO change is expected**; report if you conclude one is needed.

## 2. The key fact that defines the work (verify, then use it)

The OPlus display code is already in the tree — it is only switched off in the
build configuration:

- Build source used for the shipping module:
  `/home/bruce/kernel_build/fx3_device_analysis/review-e5at-cold-post-on-20261202/src/display-drivers`
  - `oplus/` exists and is **byte-identical** to
    `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/oplus/`
  - `msm/dsi/dsi_panel.c` already has 181 `adfr` references (guarded by
    `#ifdef OPLUS_FEATURE_DISPLAY` / `..._ADFR`), same as the OP11 tree.
  - `msm/Kbuild` already lists `../oplus/oplus_adfr.o` under
    `msm_drm-$(CONFIG_DRM_OPLUS)`.
- What disables it:
  - `config/gki_konadispconf.h` ends with
    `#undef OPLUS_FEATURE_DISPLAY` ("The vendor kernel defines this globally,
    including for external modules.").
  - `config/gki_konadisp.conf` has no `CONFIG_DRM_OPLUS` and no
    `OPLUS_FEATURE_DISPLAY_*` exports.
- The kernel build itself injects `-DOPLUS_FEATURE_DISPLAY` globally
  (`oneplus11_a16/kernel_platform/msm-kernel/Makefile` ~line 592-596,
  `KBUILD_CFLAGS/CFLAGS_MODULE`), which the `#undef` in the `-include` header
  cancels for this module.

So Plan B is **not** a from-scratch port of `oplus_adfr.c`: it is (a) enable the
smallest correct set of OPlus display config for kona, (b) make it compile and be
correct on kona/5.15, (c) prove the exported ABI did not regress.

Reference implementation (same 5.15 generation, OnePlus 11):
`/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/`
(`oplus/oplus_adfr.c|h`, hooks in `msm/dsi/dsi_panel.c`, `msm/dsi/dsi_display.c`).

## 3. Scope — what to do

Work in a **new, exclusive directory** (nothing outside it may be modified):

```
/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/
```

Steps:

1. `cp -a` the shipping build recipe
   `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/display-fix/cont-splash/build.sh`
   into your directory and adapt paths so that your `work/`, `patches/`, `out/`
   live under `adfr-oplus-fix/`. Reproduce the current baseline first: rebuild
   the unchanged source and confirm it reproduces the shipping module's
   characteristics (same vermagic, comparable size, zero `oplus_adfr` strings,
   `verify.py`-equivalent checks pass). If the baseline does not reproduce,
   stop and report — do not build on an unproven baseline.
2. Enable OPlus display support incrementally in your copied `config/gki_konadisp.conf`
   and `config/gki_konadispconf.h`:
   - add `CONFIG_DRM_OPLUS=y` and remove/neutralize the `#undef OPLUS_FEATURE_DISPLAY`;
   - enable the **minimum** feature set needed for ADFR: `OPLUS_FEATURE_DISPLAY`
     plus `OPLUS_FEATURE_DISPLAY_ADFR`. Enable
     `HIGH_PRECISION` / `TEMP_COMPENSATION` / `ONSCREENFINGERPRINT` **only** if a
     hard dependency forces it, and justify each one in the report.
   - keep the change expressible as a patch file in `patches/`.
3. Fix compile/link errors for kona/5.15 as they appear. Prefer smallest,
   upstream-consistent fixes; do not "fix" by deleting ADFR logic. Keep all
   existing cont-splash behavior intact (the 3 existing patches:
   `0001-display-default-and-first-frame`, `0002-cont-splash-seamless-handoff`,
   `0003-esd-panel-dead-recovery-fix` must still apply and still work).
4. Make sure the ADFR path degrades safely when DT properties are absent
   (panel without `oplus,adfr-config` must not crash / must behave as today).
5. Produce the artifact and a report in your directory.

Build environment (copy from the shipping `build.sh`, do not invent new paths):

```
SOURCE_BASE=/home/bruce/kernel_build/fx3_device_analysis/review-e5at-cold-post-on-20261202/src/display-drivers
KERNEL_SRC=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel
KERNEL_OUT=/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out
CLANG_BIN=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
EXPORTS=/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/all-exports.symvers
make -C "$KERNEL_SRC" -j8 V=1 M="$MOD_SRC" KBUILD_EXTRA_SYMBOLS="$EXPORTS" \
     CONFIG_ARCH_KONA=y CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y \
     DISPLAY_ROOT="$BUILD_SRC" KERNEL_SRC="$KERNEL_SRC" O="$KERNEL_OUT" modules
```

Then `llvm-strip --strip-debug out/msm_drm.ko` (same as shipping recipe).

## 4. Constraints

- Only write inside `adfr-oplus-fix/`. Never modify
  `display-fix/cont-splash/`, `review-e5at-.../src/`, `oneplus11_a16/`, existing
  `boot*/` images, DTB/DTBO, or any git-tracked file.
- Do not run `adb`, fastboot, or touch any device. No flashing, no rebooting,
  no pushing to the device.
- Do not `git add/commit/push` anything.
- Keep the module loadable by the existing kernel: vermagic must remain
  `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.
- `out/msm_drm.ko` must have zero unresolved symbols and zero CRC mismatches
  against `all-exports.symvers` + `ramdisk-exports.symvers` (use
  `display-fix/cont-splash/verify.py` as the reference implementation; copy and
  adapt it into your directory).
- Report the exported-symbol CRC table comparison vs the shipping module
  (`a3594c901ac2a87b1a7a0116d838e438f1e4fdc3f3219b21636e4239dee5eeac`). If
  enabling OPlus changes any exported symbol CRC, list every changed symbol and
  say which other modules import them — that is a blocking finding, not a
  detail to gloss over.
- Module must not grow beyond the boot ramdisk headroom (baseline verification
  showed ~708 KB headroom on boot-19; the candidate image got much smaller after
  the baseline strip, but report the final size delta).

## 5. Evidence required in the report

`PLAN_B_REPORT.md` in your directory must contain:

1. Config diff (unified) actually applied, and the exact patch files.
2. Every compile/link error encountered and how it was fixed (file, symptom,
   fix rationale).
3. Build command and full log path (`build.log`), plus `sha256sum out/msm_drm.ko`.
4. Static checks, as a table: vermagic, module size, undefined symbols,
   unresolved symbols, version imports, CRC mismatches, `strings | grep -c oplus`
   and `strings | grep -i adfr`, exported symbol CRC table equal/not-equal to
   baseline.
5. A precise statement of which runtime sysfs/debugfs nodes and DT properties the
   enabled code will now consume (`/sys/kernel/oplus_display/*`, `adfr-config`,
   `vsync-switch-gpio`, `adfr-pre-switch-command`), so the coordinator can verify
   on-device.
6. Residual risks and anything you deliberately did not do.
7. `SHA256SUMS` covering the report, patches, `build.sh`, `verify.py`,
   `out/msm_drm.ko` and `build.log`.

## 6. Forbidden

No device access, no flashing/boot image packing, no DTBO edits, no git
operations, no changes outside `adfr-oplus-fix/`, no paid services or downloads.
