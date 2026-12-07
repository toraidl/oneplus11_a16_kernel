# boot-38 — brightness fallback + ADFR DMS pre-switch — PASS OFFLINE

**Date:** 2026-12-07  
**Device target:** OPPO Find X3 `PEDM00` (kona / SM8250), ColorOS 17, 5.15.197  
**Base:** boot-37 ADFR image, kernel + DTB + cmdline + bootconfig + `modules.load`/`modules.dep` unchanged  
**Status:** packed and offline-validated only; **not flashed, no device access**.

## Image

| Item | Value |
|---|---|
| Image | `boot-integrated-38-brightness.img` |
| SHA-256 | `b64e0cb0cd57cf11365d00ba548867a20bc55597780644ac86f0791464ebfb38` |
| Size | 91,029,504 B |
| Cap / headroom | 100,663,296 B / **9,633,792 B** |
| Base (boot-37) | `9d3af4058b11989fce04664888db4b1cafce5076432cc9587afc8c81dfb73c9a`, 91,033,600 B |
| Candidate module | `a70f2246b14d52e1c479f0e706bb997b6ec5e93aa875cfc48da6b7d9938e5de9`, 5,901,832 B |
| Boot-37 module (ABI reference) | `0b0c6de8…`, 5,899,008 B |
| Module size delta | **+2,824 B** |
| Packaged module SHA | same as candidate |
| Kernel SHA | `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5` |
| DTB SHA | `f8a9b18df87dd7f092c837c5e473b7549262814b020f9765fefb7ca2511d4201` |

The new ramdisk (gzip + bootconfig footer) is 48,416,780 B vs 48,422,347 B in boot-37 (gzip streams alone: 48,416,624 vs 48,422,191); the image is **one 4 KiB page smaller** even though the module itself is 2,824 B larger. Boot-37's 31-gate load-order state is inherited unchanged.

## What changed (and only this)

1. `lib/modules/5.15/msm_drm.ko` → boot-38 candidate.
2. **No** change to `modules.load`: `boot_mode.ko` remains line 76, `msm_drm.ko` line 77, all other 134 entries in the same order.
3. **No** change to `modules.dep`: the `msm_drm.ko:` line already lists `device_info.ko` and `boot_mode.ko`; all 136 lines are byte-identical to boot-37.

Everything else is byte-identical to boot-37: kernel, DTB, second/recovery DTBO, cmdline, bootconfig footer, and **174 of 175** CPIO records. The only changed CPIO record is `msm_drm.ko`; its uid/gid/mode/mtime/order are preserved, only the file size field changes. The header differs only in the ramdisk-size bytes (16–17 for this smaller ramdisk).

## Fix 1 — boot-animation brightness

### Root cause

With `OPLUS_FEATURE_DISPLAY` enabled, the old path was:

- `dsi_panel.c` skipped the qcom `qcom,mdss-brightness-default-level` read under `#ifndef OPLUS_FEATURE_DISPLAY`;
- `oplus_bl.c` read `oplus,dsi-brightness-normal-max-level`; missing → `brightness_normal_max_level = brightness_max_level` (4095);
- `oplus_bl.c` read `oplus,dsi-brightness-default-level`; missing → `brightness_default_level = brightness_normal_max_level` (4095);
- `sde_connector.c` OPLUS branch set `props.brightness = brightness_default_level` (4095).

The live `dvt_id07` panel has `qcom,mdss-brightness-default-level = <0x190>` (400) and `qcom,mdss-brightness-normal-max-level = <0x7ff>` (2047), but not the `oplus,dsi-*` names. The boot animation therefore started at 4095.

### Change (`patches/0006-brightness-fallback.patch`)

In `oplus_panel_parse_bl_config()` (`oplus/oplus_bl.c`):

- `oplus,dsi-brightness-normal-max-level` missing → `qcom,mdss-brightness-normal-max-level`; if both missing → constant **400** (`0x190`); if 0 → 400; clamp to `brightness_max_level`.
- `oplus,dsi-brightness-default-level` missing → `qcom,mdss-brightness-default-level`; if both missing → constant **400**; if 0 → 1; clamp to `brightness_max_level`.
- No path falls back to `brightness_max_level` any more.

On this panel the resulting values are:

| Field | boot-37 | boot-38 | Source |
|---|---:|---:|---|
| `brightness_max_level` | 4095 | 4095 | `qcom,mdss-brightness-max-level` unchanged |
| `brightness_normal_max_level` | 4095 | **2047** | qcom `0x7ff` |
| `brightness_default_level` | 4095 | **400** | qcom `0x190` |
| initial `props.brightness` | 4095 | **400** | `sde_backlight_setup()` |

So the boot animation default brightness moves **from 4095 (maximum) to 400**. The backlight `max_brightness` remains 4095, and Android settings still write `bd->props.brightness`; `sde_backlight_device_update_status()` uses that value (clamped to max/thermal), so the system brightness slider continues to override the boot default normally. `sde_connector.c` itself was not modified: its OPLUS branch now receives the corrected 400 instead of 4095.

## Fix 2 — DMS pre-switch command

### Root cause

`boot37-adfr/live-switch-60-adfr2.txt` shows the order

```
post-mode-switch-on-command
[ADFR] refresh_rate:60,h_skew:1,fakeframe:0
timing-switch-command
post-panel-on-command
```

with no `qcom,mdss-dsi-adfr-pre-switch-command` at all. The existing call sits inside the PPS block guarded by `ddic_scaler_need_wait_te`, and that DT property is absent; additionally, FPS-only DMS switches set `DSI_MODE_FLAG_DMS_FPS` and skip that PPS block entirely. The S6E3HC3 needs the pre-switch BD/B0/F7 sequence before the timing switch to leave SDC auto mode. The fix is code-only; no DT/DTBO property is added.

### Change (`patches/0007-adfr-pre-switch-dms.patch`)

- Added `oplus_adfr_panel_is_supported()` (panel → params → `oplus_adfr_is_supported()`), declared in `oplus_adfr.h`.
- Relaxed the PPS block condition to
  `ddic_scaler_need_wait_te || (DMS && oplus_adfr_panel_is_supported(panel))`.
- Added a DMS-branch call **before** `dsi_panel_switch()`:
  `if (!adfr_pre_switch_sent && oplus_adfr_panel_is_supported(panel))` →
  `oplus_adfr_pre_switch_send()` → `oplus_wait_for_vsync()`.
  A local `adfr_pre_switch_sent` prevents a double send on non-FPS DMS switches.
- `oplus_adfr_pre_switch_send()` now logs at INFO:
  - `refresh_rate:%u, sync te before pre-switch` (for 60/90),
  - `send pre-switch command, refresh_rate:%u, h_skew:%u`.

`oplus_need_to_sync_te(panel)` is inside the `refresh_rate == 60 || 90` branch and now executes for the 60 Hz switch because the pre-switch call happens while `panel->cur_mode` is the new 60 Hz mode (the boot-37 log already showed `refresh_rate:60` in the adjacent `fakeframe_status_update`). The INFO log makes that visible on-device.

### Expected command order after boot-38

The code path now emits, per switch:

**120 → 60**

1. `qcom,mdss-dsi-post-mode-switch-on-command`
2. `[ADFR] refresh_rate:60, sync te before pre-switch`
3. `[ADFR] send pre-switch command, refresh_rate:60, h_skew:1`
4. **`qcom,mdss-dsi-adfr-pre-switch-command`** (the actual DSI command)
5. `oplus_wait_for_vsync`
6. `[ADFR] fakeframe_status_update` (flag only; fakeframe 0 at 60)
7. `oplus_adfr_timing_mux_vsync_switch` (no-op, see TE audit)
8. `qcom,mdss-dsi-timing-switch-command`
9. `qcom,mdss-dsi-post-panel-on-command`

**60 → 120**

1. `qcom,mdss-dsi-post-mode-switch-on-command`
2. `[ADFR] send pre-switch command, refresh_rate:120, h_skew:0` (no sync-TE branch)
3. **`qcom,mdss-dsi-adfr-pre-switch-command`**
4. `oplus_wait_for_vsync`
5. `[ADFR] fakeframe_status_update` (fakeframe 1 at 120)
6. mux switch no-op
7. `qcom,mdss-dsi-timing-switch-command`
8. `qcom,mdss-dsi-adfr-fakeframe-command` (when fakeframe is on)
9. `qcom,mdss-dsi-post-panel-on-command`

The requirement is that the `dsi_cmd: qcom,mdss-dsi-adfr-pre-switch-command` line appears **between** `post-mode-switch-on-command` and `timing-switch-command` on the device.

## TE mux audit (not changed)

`oplus,adfr-config = <0x07>` = GLOBAL(bit0) + FAKEFRAME(bit1) + VSYNC_SWITCH(bit2), with bit3 = 0. Bit3 selects the mux-vs-us-TE mode; 0 means **TE-source mode**. Therefore:

- `oplus_adfr_timing_mux_vsync_switch()` returns early at `get_vsync_switch_mode() != OPLUS_ADFR_MUX_VSYNC_SWITCH`. It does **not** read `qcom,vsync-switch-gpio` (that property is not referenced by this driver generation) and does **not** toggle a mux GPIO. `oplus,adfr-mux-vsync-switch-gpio` is also absent.
- `oplus_adfr_timing_te_source_vsync_switch()` sees `h_skew = 0` at 120 and `h_skew = 1` at 60. Both are below `OPLUS_ADFR` (2)/`OPLUS_MFR` (3), so it selects `TP` (TE0); `sde_enc->te_source` starts at 0, so it does not change. Both refresh rates converge on the same TE (TP/TE0).
- The active fix is therefore the **pre-switch command before the timing switch**, with both rates on the same TE. This is also the fallback requested in the review: pre-switch + h_skew convergence to one TE, without DT changes.
- If the pre-switch fix still leaves a garble, the next step is a separate code/DT follow-up (map the per-timing `qcom,mdss-dsi-panel-vsync-source`, or enable mux mode and provide `oplus,adfr-mux-vsync-switch-gpio`); not done here.

## Module ABI and build

Built with `./build-module.sh` from:

- `adfr-oplus-fix/work/ref-baseline` (E5AT + E5BH + cont-splash 0001–0003),
- `adfr-oplus-fix/patches/0004` + `0005`,
- local `patches/0006-brightness-fallback.patch`,
- local `patches/0007-adfr-pre-switch-dms.patch`.

Compile: **0 errors, 0 warnings** (`build.log`). Module verification (`work/module-verify.json`, 15/15 gates):

| Check | Result |
|---|---|
| vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` — same as boot-37 |
| depends | `qcom_iommu_util,mem_buf_dev,pinctrl-msm,qcom-scm,device_info,boot_mode` — same |
| exports | 105 / 105 names — same |
| export `__crc_*` | all 105 identical to boot-37 |
| imported symbol set | 629 undefined — same |
| `__versions` | 630 CRCs — identical to boot-37 |
| unresolved symbols | **0** |
| CRC mismatches | **0** |
| debug sections | none |
| `__cfi_check` | present |
| brightness fallback strings | present |
| DMS pre-switch strings | present |

The boot-37 reference module is kept at `work/boot37-msm_drm-reference.ko` (`0b0c6de8…`) for the ABI comparison.

## Offline image validation (31/31 gates PASS)

Machine-readable: `validation.json`; human log: `offline-validation.log`; independent cross-check: `work/independent-verify.log`.

| Gate group | Evidence |
|---|---|
| Base/candidate identity | boot-37 `9d3af405…` / 91,033,600 B; candidate `a70f2246…` / 5,901,832 B |
| Kernel/DTB/cmdline/bootconfig | byte-identical readback; footer checksum valid; only ramdisk-size bytes changed |
| CPIO minimality | 175 entries, same names/order; exactly `msm_drm.ko` payload changed; 174 other records byte-identical; metadata preserved |
| Load order inheritance | `modules.load` byte-identical to boot-37: boot_mode line 76 < msm_drm line 77; all 11 msm_drm deps earlier |
| modules.dep | byte-identical to boot-37; `device_info.ko` + `boot_mode.ko` present; `boot_mode.ko:` line unchanged |
| Module ABI | packaged module SHA = candidate; vermagic/depends; both imports and provider exports; CRC equality |
| Capacity | 91,029,504 B < 100,663,296 B; headroom 9,633,792 B |
| Rollback | boot-37 `9d3af405…`, 91,033,600 B, untouched |

### Boot SHA readback plan (after a separate flash step, not done here)

Image is 91,029,504 B = **22,224 × 4096** pages. On a booted device with root:

```sh
adb shell "su -c 'dd if=/dev/block/by-name/boot bs=4096 count=22224 2>/dev/null | sha256sum'"
# expected: b64e0cb0cd57cf11365d00ba548867a20bc55597780644ac86f0791464ebfb38  -
```

## On-device validation after flashing boot-38

1. **Boot animation brightness**: should no longer start at maximum; expected initial `props.brightness` = 400/4095. Check with
   `adb shell 'dmesg | grep -E "brightness_(normal_max|default)_level"'` (expected 2047 and 400) and
   `adb shell 'cat /sys/class/backlight/panel0-backlight/{max_brightness,brightness}'` (expected max 4095, initial brightness 400). Android Settings brightness still overrides it.
2. **Module load first**: `lsmod | grep -E "^(msm_drm|boot_mode|device_info) "` and
   `dmesg | grep -iE "msm_drm|unknown symbol|get_boot_mode"`. If `msm_drm` is absent, there is no display; roll back to boot-37.
3. **Pre-switch check**:
   `adb shell 'dmesg | grep -iE "ADFR|pre-switch|timing-switch|vsync"'`
   Expected per 60/120 switch:
   `post-mode-switch-on-command` → `ADFR DMS pre-switch` →
   `[ADFR] ... sync te before pre-switch` (60 only) →
   `dsi_cmd: qcom,mdss-dsi-adfr-pre-switch-command` →
   `dsi_cmd: qcom,mdss-dsi-timing-switch-command` →
   `post-panel-on-command`.
   If the pre-switch line is still missing, capture the full filtered log; that is a blocker to report back.
4. **Garble test**: Gallery GIF playback to switch `modeId 13` (`timing@oplus_fhd_60`, OA/TE0) ↔ `modeId 0` (`timing@sdc_fhd_120`, SDC/TE1). If it still garbles, provide the full
   `dmesg | grep -iE "ADFR|pre-switch|timing-switch|vsync"` output.
5. **Rollback**: boot-37 image `boot-integrated-37-adfr.img`, SHA `9d3af405…`, 91,033,600 B. Do not overwrite it.

## Residual risks

- Not device-tested; the pre-switch command order is verified statically, not observed on hardware.
- `modules.dep` is inherited from boot-37's minimal one-line edit; it is not a full depmod snapshot. The boot-38 depmod gate independently confirms both providers are detected.
- The ADFR TE mux is still not switched: config 0x07 selects TE-source mode, `h_skew` 0/1 selects TP, and `qcom,vsync-switch-gpio` is not consumed. The pre-switch change is intended to make both rates converge on the same TE; if the panel still garbles, the follow-up is a separate TE/timing-source mapping change.
- `brightness_normal_max_level` also changes 4095 → 2047 (qcom `0x7ff`); `brightness_max_level` remains 4095 and Android settings can still use the full range.
- No DT/DTBO/kernel/vendor or shared build-tree changes; boot-37 and earlier image directories were not modified. boot-37 was re-hashed after packing.

## Files

- [boot-integrated-38-brightness.img](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot38-brightness/boot-integrated-38-brightness.img)
- [validation.json](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot38-brightness/validation.json)
- [offline-validation.log](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot38-brightness/offline-validation.log)
- [pack-boot38-brightness.py](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot38-brightness/pack-boot38-brightness.py)
- [build-module.sh](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot38-brightness/build-module.sh)
- [verify-module.py](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot38-brightness/verify-module.py)
- [work/module-verify.json](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot38-brightness/work/module-verify.json)
- [patches/0006-brightness-fallback.patch](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot38-brightness/patches/0006-brightness-fallback.patch)
- [patches/0007-adfr-pre-switch-dms.patch](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot38-brightness/patches/0007-adfr-pre-switch-dms.patch)
- [work/independent-verify.log](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot38-brightness/work/independent-verify.log)
- [modules.load.diff](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot38-brightness/modules.load.diff) — no change vs boot-37
- [modules.dep.diff](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot38-brightness/modules.dep.diff) — no change vs boot-37
