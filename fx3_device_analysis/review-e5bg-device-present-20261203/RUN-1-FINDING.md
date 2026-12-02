# E5BG run 1: 400 write works, panel black from display power/DSI

Image `cbb78c1796818f12f429a2e75ed0273d8f161b3d11c141f2c8c2995e017eea70`.
Local evidence: `device-run/` (`dmesg-early/final`, `logcat-final`,
`display-36/`).

## Helper

```
t_ms=8153   bl_pre  brightness=4095 actual=0 bl_power=0 max=4095
t_ms=24197  bl_write_enter level=400
t_ms=24197  bl_write rc=0 errno=0 level=400
t_ms=24197  bl_post brightness=400 actual=0 bl_power=0 max=4095
t_ms=52093  bl_followup brightness=400
t_ms=80143  bl_followup brightness=400
```

The 400 write succeeds and persists.  The panel is still completely black.

## Display

- `dumpsys display` `Display 0` (`1080x2412`, BootAnimation DEVICE) reports
  `state=UNKNOWN`, `committedState=UNKNOWN`.
- BootAnimation is visible/DEVICE/frame 1406; the user sees a brief flash
  at the bottom edge, then the panel is black.
- The SF screenshot is not evidence here: DEVICE-composed layers are not
  captured by the SF screenshot path.

## Conclusion / next

The black is downstream of the BootAnimation layer: HWC/display power,
DSI 0x28/0x29/0x10, or SDE/DSI scanout.  Next: targeted DSI command trace
and HWC power state at the flash→black transition, SDE/DSI wr_ptr/TE/
commit-done, DRM plane/FB, and the panel power/ELVDD path.  Keep the 400
brightness as a separate control.
