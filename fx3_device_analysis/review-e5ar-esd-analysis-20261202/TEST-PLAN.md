# E5ar one-boot test plan

This boot uses the image produced from [SOLUTION.md](SOLUTION.md). It is
E5aq plus the helper backlight/DISPLAY_ON change. Fill in the image
SHA-256 from the build's `SHA256SUMS` before running, and check it.

## Hard limits

- One temporary `fastboot boot`. No flash, slot, vbmeta, verity, userdata
  or bootloader change. Keep `STOP_ALL_TESTS` and the
  `DEVICE_AUTHORIZATION.md` gates.
- An operator is present with the force-reset gesture (Power held about
  10–15 s).
- **Video is mandatory this time.** Point a phone or camera at the whole
  panel, with a visible clock or the host stopwatch in frame. Start
  recording before `fastboot boot`.
- **34 s** candidate capture and **90 s** stock-recovery deadline, both
  measured from boot invocation. If either is missed, force-reset and
  record the recovery as forced.

## Procedure

The procedure is identical to
`review-e5aq-devin-build-20261202/TEST-PLAN.md`, with these substitutions:

- Use `R=$PWD/review-e5ar-<owner>-build-20261202`,
  `image=$R/E5ar-display-on.img`, and
  `out=$PWD/e4f-e5ar-run-$(date -u +%Y%m%dT%H%M%SZ)`.
- Pre-boot: identity, the reserve5 image (67,108,864 B) and pstore, all
  hashed. Never overwrite an earlier capture.
- Add these to the live poll command:
  `cat /sys/class/backlight/panel0-backlight/{brightness,actual_brightness,bl_power} 2>&1`.
- Fault regex: the E5aq list plus `mismatch: 0x` and
  `esd check failed report PANEL_DEAD`. Keep `Internal error: Oops`,
  `vco_7nm_prepare+`, underflow, `-110` and `kickoff timed out`.
- Quiet-window exit 0 requires all of: uptime ≥ 20 s,
  `delayed_status conn=32 rc=[1-9]`, and
  `clock_count phase=after_esd_window`.
- Recovery: at most one bounded `adb reboot`, then the force-reset if
  needed. Confirm #155, a new boot_id, the same slot and
  `sys.boot_completed=1` within 90 s. Then capture the post reserve5 and
  pstore and parse them.

## Expected markers

| Stage | Required |
|---|---|
| Unchanged from E5aq | `intf_te_fallback` 1/2. `boot_ctl id=1 … route=0x2` then `boot_ctl_stopped`. `boot_pll_on=1 phy_ver=3` then `boot_link_dropped rc=0 pll_on=0`. `cold_takeover_ready`, guard `ok=1`. `cold_target 1080x2412x120cmd`. `link_request … wire_bpp=24 per_lane=825600000`. `panel_reset steps=3`. `stream_first … slice_bytes=540 pkt=1`. `pps_first rc=0 … slices_per_packet=2`. `cold_dsi_enable rc=0`. `setcrtc_result rc=0`. `post_commit_crtc … valid=1 match=1`. |
| **New** | `backlight_on level=400 write_errno=0 bl_power=0 … brightness=400 … actual=<nonzero>`, logged right after `post_commit_crtc` (about 3.2 s). |
| **New** | No `failed to send qcom,mdss-dsi-post-on-backlight` (`LCD_ERR`) and no `dsi_display_set_backlight` error. |
| Idle | `clock_count phase=idle`. With ESD passing, the clocks should be released (prepare=0) or briefly held; this is informational. |
| **ESD (about 8.2 s)** | **No `mismatch: 0x..`**, `delayed_status conn=32 rc=1`, no PANEL_DEAD. |
| After ESD | `clock_count phase=after_esd_window`, `master_release_begin/end` at 12 s, `worker_idle`. A second `delayed_status` will not print because it is `pr_info_once`. Confirm there is no PANEL_DEAD through 34 s. |
| Health | No Oops or panic, no `fifo_first`, no underflow, no `-110`, no RCG/PLL message through 34 s. |

## Optical criteria (from the video)

- **3.0–3.2 s:** a brief disturbance at panel reset or sleep-out is
  allowed. Record its time and the region it covers.
- **About 3.2 s, at `backlight_on`:** the panel must turn on and show the
  full 1080x2412 vertical colour-bar frame A, edge to edge, at moderate
  brightness (400/4095).
- **Through 34 s:** the frame stays stable, including across the ESD check
  at about 8.2 s and the master release at 12 s. Any of the following is a
  stop condition: blanking, a band or tear, a half-width image (about
  540 px points to one LM/DSC half), wrong colours, flicker, or a
  brightness step at the ESD time.
- Record a frame grab of the first full image and of the image at about
  20 s.

## Pass, fail and stop

**Pass:** all the markers above, the ESD check passes (`rc=1`, no
mismatch), full-panel bars that stay stable to 34 s on video, and stock
recovery within 90 s without a forced reset.

**Stop, and do not repeat the image,** on any of these:

- an Oops or panic;
- PANEL_DEAD;
- `mismatch: 0x..` with a value other than 0x99. Log the byte. 0x99 with
  `write_errno=0` means the helper path ran but DISPLAY_ON did not take
  effect; that sends us to the kernel fallback in SOLUTION.md;
- `backlight_on write_errno≠0`;
- underflow or `-110`;
- an optical failure;
- a missed deadline or a forced reset.

Localisation:

| Observation | Meaning |
|---|---|
| `write_errno=0`, image visible, ESD passes | Root cause confirmed and fixed. Next comes the multi-frame / compositor work. |
| `write_errno=0`, panel still dark, `mismatch: 0x99` | 0x29 was not sent. Check `need_power_on_backlight` / apollo deferral, then go to the kernel fallback. |
| `write_errno=0`, image visible, `mismatch` with another value | DISPLAY_ON works, but another status bit differs from 0x9f. Decode the byte before changing anything. |
| `write_errno=ENOENT` | The backlight device is not registered or the name differs. List `/sys/class/backlight` in the live poll. |
