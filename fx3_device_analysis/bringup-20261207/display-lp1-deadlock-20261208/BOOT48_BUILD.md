# boot48 display-fix build (corrected single-variable candidate)

Date: 2026-12-08

This replaces the first, incorrect boot48 attempt. The first attempt accidentally used the boot45 full-modeset patch series (`0013`) instead of the boot46 seamless patch series (`0014`), so it would have changed two variables at once. That attempt was discarded and is not a flash candidate.

## Corrected build inputs

Base image: boot47 `boot-integrated-47-voice-hostless.img`
Base image SHA-256: `7be6bd76cff140ec40ed72905a80a644a52855c175c9cbf14f58a79e96963e9e`

Preserved from boot47:

- kernel, DTB, recovery DTBO, bootconfig and ramdisk layout
- `lib/modules/5.15/platform_dlkm.ko` = `65bce139f440a8a980a3b985b06f64e26aa9439ed80ac812dd737bafbbb8aaa6` (VoiceMMode1 hostless candidate)
- every cpio entry except `lib/modules/5.15/msm_drm.ko`

Display source sequence:

```text
adfr-oplus-fix/work/ref-baseline
+ 0004-display-oplus-adfr-config.patch
+ 0005-kona-5.15-adfr-build-and-pinctrl-fixes.patch
+ 0006-brightness-fallback.patch
+ 0007-adfr-pre-switch-dms.patch
+ 0010-dms-fps-idle-and-te1-fix.patch
+ 0012-s6e3hc3-resolution-switch-guard.patch
+ 0014-s6e3hc3-seamless-switch.patch
+ 0001-drain-sde-event-worker-outside-rc-lock.patch
+ 0002-skip-stale-sde-idle-work-during-autorefresh.patch
```

All patches applied with zero fuzz. ThinLTO/CFI module build completed successfully.

## Artifacts

Directory: `boot48-display-fix-v2/`

- image: `boot-integrated-48-display-fix.img`
- image bytes: `90,996,736`
- image SHA-256: `e8f13085dd94b32f69a37e21dde220039daa07af825b25d665f61b905c5a4ac5`
- module: `msm_drm.ko`
- module SHA-256: `731102291f17cb41196457bb4cc00c39e30881589e3ff55d66d8704a6264cbff`
- vermagic: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`

## Validation

`boot48-display-fix-v2/validation.json` passed:

- no unresolved imports
- no CRC mismatches
- imports/exports and CRCs match the embedded boot46/boot47 `msm_drm.ko` ABI
- CFI present and module stripped
- embedded base module confirmed as boot46 seamless module `a58b5da0c46b1f658c63b0e097ffe434c12e4240a1aa7c38412a671fe7a83b1e`
- `changed_ramdisk_entries` is exactly:

```json
["lib/modules/5.15/msm_drm.ko"]
```

Marker validation (`boot48-display-fix-v2/source-proof.json`):

- seamless marker present in patched DSI source and compiled module
- resolution-guard marker present in patched DSI source and compiled module
- full-modeset route marker absent from patched DSI source and compiled module
- 0001 structural source evidence present in patched `sde_encoder.c`:
  - event worker is flushed outside `rc_lock`
  - retry is performed after `event_worker_flushed = true`
- 0002 structural source evidence present in patched `sde_encoder.c`:
  - stale delayed-off work is detected through `in_delayed_off_work`
  - that path uses `_sde_encoder_rc_restart_delayed()` instead of synchronously cancelling itself

Thus boot48-v2 is single-variable relative to boot47: **only the two LP1/deadlock candidate patches in `msm_drm.ko` change**.

## Live corroborating crash capture

While rebuilding, the boot47 device hit the display/USB failure again during screen/keyguard interaction and rebooted itself. The PHOENIX/reserve5 snapshot was preserved under:

`fx3_device_analysis/bringup-20261207/display-lp1-deadlock-20261208/live-crash-20261208-1555/`

Initial read: the timeline ends while repeatedly logging `dsi_display_handle_fifo_underflow`; shortly before that it shows command-mode TX/frame-timeout recovery and panel re-on sequences. There is no `hung_task` or `panic` line in the retained tail, so this capture is corroborating evidence of display pipeline distress, not yet proof of either Sol deadlock path. It does confirm the test device is still hitting the target failure class on boot47.
