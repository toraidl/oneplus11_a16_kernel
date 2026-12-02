# E5ap run: cold takeover and first frame succeed; ESD re-enable hits a 5.15 mdss-pll bug

Run `e4f-e5ap-run-20261202T093708Z`, image
`22435f0a0f2c985139a37d4445a772322aa3cfcfb5d8824604d4962273038aba`.
One temporary `fastboot boot`; no flash; forced recovery.

## Timeline

```
09:37:14  reserve5 tail cleared; pre image 6a0951e2...
09:37:28  fastboot serial 7f95dee9
09:37:32  fastboot boot rc=0
09:37:42  5.15 ADB up at 14 s
09:37:56  ADB shell timeout x2 (device unresponsive after ~17 s)
09:38:58  stock not back within 90 s; operator forced reset
           stock recovered: 4.19.325-perf+, boot_id d6b0a17d...
```

Post reserve5 `71271b21...`, parsed 5,383 records, 0 lost, 238 blocks.

## Cold takeover: every old blocker passed

```
2.850 s  FX3SEL E5AO intf_te_fallback intf=1 off=0x6e800
2.850 s  FX3SEL E5AO intf_te_fallback intf=2 off=0x6e900
2.951 s  FX3SEL E5AO boot_ctl id=1 top=0x20000 route=0x2 start=0x0 wb=0x0 cwb=0x0
2.951 s  FX3SEL E5AO boot_ctl_stopped id=1
2.951 s  FX3SEL E5AO boot_pll_on=1 phy_ver=3
2.951 s  FX3SEL E5AO boot_link_dropped rc=0 pll_on=0
2.951 s  FX3SEL E5AO cold_takeover_ready
2.991 s  helper guard_debugfs enable=0 panic=0 ok=1
2.993 s  cold_initial conn=32 enc=31 crtc=126 fb=0 valid=0
2.993 s  clock_count before_a: all 9 DSI0 clocks prepare=0 enable=0
3.028 s  buffer frame=A fb=43 pattern=vertical; setcrtc_begin
3.072 s  link_request h=1080 v=2412 fps=120 lanes=4 wire_bpp=24
          per_lane=825600000 byte=103200000 byte_intf=51600000 pix=137600000
3.071 s  panel_reset steps=3
3.073 s  stream_first ... dsc=1 slice_bytes=540 pkt=1
3.204 s  pps_first rc=0 pic=1080x2412 slice=540x36 bpc=10 bpp_x16=128
          chunk=540 slices_per_packet=2
3.204 s  cold_dsi_enable rc=0
3.207 s  setcrtc_result frame=A rc=0; post_commit_crtc fb=43 valid=1 match=1
5.414 s  clock_count idle: all 9 clocks prepare=0 enable=0
```

No FIFO underflow, no `vblank ... ret:-110`, no PANEL_DEAD, no RCG/PLL
warning, no `missing tearcheck ops`.  The INTF_TEAR fallback and 7-clock
release worked.

## New fault at 8.171 s

```
Workqueue: events sde_connector_check_status_work... [msm_drm]
CPU: 4 PID: 146 Comm: kworker/4:4
pc : vco_7nm_prepare+0x58/0x37c [mdss_pll]
lr : vco_7nm_prepare+0x4c/0x37c [mdss_pll]
Call trace: vco_7nm_prepare <- clk_core_prepare (x5)
Unable to handle kernel NULL pointer dereference at 0000000000000008
ESR 0x96000005, FSC level 1 translation fault
```

Disassembly maps `+0x58` to `ldr x8, [x8, #8]` where `x8` came from
`[hw, #16]`, i.e. `hw->init->ops`.  Kernel 5.15's CCF sets
`hw->init = NULL` after registration (`drivers/clk/clk.c:4066`).
`vco_7nm_prepare()` (`mdss-pll/dsi_pll_7nm.c:1585`) still calls
`hw->init->ops->set_rate(...)` in the cached-rate branch.

Why now: E5ap really unprepares the inherited PLL (`boot_link_dropped
pll_on=0`), the first idle unprepare caches `vco_cached_rate`, and the
8.17 s ESD status worker is the first re-prepare.  In E5am/E5an the PLL
never dropped, so the prepare was a no-op.  This is a vendor
mdss-pll/5.15 compatibility bug exposed by a correct cold takeover.

## Optical result

Not captured; the operator did not see the panel during the 3.2–8.2 s
window.  The first frame committed with `valid=1 match=1`, but no visual
pass/fail is claimed.

## Next

E5aq: replace only `mdss-pll.ko` in the E5ap image with a build whose
cached-rate restore calls `vco_7nm_set_rate()` directly.  Then one
temporary boot with the operator watching/photographing the full 34 s
window.  No flash; stock backup `edc59e6a...` unchanged.
