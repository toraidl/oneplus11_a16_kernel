# E5at run: full-panel display bring-up success

Run `e4f-e5at-run-20261202T123503Z`, image
`61e5d6b24ea5f565f7b6a54b573bdc9b21693d3f22281df286ac7f6ff3d50a75`,
temporary `fastboot boot` through the OnePlus 8T OTG host.

Optical evidence: `optical-20261202T123503Z.jpg` (full-panel colour
bars, no left band, no black half).

## Timeline

```
3.108 s  boot_ctl id=1 top=0x20000 route=0x2 start=0 wb=0 cwb=0
3.108 s  boot_ctl_stopped id=1
3.108 s  boot_pll_on=1 phy_ver=3 -> boot_link_dropped rc=0 pll_on=0
3.108 s  cold_takeover_ready
3.143 s  guard enable=0 panic=0 ok=1; cold_initial fb=0 valid=0
3.224 s  link_request 1080x2412@120, 4 lanes, 825.6 MHz/lane
3.225 s  panel_reset steps=3
3.225 s  stream_first dsc=1 slice_bytes=540 pkt=1
3.356 s  pps_first rc=0
3.356 s  cold_post_on rc=0 dcs=0x29 lp=1
3.356 s  cold_dsi_enable rc=0
3.359 s  setcrtc_result rc=0; post_commit valid=1 match=1
3.359 s  backlight_wait start timeout_ms=6000
8.434 s  cold_esd_read cmd=0x0a value=0x9f
8.435 s  delayed_status conn=32 rc=1
9.344 s  backlight_wait ready=0 waited_ms=6000 errno=2
12.000 s master_release_begin/end; worker_idle
17.1 s   helper heartbeat still alive
38 s     runner bounded adb reboot; stock returned 11174d70
```

No mismatch, PANEL_DEAD, FIFO underflow, vblank -110, RCG/PLL warning
or Oops. The panel read 0x9f at the first ESD check and the frame was
visible across the whole panel.

## What fixed it

The E5ap-E5as build has `OPLUS_FEATURE_DISPLAY` undefined, so the
`qcom,mdss-dsi-post-on-backlight` set is never parsed and no path sent
DISPLAY_ON (0x29). The SDC on-command only sends 0x11/0x35/0x53/0x55.
E5at's kernel cold-enable path sends LP DCS 0x29 directly
(`mipi_dsi_dcs_set_display_on`) after PPS and the command engine, and
logs the actual 0x0A byte. This is the missing step; the panel then
reports 0x9f and the frame is displayed.

The helper's 6000 ms backlight wait still timed out (the class node
appears later than 9.3 s), but the panel was already bright from its
default/bootloader brightness and the frame was fully visible.  The
helper brightness write is not required for the picture; it remains a
test-path detail for production cleanup.

## Next

Display bring-up is achieved.  Cleanup/production work:

- Keep the real fixes: mdss-pll cached-rate restore, sde_dbg reglog
  clear, PHY v4.1 acceptance, Kona TE wiring, cold takeover and the
  cold DISPLAY_ON step.
- Replace/remove test scaffolding: fx3-drm-test, early ADB, reserve5
  logger, FX3SEL markers, debugfs guard, `fx3_cold_takeover=1` opt-in.
- Decide the production location for 0x29: the kernel cold-enable path
  is proven; the panel DT on-command or the generic post-enable hook is
  the cleaner long-term expression.
- Let Android HWC/SurfaceFlinger own the normal modeset and brightness;
  verify a normal Android boot without the helper.
- Resolve the late backlight class node / brightness policy separately.
