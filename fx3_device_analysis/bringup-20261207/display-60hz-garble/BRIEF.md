# 60 Hz switch garbles the panel for ~10 s (ADFR `msm_drm`, Find X3 / S6E3HC3)

## Role

You are a senior Qualcomm DSI/panel engineer. Reproduce and root-cause the 60 Hz
mode-switch corruption on a live Find X3, then deliver a concrete fix (driver
patch and/or DT change) with evidence. The device is online and rooted; you may
use adb and may flash the `boot` partition with `dd` (procedure below).

## Symptom (operator-reported, confirmed by coordinator)

- Manual refresh-rate switch 120 -> 60 or 60 -> 120 makes the panel show garbage
  for **10+ seconds**, then it re-syncs by itself.
- Both directions, every time. Same on boot-37 and boot-38 (both carry the ADFR
  `msm_drm.ko`); boot-36 (no ADFR) also garbled, permanently until switched back.
- Daily 120 Hz operation is fine; the corruption only happens across the switch.

## Device / current state

- `adb -s 192.168.144.247:5555` (Wi-Fi), `su` works, SELinux Enforcing.
- boot-38 `msm_drm.ko` (`a70f2246…`) is flashed and running; `boot` partition is
  physical (`/dev/block/by-name/boot -> sde11`, 100,663,296 B, **single slot**).
- Backups already on device in `/data/local/tmp/fx3/`: `boot36-rollback.img`,
  `boot37-backup.img` (boot-37), plus `boot38.img` and `vendor-modem.img`.
- Reproduce with:
  ```
  adb shell su -c 'settings put system peak_refresh_rate 60'
  adb shell su -c 'settings put system min_refresh_rate 60'
  ```
  and revert with 120. `dumpsys SurfaceFlinger | grep activeMode` shows the mode.

## What is already measured (do not redo, build on it)

1. `bringup-20261207/display-garble-20261207/REPORT.md` — on boot-36 the framework
   flipped between `modeId 13` (`timing@oplus_fhd_60`, OA/TE0) and `modeId 0`
   (`timing@sdc_fhd_120`, SDC/TE1) while Gallery played a GIF; fleet-wide 120<->60
   switch reproduces it.
2. `bringup-20261207/boot37-adfr/live-switch-60-adfr2.txt` — before boot-38 the
   `qcom,mdss-dsi-adfr-pre-switch-command` was **never sent** (call gated by
   `display->panel->oplus_priv.ddic_scaler_need_wait_te`, DT property absent).
3. `bringup-20261207/boot38-brightness/live-switch-60.txt` and
   `live-switch-60-timing.txt` — after the boot-38 patch the sequence is:
   ```
   post-mode-switch-on-command
   dsi_display_enable: ADFR DMS pre-switch, dsi_mode_flags = 72
   oplus_adfr_pre_switch_send: refresh_rate:60, sync te before pre-switch
   oplus_adfr_pre_switch_send: send pre-switch command, refresh_rate:60, h_skew:1
   dsi_cmd: qcom,mdss-dsi-adfr-pre-switch-command
   dsi_cmd: qcom,mdss-dsi-timing-switch-command
   dsi_cmd: qcom,mdss-dsi-post-panel-on-command
   ```
   (all within ~13 ms) — yet the panel still garbles for 10+ s.
4. Panel timing facts read from the runtime DT (panel
   `qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07`):
   - `timing@sdc_fhd_120` and `timing@sdc_fhd_60` both have
     `qcom,mdss-dsi-panel-vsync-source = <1>` (TE1);
   - DSC params identical (slice-height 36, slice-width 28, bpp 8, per-pkt 2);
   - `dsi_display_set_mode` at 60 Hz: same `clk_rate=825600000`,
     `h_skew=1`, porches change (`v_back 8 -> 12`, `v_front 2 -> 8`,
     `v_sync_width 2 -> 8`, `h_sync_width 2 -> 8`);
   - `timing@oplus_fhd_60` has no vsync-source property (TE0 family).
5. `activeMode` stays at 60 Hz for the whole ~10 s (it does not auto-revert);
   no ESD/panic log appears; the panel self-heals on its own.

## Driver/build sources

- ADFR build tree (working copy with the boot-38 patches applied):
  `bringup-20261207/boot38-brightness/work/build-source/display-drivers` (or the
  equivalent under `adfr-oplus-fix/`); build script:
  `bringup-20261207/boot38-brightness/build-module.sh`.
- Key files: `msm/dsi/dsi_display.c` (`dsi_display_enable` DMS path),
  `msm/dsi/dsi_panel.c` (timing/pps parsing, `dsi_panel_switch`,
  `dsi_panel_update_pps`, `dsi_panel_post_switch`), `oplus/oplus_adfr.c`
  (`oplus_adfr_pre_switch_send`, `oplus_adfr_timing_te_source_vsync_switch`,
  `oplus_adfr_timing_mux_vsync_switch`, `oplus_need_to_sync_te`).
- Stock 4.19 reference trees in the repo: `oneplus-8-mainline/`,
  `lineage_sm8250_sparse/`, `oneplus11_a16/` (5.15).
- Offline module ABI rules: exact vermagic
  `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`,
  0 unresolved, 0 CRC mismatch against
  `bringup-20261207/all-exports.symvers`.

## Tasks

1. Reproduce on the device and capture the full transition: `dmesg` (all lines,
   not filtered), `logcat -b all` around the switch, `/sys/kernel/oplus_display/*`
   (esd_status, panel, test_te, mux_vsync_switch, …), SurfaceFlinger/DRM state,
   and `sde_evtlog` if available. Compare against a working 120-only state.
2. Determine why the panel needs ~10 s to recover: which command/state is missing
   or wrong between `timing-switch-command` and the DDIC's resync (TE vsync
   source, DMS_FPS porch handling, `post-mode-switch-on` ordering, DSC PPS,
   panel sleep/blank, ESD re-init, fakeframe/OSYNC). Use source diff against the
   stock 4.19 driver to name the exact difference.
3. Propose and (if justified) build a candidate fix: driver patch and/or a
   DT-overlay-equivalent in the boot DTB (panel node property) — **do not touch
   the `dtbo` partition**. Acceptable directions include: keep both refresh rates
   on one TE family and resync the DDIC on switch; blank the panel for the
   switch window; resend PPS/post-on in the DMS_FPS path; or restrict the exposed
   mode list (last resort, operator wants 60 Hz if feasible).
4. Flash `boot` with `dd` only, following this exact procedure (single slot):
   ```
   adb push <new-boot.img> /data/local/tmp/fx3/boot39-test.img
   # on device, as root:
   dd if=/dev/block/by-name/boot of=/data/local/tmp/fx3/boot38-backup.img bs=4096 count=22224 conv=fsync
   dd if=/data/local/tmp/fx3/boot39-test.img of=/dev/block/by-name/boot bs=4096 conv=fsync
   # read back the image length and compare sha256 before rebooting
   adb reboot
   ```
   Never write `vendor`, `dtbo`, or `super`. Never touch `boot33`–`boot38`
   directories.
5. You cannot see the screen: after each flash, ask the coordinator/user to
   confirm visually, and provide the log-based checks that should accompany it.

## Hard rules

- One reviewed run per image; keep every earlier image and backup byte-identical;
  preserve first-run logs under
  `fx3_device_analysis/bringup-20261207/display-60hz-garble/`.
- Stop at the first anomaly (no boot, no adb, oops, SMMU fault). A failed boot can
  always be rolled back with `boot38-backup.img` via the same dd path as long as
  adb is reachable; if adb is not reachable, stop and report for a manual
  power-cycle (never loop).
- No `git` writes, no flashing of other partitions, no vendor/DT/DTBO edits.
- Do not exceed ~4 boot flashes in total; if the hypothesis is not converging,
  stop and report the evidence plus the ranked causes.

## Deliverables

`fx3_device_analysis/bringup-20261207/display-60hz-garble/`:
`REPORT.md` (root cause with file:line, the exact 120<->60 sequence compared with
stock, the candidate fix and why it should work, flashed images with hashes,
rollback), raw logs, patches (`patches/*.patch`), boot image(s), `SHA256SUMS`.
