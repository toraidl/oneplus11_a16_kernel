# E5ao one-boot test plan

## Purpose and hard limits

Run all commands from `/home/bruce/kernel_build/fx3_device_analysis` in one
coordinator shell so the `R`, `out`, and `serial` variables remain consistent.

One reviewed temporary boot of `E5ao-cold-takeover.img` must answer, in order:

1. Did the kernel stop the inherited CTL/autorefresh route?
2. Did the inherited DSI link/PLL actually drop?
3. Did the normal cold panel/PHY/host/PPS path run?
4. Did A produce a full frame without underflow, and did idle/ESD status stay
   healthy?

This is **one** `fastboot boot`, not `fastboot flash`. No slot, vbmeta, verity,
userdata, bootloader, or persistent boot-partition operation is part of this
plan. Keep `STOP_ALL_TESTS` and the existing authorization gates. The
coordinator must review the build gates and candidate hash first.

The host deadlines are hard limits. A wedged MMIO poll cannot be interrupted
by a host timeout, so an operator must be present with the known force-reset
gesture (Power held about 10-15 seconds). Start full-panel video and an
independent stopwatch at the boot invocation. End the candidate capture at 34 seconds. Confirm stock recovery within 90 seconds of that same start, or stop automated steps and mark recovery unconfirmed.

## Preconditions

- Device: PEDM00/OP4E5D, serial `7f95dee9`, stock 4.19 #155 recovery path
  verified. Record the current slot and do not change it.
- Candidate built per [SOLUTION.md](/home/bruce/kernel_build/fx3_device_analysis/review-e5ao-ergo-analysis-20261202/SOLUTION.md),
  with `verify-boot`, the four-member delta gate, `offline-gate RESULT PASS`,
  and the module checks all recorded.
- Stock boot backup remains
  [stock-boot-sde11.img](/home/bruce/kernel_build/fx3_device_analysis/stock-boot-sde11.img)
  with SHA-256
  `edc59e6afe62bfc2f98576b59d996b6a57226ae5afb3ca9804ac72911fdecb67`.
  It is not used in this temporary-boot test.
- Fresh capture directory. Preserve the first capture; never overwrite it.
- Confirm the debugfs guard is still the validated private-mount
  `enable=0`/`panic=0` implementation in the helper.

## Bounded pre-boot capture

```bash
set -euo pipefail
serial=7f95dee9
R=$PWD/review-e5ao-sol-build-20261202
out=$PWD/e4f-e5ao-run-$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$out"

timeout -k 1s 3s adb devices -l
timeout -k 1s 4s adb -s "$serial" shell \
  'uname -a; getprop ro.product.model; getprop ro.boot.hardware; getprop ro.boot.slot_suffix; getprop ro.build.fingerprint; getprop sys.boot_completed; cat /proc/sys/kernel/random/boot_id' \
  >"$out/identity-pre.txt"
timeout -k 1s 15s adb -s "$serial" exec-out \
  'su -c "cat /dev/block/by-name/oplusreserve5"' >"$out/reserve5-pre.img"
timeout -k 1s 5s adb -s "$serial" exec-out \
  'su -c "tar -C /sys/fs/pstore -cf - ."' >"$out/pstore-pre.tar"
test "$(wc -c <"$out/reserve5-pre.img")" -eq 67108864
sha256sum "$out/reserve5-pre.img" "$out/pstore-pre.tar" >"$out/pre.sha256"

# Verify stock identity before continuing.
timeout -k 1s 4s adb -s "$serial" reboot bootloader
timeout -k 1s 12s bash -c '
  while ! fastboot devices | cut -f1 | grep -Fxq "$1"; do sleep 1; done
' _ "$serial"
timeout -k 1s 3s fastboot -s "$serial" getvar current-slot \
  >"$out/fastboot-slot.txt" 2>&1
```

## The single temporary boot and host deadline

Start video before this command. A transfer timeout can mean the image has
started; preserve it and do not retransmit.

```bash
set -euo pipefail
serial=${serial:-7f95dee9}
R=${R:-$PWD/review-e5ao-sol-build-20261202}
image=$R/E5ao-cold-takeover.img
# Confirm the reviewed candidate hash before this point.
timeout -k 1s 34s bash -c '
  set -eu
  serial=$1 image=$2 out=$3
  timeout -k 1s 10s fastboot -s "$serial" boot "$image" \
    >"$out/fastboot-boot.txt" 2>&1
  timeout -k 1s 15s adb -s "$serial" wait-for-device
  for n in $(seq 1 12); do
    date -u +%FT%T.%NZ >"$out/host-time-$n.txt"
    timeout -k 1s 2s adb -s "$serial" shell \
      "uname -r; cat /proc/sys/kernel/random/boot_id /proc/uptime; cat /proc/interrupts; cat /sys/bus/platform/devices/af00000.qcom,dispcc/state_synced; cat /sys/module/msm_drm/parameters/fx3_cold_takeover; cat /sys/class/drm/card0-DSI-1/status; dmesg" \
      >"$out/live-$n.txt" 2>"$out/live-$n.err"
    if ! rg -q "^5\.15\.197" "$out/live-$n.txt"; then
      exit 21
    fi
    if sed "/FX3ADB ev=adbd_stderr/d" "$out/live-$n.txt" | \
      rg -i "E5AM.*(cold_takeover_abort|kickoff_blocked|probe_stop|guard_stop)|boot_link_dropped.*pll_on=1|fifo_first.*errors=|handle DSI FIFO underflow|rcg didn.t update|PLL turned on before configuring PHY|PANEL_DEAD|kickoff timed out|Kernel panic|Internal error: Oops" \
      >"$out/fault-$n.txt"; then
      exit 20
    fi
    if awk "NR==3 { ok=(\$1+0 >= 13) } END { exit !ok }" \
      "$out/live-$n.txt"; then
      exit 0
    fi
    sleep 1
  done
  exit 22
' _ "$serial" "$image" "$out"
```

Exit 0 is only a quiet observation window. It is not a display pass until the
positive markers and optical criteria below are present.

## Required markers

The patch and helper use the `FX3SEL E5AM` tag. The first A is the only A.

| Stage | Required positive evidence |
|---|---|
| Opt-in | Packed modules.options contains fx3_cold_takeover=1. The loaded module parameter reports Y if readable. Keep the early kernel markers showing the path ran. |
| CTL route | `boot_ctl id=... top=... route=0x2 start=... wb=0 cwb=0`; `boot_ctl_stopped id=...`. `start` is the initial read. The stopped marker requires the bounded drain and zero post-reset start readback. |
| Link/PLL drop | `boot_pll_on=...`; then `boot_link_dropped rc=0 pll_on=0`. Any `pll_on=1` is a hard stop. |
| Cold bind | `cold_takeover_ready`; helper `guard_debugfs ... ok=1`, `guard_result debugfs=1`; `cold_initial ... fb=0 valid=0`; exact `cold_target` 1080x2412@120 with clock 347310 and the E5al totals. |
| Link rates | `link_request h=1080 v=2412 fps=120 phy=... lanes=4 wire_bpp=30 per_lane=... byte=... byte_intf=... pix=... override=825600000 transfer=...`. The requested values must be nonzero and consistent with the DT override. |
| DSI stream | `stream_first h=1080 v=2412 roi=0,0 1080x2412 dsc=1 ...` with nonzero slice/packet fields. Retain the timestamp of every first-only marker for correlation. |
| Panel/PHY/PPS | `panel_reset steps=...`; `pps_first rc=0 pic=1080x2412 slice=540x36 bpc=10 bpp_x16=128 chunk=540 slices_per_packet=2`; `cold_dsi_enable rc=0`. |
| A commit | `setcrtc_begin frame=A`, `setcrtc_result frame=A rc=0`, `post_commit_crtc fb=... valid=1 match=1`. |
| FIFO health | No `fifo_first` underflow bits and no `handle DSI FIFO underflow`. `fifo_first` is still useful if a fault occurs: decode error bits 14/15 and 20-23, plus raw `fifo=0x...`. |
| Idle/ESD | `clock_count phase=idle` and `after_esd_window`; `delayed_status conn=32 rc=1` (or another `rc>0`); no RCG, PLL-on, or PANEL_DEAD message through uptime 13 s. `master_release_begin/end` at 12 s and `worker_idle`. |

`clock_count` now includes individual `clk_rate`, `clk_prepare_count`, and
`clk_enable_count` reads for byte0, byte0_intf, esc0, pclk0, the PHY PLL output,
and the VCO. Use these files, not `clk_summary`, to avoid rate recalculation
side effects. These rate files return cached CCF rates and do not measure the physical clock. A missing `state_synced` path is unknown, not zero.

## Optical criteria

- The panel may retain the last fastboot pixels in GRAM after CTL stops. Record when the panel reset or A replaces them.
- A brief blank during panel reset is expected.
- Success is the full 1080x2412 vertical color-bar pattern across the whole
  panel, not a band and not a retained fastboot image.
- Record the time of blanking, first pixels, and any band. Put a scale in the
  video and estimate the band width. Approximately 540 pixels points at one
  LM/DSC half-path; an irregular band with lane underflows points at
  starvation/pacing; full-width wrong geometry/colors points at PPS/DSC.
- A stable band is not a pass even if the ioctls return 0.

## Recovery and post-capture

Start recovery promptly after the sample window, a fault, or a missed
deadline. If 5.15 still answers a fresh shell, make at most one bounded reboot
request and wait up to 20 seconds for stock. Otherwise use the confirmed
physical force-reset. Do not let a stale `fastboot`/ADB entry extend the
deadline.

```bash
set -euo pipefail
# One attempt only, and only if a fresh 5.15 shell is responding.
timeout -k 1s 4s adb -s "$serial" reboot >"$out/reboot.txt" 2>&1
# If that is not acknowledged, the operator force-resets now.

# Confirm #155, changed boot ID, unchanged slot, boot completion and clean panel
# within the 90 s total recovery deadline using individually bounded 4 s probes.
timeout -k 1s 4s adb -s "$serial" shell \
  'uname -a; getprop ro.product.model; getprop ro.boot.slot_suffix; cat /proc/sys/kernel/random/boot_id; getprop sys.boot_completed' >"$out/identity-post.txt"
# Run the reads below once stock identity is confirmed.
timeout -k 1s 15s adb -s "$serial" exec-out \
  'su -c "cat /dev/block/by-name/oplusreserve5"' >"$out/reserve5-post.img"
timeout -k 1s 5s adb -s "$serial" exec-out \
  'su -c "tar -C /sys/fs/pstore -cf - ."' >"$out/pstore-post.tar"
test "$(wc -c <"$out/reserve5-post.img")" -eq 67108864
sha256sum "$out/reserve5-post.img" "$out/pstore-post.tar" >"$out/post.sha256"
```

Record a forced reset as forced recovery even if 5.15 progressed. Preserve
the raw reserve5/pstore files before parsing. Align the video timestamps with
the marker timestamps and keep the host poll files and tool exit statuses.

## Pass, fail, and the next branch

**Full pass** requires all of the following:

- `boot_ctl_stopped`, `boot_link_dropped rc=0 pll_on=0`,
  `cold_takeover_ready`, guard OK, inactive cold KMS route, and exact mode.
- `panel_reset`, `link_request`, `stream_first`, `pps_first rc=0`, and
  `cold_dsi_enable rc=0`.
- A `rc=0`, `post_commit match=1`, no underflow, and full-panel bars in video.
- `delayed_status rc>0` after the idle/ESD window, with no RCG, PLL-on,
  PANEL_DEAD, panic, or Oops through 13 s.

**Stop after this one boot** on any of the following:

- `cold_takeover_abort`, `kickoff_blocked`, `boot_link_dropped ... pll_on=1`,
  missing guard, wrong mode/route, any underflow, optical corruption, RCG,
  PANEL_DEAD, panic/Oops, or a missed host deadline.
- `cold_takeover_ready` but no `panel_reset`: the cold DSI prepare did not
  reach panel prepare. Use the first DSI error to localize PHY/host/link.
- `panel_reset` but no `pps_first`: panel/PHY/host setup failed before PPS.
- `pps_first rc=0` and `cold_dsi_enable rc=0` but underflow/band persists:
  the cold-enable sequence reached its expected milestones. Use `fifo_first`,
  `stream_first`, the band width, and CTL/DSC/TE state to choose between a
  dual-LM/dual-DSC path problem, a stream/clock pacing problem, and a
  kickoff/TE problem.
- A persistent band after stock reboot is a new stop condition, not the
  expected baseline. Do not repeat the image.
