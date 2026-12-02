# E5ap one-boot test plan

Candidate: `E5ap-cold-takeover.img`
SHA-256 `22435f0a0f2c985139a37d4445a772322aa3cfcfb5d8824604d4962273038aba`,
79,908,864 bytes. The image is offline-validated only. It has not run on hardware.

## Purpose and hard limits

This plan covers one reviewed temporary `fastboot boot`. It does not flash
anything. It must not touch the slot, vbmeta, verity, userdata, the
bootloader or any persistent boot partition. Keep `STOP_ALL_TESTS` and the
`DEVICE_AUTHORIZATION.md` gates. The coordinator must review this build
directory and confirm the image hash before starting.

The single boot must answer these questions, in order:

1. Did the kernel disable INTF_1 autorefresh and stop the inherited CTL1 route?
   (The E5ao abort is the baseline here.)
2. Did the inherited DSI0 link and PLL drop with `pll_on=0`? This depends on
   the 7-clock dispcc release.
3. Did the normal cold panel/PHY/host/PPS path run, with INTF TE wired?
4. Did frame A fill the whole panel with no underflow, and did idle/ESD
   status stay healthy?
5. If any step aborted, did the bind failure return to userspace without an
   Oops? This is the 0003 reglog fix.

**Deadlines are hard limits.** A wedged MMIO poll cannot be interrupted from
the host, so an operator must be present with the force-reset gesture: hold
Power for about 10–15 s. Start full-panel video and an independent stopwatch
at the `fastboot boot` invocation.

- **34 s**: end of candidate capture, measured from boot invocation.
- **90 s**: stock #155 recovery must be confirmed within 90 s of that same
  start. Otherwise stop the automated steps, force-reset, and mark recovery
  as unconfirmed/forced.

## Preconditions

- Device PEDM00/OP4E5D, serial `7f95dee9`, running stock 4.19.325-perf+
  (#155) with `sys.boot_completed=1` and the bootloader unlocked. Record the
  current slot and do not change it.
- Stock boot backup `../stock-boot-sde11.img`, SHA-256
  `edc59e6afe62bfc2f98576b59d996b6a57226ae5afb3ca9804ac72911fdecb67`. It is
  not used in this test.
- Use a fresh capture directory. Never overwrite a previous capture.
- Confirm the helper's debugfs guard in [logs/helper-gate.txt](logs/helper-gate.txt):
  private mount namespace, then `dri/0/debug/enable=0` and `panic=0` with
  readback.

## Bounded pre-boot capture

```bash
set -euo pipefail
cd /home/bruce/kernel_build/fx3_device_analysis
serial=7f95dee9
R=$PWD/review-e5ap-devin-build-20261202
out=$PWD/e4f-e5ap-run-$(date -u +%Y%m%dT%H%M%SZ)
mkdir "$out"
test "$(sha256sum "$R/E5ap-cold-takeover.img" | cut -d' ' -f1)" = \
  22435f0a0f2c985139a37d4445a772322aa3cfcfb5d8824604d4962273038aba

timeout -k 1s 3s adb devices -l
timeout -k 1s 4s adb -s "$serial" shell \
  'uname -a; getprop ro.product.model; getprop ro.product.device; getprop ro.boot.slot_suffix; getprop sys.boot_completed; cat /proc/sys/kernel/random/boot_id' \
  >"$out/identity-pre.txt"
timeout -k 1s 90s adb -s "$serial" exec-out \
  'su -c "cat /dev/block/by-name/oplusreserve5"' >"$out/reserve5-pre.img"
timeout -k 1s 5s adb -s "$serial" exec-out \
  'su -c "tar -C /sys/fs/pstore -cf - ."' >"$out/pstore-pre.tar" || true
test "$(wc -c <"$out/reserve5-pre.img")" -eq 67108864
sha256sum "$out/reserve5-pre.img" "$out/pstore-pre.tar" >"$out/pre.sha256"

timeout -k 1s 8s adb -s "$serial" reboot bootloader
timeout -k 1s 40s bash -c 'while ! fastboot devices | cut -f1 | grep -Fxq "$1"; do sleep 1; done' _ "$serial"
timeout -k 1s 3s fastboot -s "$serial" getvar current-slot >"$out/fastboot-slot.txt" 2>&1
```

## The single temporary boot (34 s capture)

Start the video before running this. A transfer timeout can mean the image
has already started. Preserve the capture and do not retransmit.

```bash
image=$R/E5ap-cold-takeover.img
date -u +%FT%T.%NZ >"$out/t0.txt"
timeout -k 1s 34s bash -c '
  set -u
  serial=$1 image=$2 out=$3
  timeout -k 1s 60s fastboot -s "$serial" boot "$image" >"$out/fastboot-boot.txt" 2>&1 || exit 23
  timeout -k 1s 20s adb -s "$serial" wait-for-device || exit 24
  for n in $(seq 1 12); do
    date -u +%FT%T.%NZ >"$out/host-time-$n.txt"
    timeout -k 1s 3s adb -s "$serial" shell \
      "uname -r; cat /proc/sys/kernel/random/boot_id /proc/uptime; cat /sys/module/msm_drm/parameters/fx3_cold_takeover; cat /sys/bus/platform/devices/af00000.qcom,dispcc/state_synced; cat /sys/class/drm/card0-DSI-1/status; dmesg" \
      >"$out/live-$n.txt" 2>"$out/live-$n.err"
    rg -q "^5\.15\.197" "$out/live-$n.txt" || exit 21
    if sed "/FX3ADB ev=adbd_stderr/d" "$out/live-$n.txt" | rg -i \
      "E5AO (cold_takeover_abort|kickoff_blocked|missing tearcheck)|boot_link_dropped.*pll_on=1|E5AO fifo_first|probe_stop|guard_stop|handle DSI FIFO underflow|vblank.*failed ret:-110|rcg didn.t update|PLL turned on before configuring PHY|PANEL_DEAD|kickoff timed out|reg-dump|debug-bus|Kernel panic|Internal error: Oops|loglevel" \
      >"$out/fault-$n.txt"; then exit 20; fi
    awk "NR==3 { ok=(\$1+0 >= 13) } END { exit !ok }" "$out/live-$n.txt" && exit 0
    sleep 1
  done
  exit 22
' _ "$serial" "$image" "$out"
echo "capture_rc=$?" | tee "$out/capture.rc"
```

Exit 0 only means the observation window was quiet. It is not a display
pass. The positive markers and the optical criteria below decide that.
Exits 20–24 or 124 are stop conditions. Go straight to recovery.

## Expected markers (all `FX3SEL E5AO`, first A is the only A)

| Stage | Required positive evidence |
|---|---|
| Opt-in | `/sys/module/msm_drm/parameters/fx3_cold_takeover` = `Y`. Packed `modules.options` ends with `options msm_drm fx3_cold_takeover=1`. |
| TE wiring | `intf_te_fallback intf=1 off=0x6e800`, and `intf=2 off=0x6e900` for INTF_2 if it is DSI. There must be no `missing tearcheck ops`. |
| CTL route | `boot_ctl id=1 top=0x20000 route=0x2 start=0x0 wb=0x0 cwb=0x0` (CTL1, top BIT(17), route INTF_1), then `boot_ctl_stopped id=1`. |
| Link/PLL drop | `boot_pll_on=<n> phy_ver=3`, then `boot_link_dropped rc=0 pll_on=0`. **Correction to the brief:** the marker prints the `enum dsi_phy_version` index (UNKNOWN=0, 3_0=1, 4_0=2, 4_1=3), and the DTB has `qcom,dsi-phy-v4.1` on both PHYs. So the expected value is `phy_ver=3`, not `phy_ver=4`. `phy_ver=4` would mean v4.2. |
| Cold bind | `cold_takeover_ready`. Helper `guard_debugfs ... ok=1` and `guard_result debugfs=1`. `cold_initial ... fb=0 valid=0`. `cold_target` 1080x2412@120. |
| Link rates | `link_request h=1080 v=2412 fps=120 ... lanes=4 wire_bpp=30 ... override=825600000`. All values nonzero. |
| Panel/PHY/PPS | `panel_reset steps=...`, then `pps_first rc=0 pic=1080x2412 slice=540x36 bpc=10 bpp_x16=128 chunk=540 slices_per_packet=2`, then `cold_dsi_enable rc=0`. |
| DSI stream | `stream_first h=1080 v=2412 roi=0,0 1080x2412 dsc=1 ...`. Slice and packet fields are nonzero. |
| A commit | `setcrtc_begin frame=A`, then `setcrtc_result frame=A rc=0`, then `post_commit_crtc fb=... valid=1 match=1`. |
| FIFO/TE health | No `fifo_first`, no `handle DSI FIFO underflow`, no `vblank ... failed ret:-110`. |
| Clocks | `clock_count phase=before_a/idle/after_esd_window` for all 9 clocks. These are cached CCF values, not physical measurements. |
| Idle/ESD | `delayed_status conn=32 rc=1` (any `rc>0`). Then `master_release_begin/end` at about 12 s and `worker_idle`. No PANEL_DEAD before A or through uptime 13 s. |

## Optical criteria

- The panel may hold the last fastboot pixels in GRAM after CTL stops. Record
  when the panel reset or frame A replaces them. A brief blank during the
  panel reset is expected.
- Success is the full 1080x2412 vertical colour-bar pattern across the
  whole panel. A band or a retained fastboot image is not success. Record
  the times of blanking and first pixels, and the width of any band (put a
  scale in frame). A band of about 540 px points to one LM/DSC half-path.
- A stable band is not a pass, even if every ioctl returns 0.

## Recovery and post-capture (90 s deadline from boot invocation)

```bash
# Make at most one bounded reboot request, and only if a fresh 5.15 shell answers.
timeout -k 1s 4s adb -s "$serial" reboot >"$out/reboot.txt" 2>&1 || true
# If the reboot is not acknowledged, or stock is not back by about 60 s, the operator force-resets now
# (Power held 10-15 s). Record that as forced recovery.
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
same slot, `sys.boot_completed=1`, and a clean panel. Preserve the raw
reserve5/pstore files before parsing them. If ADB never came up, as in
E5ao, reserve5 is the primary evidence. Look for the last `FX3SEL E5AO`
record and any Oops.

## Pass, fail and stop

**Full pass** requires every row of the marker table. It also requires a
full-panel colour-bar frame A on video with no underflow, no -110 vblank
timeout, and no PANEL_DEAD, RCG, PLL-on, panic or Oops through uptime 13 s.
Stock must then be recovered within 90 s.

**Stop after this one boot and do not repeat the image** if you see any of these:

- `cold_takeover_abort`, `kickoff_blocked`, `boot_link_dropped ... pll_on=1`,
  `missing tearcheck ops`, a missing guard, or a wrong route or mode.
- Any `fifo_first`, DSI FIFO underflow, `vblank failed ret:-110`, RCG or
  PLL-before-PHY message, `PANEL_DEAD` before A, an Oops or panic, a
  `loglevel` change, or the start of a reg-dump/debug-bus dump.
- A missed 34 s or 90 s deadline, or a forced reset. Record a forced reset
  as forced recovery even if 5.15 progressed.
- A band that persists after the stock reboot. This is a new stop condition,
  not the baseline.

Localisation hints:

- `cold_takeover_abort rc=-95` before `boot_ctl_stopped` means INTF_1 had no
  `setup_autorefresh`, so `SDE_INTF_TE` was not set. Check
  `intf_te_fallback`.
- `rc=-95` after `boot_ctl_stopped` means the PHY or panel-mode gate failed.
  Check `phy_ver`.
- `rc=-16`, or `pll_on=1`, means a CCF holder still keeps the DSI0 PLL.
  Use the clock_count values.
- With 0003, any abort should leave 5.15 alive without display. In that case
  ADB should come up, so capture dmesg. An Oops in `sde_reglog_log` would
  falsify 0003.
- `cold_takeover_ready` without `panel_reset` means the cold DSI prepare did
  not reach the panel.
- `panel_reset` without `pps_first` means panel/PHY/host setup failed
  before PPS.
- `pps_first rc=0` and `cold_dsi_enable rc=0` followed by an underflow or
  band points at pacing, TE or the dual-LM/DSC path. Use `fifo_first`,
  `stream_first` and the band width.
