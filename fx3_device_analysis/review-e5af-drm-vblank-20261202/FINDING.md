# E5af result: SETCRTC + GETCRTC ok, no vblank, pclk RCG WARN, helper ends ~40 s

Run `e4f-e5af-run-20261202T051302Z`, image
`9736e0cb87989d88dc46162461d3e7fc16b1c4b9ffd2f17a1bd35463aa48549c`.
5.15 ADB came up, Android booted far enough for `init` services, and the
phone returned to stock #155 cleanly (boot_id 381e1e04).  No SMMU fault,
GEM WARN, component block or Oops.  pstore empty.

## What worked (3.6-3.8 s)

```
card_ready a=18 b=5
open_ok path=/card0
set_master_ok
display_ready=1 waited_ms=0
connector id=32 status=1 modes=14 encoder=31
encoder crtc=126 possible=0x3f
dumb handle=1 pitch=4352 size=10498048
addfb_ok fb=42
setcrtc_before conn=32 crtc=126 fb=42 1080x2412@120
setcrtc_ok conn=32 crtc=126 fb=42
post getcrtc fb=42 mode_valid=1 1080x2412
```

The early (pre-switch_root) SETCRTC is stable; the E5ad abort was only
the debugfs mount.  No debugfs is mounted in E5af.

## vblank: all 10 probes timed out

`DRM_IOCTL_WAIT_VBLANK` (`_DRM_VBLANK_RELATIVE`, crtc index from the
CRTC id list, 2 s alarm) logged:

```
vblank_fail i=0 errno=4 alarm=1   (7.8 s)
vblank_fail i=1 ...               (11.8 s)
...
vblank_fail i=8 ...               (39.8 s)
```

i=9 (~43.8 s) and `hold_end`/`commit_done` are absent.  errno=4 is
EINTR from our alarm, i.e. no vblank within 2 s each time.  The panel
modes are command-mode (`1080x2412x120cmd`, `1440x3216x120cmd`), so
DPU vblank may be TE-driven; TE/IRQ may not be enabled by a bare
SETCRTC, or the DSI link/pixel clock may not be running.  Scanout is
therefore **not proven**, even though GETCRTC holds fb=42.

## pclk0 RCG warning at 8.68 s

```
Workqueue: events sde_connector_check_status_work [msm_drm]
disp_cc_mdss_pclk0_clk_src: rcg didn't update its configuration after 500 us.
WARNING ... clk-rcg2.c:151 update_config
 clk_pixel_set_rate <- clk_change_rate <- clk_set_rate
 dsi_link_hs_clk_start <- dsi_clk_update_link_clk_state
 dsi_recheck_clk_state <- dsi_clk_req_state <- dsi_display_clk_ctrl
 dsi_display_check_status <- sde_connector_check_status_work
```

This is the periodic ESD/status check toggling the DSI link clock after
our modeset; the pclk0 RCG never reports the new config.  It is a WARN,
not fatal, but suggests the DSI clock state is inconsistent in cmd mode
after the bare SETCRTC.

## Helper ends at ~40 s (second occurrence)

E5ac's helper (25 s sleep after a 24 s SETCRTC) vanished at ~40 s.
E5af's helper (10 x 4 s vblank probes from 3.8 s) logged through i=8 at
39.8 s and never logged i=9 at ~43.8 s.  Both stop at the same ~40 s
wall time, independent of what the helper is doing, so this looks like
an external SIGKILL or a 40 s boot-stage action, not a helper bug.
`setsid()` + SIGTERM/SIGINT/SIGHUP ignore were active in E5af, so the
signal is likely SIGKILL (or the i=9 ioctl is stuck uninterruptibly;
the `ps` grep in this run matched nothing, so liveness is unconfirmed).
`init` was repeatedly SIGKILLing `flags_health_check`, `hans`,
`feature_enabler_client`, `fps_hal` service groups in the same window.

## Open questions for the next owner

1. Is the panel physically showing the bars?  No camera/photo evidence.
   Command-mode panels latch frames on TE; a bare SETCRTC + commit may
   program MDP without the DSI link ever transmitting.
2. Why does `WAIT_VBLANK` never fire?  Is vblank enabled for this CRTC,
   is TE configured (GPIO/IRQ), and is the DSI pixel clock actually
   running after `dsi_link_hs_clk_start`?
3. Why does `disp_cc_mdss_pclk0_clk_src` fail to update in the status
   worker, and does that block scanout?
4. What kills the helper at ~40 s, and can the test avoid it (run the
   hold before 40 s, or find the killer)?
5. What is the correct scanout proof for a cmd-mode DSC panel without
   the Android composer: DPU frame/vblank counters, DSI TE, panel
   self-refresh state, or a second visually distinct frame?

## Constraints

One reviewed boot per image; no flash/erase/EDL; writes only in the
reserve5 tail; stock 4.19 #155 is the recovery path; do not modify
`/system`; do not mount anything before Android first-stage switch_root
(SwitchRoot moves every old-root mount and aborts on EROFS).
