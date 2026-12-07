# Live garble reproduction — Gallery GIF playback forces the cross-TE mode switch

Date: 2026-12-07 19:50-19:51 CST
Device: Find X3 `PEDM00` (`7f95dee9`, Wi-Fi `192.168.144.247:5555`), boot-36
(kernel `5.15.197-o-g5f6c469e916c-dirty`, shipping `msm_drm.ko` **without** OPLUS ADFR).

## Trigger

The user opened Gallery (`com.coloros.gallery3d`) and played an animated image
(动图); the screen garbled. SurfaceFlinger/DisplayManager logs captured around the
event show the framework flipping between the two incompatible TE families:

```
19:50:52.476 OplusFeatureDMR onConfigChanged modeId=13   (timing@oplus_fhd_60, OA/TE0)
19:50:52.537 VRR handleConfigIdChange configId: 13 renderPeriod: 16666666
19:50:55.306 OplusFeatureDMR onConfigChanged modeId=0    (timing@sdc_fhd_120, SDC/TE1)
19:50:55.319 DisplayDeviceInfo modeId 1, renderFrameRate 120.00001
19:51:05.956 OplusFeatureDMR onConfigChanged modeId=13   (again OA/TE0 60 Hz)
19:51:06.007 VRR configId: 13 renderPeriod: 16666666
19:51:07.302 DisplayDeviceInfo modeId 8, renderFrameRate 60.000004
19:51:18.149 OplusFeatureDMR onConfigChanged modeId=0    (back to SDC/TE1 120 Hz)
19:51:18.204 VRR configId: 0 renderPeriod: 8333333
```

This is exactly the defect documented earlier: `timing@sdc_*` uses TE1
(`qcom,mdss-dsi-panel-vsync-source = <1>` and the GPIO-100 vsync switch), while
`timing@oplus_fhd_60` (modeId 13) is OA/TE0. The shipping 5.15 `msm_drm.ko` has no
OPLUS ADFR, so it never sends `qcom,mdss-dsi-adfr-pre-switch-command`, never toggles
the TE source and never re-syncs MDP/DSI with the DDIC -> DSC/TE desync -> garbled
panel. Frames keep presenting (the framebuffer screenshot is normal), which is why
`screencap` shows a clean image while the panel is garbage.

## State

- `settings get system peak_refresh_rate` = 120.0, `min_refresh_rate` = 120.0.
- `dumpsys SurfaceFlinger` activeMode = hwcId 0 (1080x2412 @120 Hz) after waking.
- No DSI/DRM error messages are emitted (consistent with a silent TE desync, not a
  link failure).

## Recovery

Screen off/on (or switching the refresh rate in Settings back to 120) re-syncs the
panel; a reboot always clears it.

## Fix options (unchanged)

- Plan A: DTBO collapsed to a single TE family (no 120<->60 cross-TE switch).
- Plan B: the OPLUS ADFR `msm_drm.ko` (already built and statically validated) plus
  the required DT properties and the `boot_mode.ko` load-order fix.

Both require flashing a boot (B) or dtbo (A) image, so USB/fastboot is needed.
