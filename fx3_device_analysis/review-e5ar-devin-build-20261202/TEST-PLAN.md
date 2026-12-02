# E5ar one-boot test plan

**Candidate:** `E5ar-helper-backlight.img`, SHA-256
`49a5d4f08dfb1da446ab71bdadfb87d85993347563fe3ad4b025c6f0d8d02f34`,
79,908,864 bytes. It is offline-validated only.

**Change from E5aq (`60541ea9…`):** the `fx3-drm-test` helper only
(`129ed89e` → `b114f43f`). After `post_commit_crtc match=1`, the helper
writes `400` to `/sys/class/backlight/panel0-backlight/brightness`. That
triggers `oplus_panel_post_on_backlight()`, which sends DCS 0x29
(DISPLAY_ON) and then the brightness. Analysis:
[../review-e5ar-esd-analysis-20261202/REPORT.md](../review-e5ar-esd-analysis-20261202/REPORT.md).

## Hard limits

- One temporary `fastboot boot`. No flash, slot, vbmeta, verity, userdata
  or bootloader change. Keep `STOP_ALL_TESTS` and the
  `DEVICE_AUTHORIZATION.md` gates.
- An operator must be present with the force-reset gesture: hold Power for
  about 10–15 s.
- **Video is mandatory.** Frame the whole panel with a visible clock or
  stopwatch. Start recording before `fastboot boot`. Without video the run
  cannot pass.
- **34 s** candidate capture and **90 s** stock-recovery deadline, both
  measured from boot invocation. If either is missed, force-reset and
  record the recovery as forced.

## Pre-boot capture

```bash
set -euo pipefail
cd /home/bruce/kernel_build/fx3_device_analysis
serial=7f95dee9
R=$PWD/review-e5ar-devin-build-20261202
out=$PWD/e4f-e5ar-run-$(date -u +%Y%m%dT%H%M%SZ)
mkdir "$out"
test "$(sha256sum "$R/E5ar-helper-backlight.img" | cut -d' ' -f1)" = \
  49a5d4f08dfb1da446ab71bdadfb87d85993347563fe3ad4b025c6f0d8d02f34
timeout -k 1s 4s adb -s "$serial" shell \
  'uname -a; getprop ro.product.model; getprop ro.product.device; getprop ro.boot.slot_suffix; getprop sys.boot_completed; cat /proc/sys/kernel/random/boot_id' \
  >"$out/identity-pre.txt"
timeout -k 1s 90s adb -s "$serial" exec-out 'su -c "cat /dev/block/by-name/oplusreserve5"' >"$out/reserve5-pre.img"
timeout -k 1s 5s adb -s "$serial" exec-out 'su -c "tar -C /sys/fs/pstore -cf - ."' >"$out/pstore-pre.tar" || true
test "$(wc -c <"$out/reserve5-pre.img")" -eq 67108864
sha256sum "$out/reserve5-pre.img" "$out/pstore-pre.tar" >"$out/pre.sha256"
timeout -k 1s 8s adb -s "$serial" reboot bootloader
timeout -k 1s 40s bash -c 'while ! fastboot devices | cut -f1 | grep -Fxq "$1"; do sleep 1; done' _ "$serial"
timeout -k 1s 3s fastboot -s "$serial" getvar current-slot >"$out/fastboot-slot.txt" 2>&1
```

## The single temporary boot (34 s capture)

Start the video first. Do not retransmit after a transfer timeout.

```bash
image=$R/E5ar-helper-backlight.img
date -u +%FT%T.%NZ >"$out/t0.txt"
timeout -k 1s 34s bash -c '
  set -u
  serial=$1 image=$2 out=$3
  timeout -k 1s 60s fastboot -s "$serial" boot "$image" >"$out/fastboot-boot.txt" 2>&1 || exit 23
  timeout -k 1s 20s adb -s "$serial" wait-for-device || exit 24
  for n in $(seq 1 16); do
    date -u +%FT%T.%NZ >"$out/host-time-$n.txt"
    timeout -k 1s 3s adb -s "$serial" shell \
      "uname -r; cat /proc/sys/kernel/random/boot_id /proc/uptime; cat /sys/class/backlight/panel0-backlight/brightness /sys/class/backlight/panel0-backlight/actual_brightness /sys/class/backlight/panel0-backlight/bl_power 2>&1; ls /sys/class/backlight 2>&1; cat /sys/class/drm/card0-DSI-1/status; dmesg" \
      >"$out/live-$n.txt" 2>"$out/live-$n.err"
    rg -q "^5\.15\.197" "$out/live-$n.txt" || exit 21
    if sed "/FX3ADB ev=adbd_stderr/d" "$out/live-$n.txt" | rg -i \
      "mismatch: 0x|report PANEL_DEAD|PANEL_DEAD|backlight_on .*write_errno=[1-9]|E5AO (cold_takeover_abort|kickoff_blocked|missing tearcheck)|boot_link_dropped.*pll_on=1|E5AO fifo_first|probe_stop|guard_stop|handle DSI FIFO underflow|vblank.*failed ret:-110|rcg didn.t update|set_rate failed|kickoff timed out|reg-dump|debug-bus|Kernel panic|Internal error: Oops|Unable to handle kernel|loglevel" \
      >"$out/fault-$n.txt"; then exit 20; fi
    if awk "NR==3 { ok=(\$1+0 >= 20) } END { exit !ok }" "$out/live-$n.txt" && \
       rg -q "E5AO .*backlight_on level=400 write_errno=0" "$out/live-$n.txt" && \
       rg -q "E5AO delayed_status conn=32 rc=[1-9]" "$out/live-$n.txt" && \
       rg -q "clock_count phase=after_esd_window" "$out/live-$n.txt"; then exit 0; fi
    sleep 1
  done
  exit 22
' _ "$serial" "$image" "$out"
echo "capture_rc=$?" | tee "$out/capture.rc"
```

Exit 0 means: quiet past uptime 20 s, a successful backlight write, a
passing ESD check, and the after-ESD clock sample present. It is still not
a pass without the video. Exits 20–24 and 124 are stop conditions: go
straight to recovery.

## Expected markers (`FX3SEL E5AO`)

| Time | Required |
|---|---|
| ~2.8–3.2 s (unchanged from E5aq) | `intf_te_fallback` 1/2. `boot_ctl id=1 … route=0x2`, then `boot_ctl_stopped id=1`. `boot_pll_on=1 phy_ver=3`, then `boot_link_dropped rc=0 pll_on=0`. `cold_takeover_ready` and guard `ok=1`. `cold_target 1080x2412x120cmd`. `panel_reset steps=3`. `stream_first … slice_bytes=540 pkt=1`. `pps_first rc=0 … slices_per_packet=2`. `cold_dsi_enable rc=0`. `setcrtc_result frame=A rc=0`. `post_commit_crtc … valid=1 match=1`. |
| **~3.2 s (new)** | `backlight_on level=400 write_errno=0 bl_power=0 … brightness=400 … actual=<nonzero>`. No `LCD_ERR … failed to send qcom,mdss-dsi-post-on-backlight`. |
| ~5.4 s | `clock_count phase=idle` (informational). |
| **~8.2 s (ESD)** | **No `mismatch: 0x..`**, `delayed_status conn=32 rc=1` (any `rc>0`), and no PANEL_DEAD. |
| 9.8–12 s | `clock_count phase=after_esd_window`, then `master_release_begin/end`, then `worker_idle`. |
| to 34 s | No Oops or panic, no `fifo_first` or underflow, no `-110`, no RCG/PLL message, no PANEL_DEAD. |

## Optical criteria (video)

- **3.0–3.2 s:** a brief disturbance at panel reset or sleep-out is
  allowed. Record its time and the region it covers.
- **At the backlight write (about 3.2 s):** the panel turns on and shows
  the full 1080x2412 vertical colour bars, edge to edge, at moderate
  brightness.
- **Stable through 34 s,** specifically across the ESD check at about
  8.2 s and the master release at 12 s. Any of these is a stop:
  - blanking, flicker or a brightness step;
  - a band or tear;
  - a half-width image (about 540 px points to one LM/DSC half);
  - wrong colours.
- Save a frame grab of the first full image and one at about 20 s.

## Recovery (90 s from boot invocation)

```bash
timeout -k 1s 4s adb -s "$serial" reboot >"$out/reboot.txt" 2>&1 || true
# If the reboot is not acknowledged, or stock is not back by about 60 s, the operator force-resets now.
for i in $(seq 1 45); do
  r=$(timeout 3 adb -s "$serial" shell uname -r 2>/dev/null | tr -d '\r') || true
  b=$(timeout 3 adb -s "$serial" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r') || true
  case "$r" in 4.19*) [ "$b" = 1 ] && break ;; esac
  sleep 1
done
timeout -k 1s 4s adb -s "$serial" shell \
  'uname -a; getprop ro.boot.slot_suffix; cat /proc/sys/kernel/random/boot_id; getprop sys.boot_completed' >"$out/identity-post.txt"
timeout -k 1s 90s adb -s "$serial" exec-out 'su -c "cat /dev/block/by-name/oplusreserve5"' >"$out/reserve5-post.img"
timeout -k 1s 5s adb -s "$serial" exec-out 'su -c "tar -C /sys/fs/pstore -cf - ."' >"$out/pstore-post.tar" || true
sha256sum "$out/reserve5-post.img" "$out/pstore-post.tar" >"$out/post.sha256"
python3 phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py "$out/reserve5-post.img" >"$out/parse.json" 2>"$out/parse.err" || true
```

Stock is recovered when the device runs 4.19 #155 with a new boot_id, the
same slot and `sys.boot_completed=1`.

## Pass and stop

**Pass** requires all of:

- `backlight_on write_errno=0`;
- an ESD `delayed_status rc>0` with no mismatch and no PANEL_DEAD;
- full-panel vertical bars on video after the backlight write, stable
  through the 8.2 s ESD check and the 12 s master release;
- no Oops through 34 s;
- stock recovered within 90 s without a forced reset.

**Stop, and do not repeat the image,** on any of these:

- an Oops or panic;
- `mismatch: 0x99` after `write_errno=0`. The helper path ran but
  DISPLAY_ON did not take effect. The next candidate is then the kernel
  0x29 fallback, which needs its own review;
- a mismatch with any other value. Record and decode the byte first;
- `write_errno≠0`;
- PANEL_DEAD, underflow or `-110`;
- an optical failure;
- a missed deadline or a forced reset.
