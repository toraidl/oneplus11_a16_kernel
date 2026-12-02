# E5as run: 4.5 s wait ended just before the backlight node appeared

Run `e4f-e5as-run-20261202T120116Z`, image
`e63dafa425fb46e6a7809b85448f52549e3a926d2fe631896d9b5da4f62ce41e`,
temporary `fastboot boot` through the OnePlus 8T OTG host.

## Timeline

```
12:01:18  stock 4.19 #155, boot_id 6fed273e; untouched reserve5 archived
12:01:39  fastboot serial 7f95dee9
12:01:43  fastboot boot rc=0
12:01:54  5.15 ADB up at T+15 s
12:02:14  capture window ends; no fault regex hit
12:02:18  bounded adb reboot ack=1 at T+39 s
12:02:49  stock returned boot_id 97bd8d90
12:02:59  post reserve5 5b1ba115...
```

The operator saw a black screen then the reboot; the reboot was the
runner's recovery action.

## Cold takeover / frame A still succeed

```
3.094 s boot_ctl id=1 top=0x20000 route=0x2 start=0 wb=0 cwb=0
3.094 s boot_ctl_stopped id=1
3.094 s boot_pll_on=1 phy_ver=3 -> boot_link_dropped rc=0 pll_on=0
3.094 s cold_takeover_ready
3.141 s guard enable=0 panic=0 ok=1; cold_initial fb=0 valid=0
3.345 s pps_first rc=0; cold_dsi_enable rc=0
3.345 s setcrtc_result rc=0; post_commit match=1
3.327 s backlight_wait start path=/sys/class/backlight/panel0-backlight/brightness
          timeout_ms=4500 poll_ms=100
5.414 s idle clock_count: all 9 DSI0 clocks prepare=0 enable=0
7.827 s backlight_wait ready=0 waited_ms=4500 errno=2
8.27 s  poll: brightness=4095, actual=0, bl_power=0 (node exists)
8.44 s  mismatch: 0x99
8.44 s  delayed_status conn=32 rc=-22
8.44 s  PANEL_DEAD conn=32 enc=31
9.8 s   after_esd_window: all 9 clocks prepare=1 enable=1
12.0 s  master_release
```

No Oops, no underflow, no vblank -110, no RCG/PLL warning.

## Race

The helper's 4500 ms wait ends at 7.827 s.  The backlight class node
appears by 8.27 s (the first poll after the wait), and the ESD check is
at 8.44 s.  So the node is roughly 0.4 s too late for the 4.5 s window,
and only ~0.2 s ahead of the ESD check.  Extending the helper wait alone
would race the ESD check and is not a reliable fix.

## Next

E5at: send DISPLAY_ON from the kernel cold-enable path instead of
waiting for the late backlight node:

- In `dsi_display_enable()`, after the command/video engine is enabled,
  if `display->fx3_cold_takeover` and the panel mode is command mode,
  call `dsi_panel_tx_cmd_set(display->panel, DSI_CMD_POST_ON_BACKLIGHT)`
  and log `FX3SEL E5AO cold_post_on rc=...`.
- Keep ESD enabled.  The panel is display-on by ~3.35 s, so the 8.44 s
  ESD check should read 0x9f.
- Extend the helper wait to 6000 ms (from E5as) so it can write the
  brightness when the node appears at ~8.2 s; the helper no longer
  needs to beat the ESD check because the kernel already sent 0x29.
- Image E5at changes msm_drm.ko and fx3-drm-test relative to E5as;
  everything else stays byte-identical.
