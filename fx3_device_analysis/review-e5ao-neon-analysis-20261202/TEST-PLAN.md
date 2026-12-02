# E5ao Single-Boot Test Plan (Temporary `fastboot boot` Only)

## Objective & Budget
Execute **one reviewed temporary boot** of `E5ao-cold-takeover.img` to validate:
1. Bind-time quiesce of firmware CTL1/INTF1 (`boot_ctl_stopped id=1`, `boot_link_dropped rc=0 pll_on=0`, `cold_takeover_ready`).
2. Kona `SDE_INTF_TE` fallback activation (`intf_te_fallback intf=1 off=0x6e800`), eliminating `autorefresh_busy invalid params` and 5x `wait for vblank failed ret:-110`.
3. Cold panel reset/init/PPS and full-panel Frame A replacement (8-color vertical bars replacing bootloader fastboot UI in video with 0 FIFO underflows).
4. Clean idle-to-ESD window (`t~8.5-9.8 s`) with zero RCG/branch-stuck/PLL warnings and `FX3SEL E5AO delayed_status conn=32 rc=1`, confirming all **9** clock counts behave cleanly.

One boot is the complete budget for this candidate. Do **not** retry automatically on failure.

---

## 1. Preflight Checklist (Mandatory Before Rebooting Bootloader)
1. Confirm standing device authorization in [DEVICE_AUTHORIZATION.md](../DEVICE_AUTHORIZATION.md) and confirm `STOP_ALL_TESTS` is clear (or cleared only after recording root cause).
2. Confirm all six gates in [SOLUTION.md](SOLUTION.md) passed (`offline-gate.py` -> `RESULT PASS`, exact candidate SHA-256 recorded).
3. Confirm physical operator is at handset `7f95dee9` (`PEDM00` / `OP4E5D`, Kona, stock `#155`) and ready with the **Power button 10–15 s forced-restart** gesture plus continuous full-panel video recording and stopwatch.
4. Create a fresh capture directory `out` and capture pre-boot identity + raw `oplusreserve5` + `pstore` under bounded host timeouts:

```bash
set -euo pipefail
serial=7f95dee9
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

# Verify stock #155 identity and slot before entering bootloader
timeout -k 1s 4s adb -s "$serial" reboot bootloader
timeout -k 1s 12s bash -c '
  while ! fastboot devices | cut -f1 | grep -Fxq "$1"; do sleep 1; done
' _ "$serial"
timeout -k 1s 3s fastboot -s "$serial" getvar current-slot >"$out/slot-pre.txt" 2>&1
```

---

## 2. Bounded Host Boot & Live Capture Sequence

Start continuous full-panel video and stopwatch right before running `fastboot boot`. Never use `fastboot flash`, never change slots/vbmeta/verity, and never retransmit on a transfer timeout:

```bash
timeout -k 1s 34s bash -c '
  set -eu
  serial=$1 image=$2 out=$3
  timeout -k 1s 10s fastboot -s "$serial" boot "$image" >"$out/fastboot-boot.txt" 2>&1
  timeout -k 1s 15s adb -s "$serial" wait-for-device
  for n in 1 2 3 4 5 6 7 8 9 10 11 12; do
    date -u +%FT%T.%NZ >"$out/host-time-$n.txt"
    timeout -k 1s 2s adb -s "$serial" shell \
      "uname -r; cat /proc/sys/kernel/random/boot_id /proc/uptime; cat /proc/interrupts; cat /sys/bus/platform/devices/af00000.qcom,dispcc/state_synced 2>&1 || true; dmesg" \
      >"$out/live-$n.txt" 2>"$out/live-$n.err"
    if ! rg -q "^5\.15\.197" "$out/live-$n.txt"; then
      exit 21
    fi
    if sed "/FX3ADB ev=adbd_stderr/d" "$out/live-$n.txt" |
      rg -i "E5AO.*(cold_takeover_abort|kickoff_blocked|probe_stop|guard_stop|missing tearcheck ops)|handle DSI FIFO underflow|rcg didn.t update|status stuck at .off.|PANEL_DEAD|kickoff timed out|wait for vblank failed|autorefresh_busy.*invalid params|Kernel panic|Internal error: Oops" >"$out/fault-$n.txt"; then
      exit 20
    fi
    if awk "NR==3 { ok=(\$1+0 >= 13) } END { exit !ok }" "$out/live-$n.txt"; then
      exit 0
    fi
    sleep 1
  done
  exit 22
' _ "$serial" "$image" "$out"
```

Note:
- `FX3ADB ev=adbd_stderr` command echoes are filtered before matching fault strings, while raw `live-*.txt` logs remain intact.
- If `state_synced` is missing from sysfs, record it as unknown rather than assuming zero.

---

## 3. Bounded Recovery & Post-Boot Capture Protocol

1. Immediately after exit (`0`, `20`, `21`, `22`, or `34 s` host timeout):
   - Issue **at most one** `timeout -k 1s 4s adb -s "$serial" reboot`.
   - If acknowledged, wait up to `20 s` for stock `#155` ADB (`uname -r` returning `4.19.*`).
   - If reboot times out, 5.15 shell is unresponsive, or `#155` does not return within `20 s`, operator immediately performs **Power held 10–15 s** force-reset. Always record a forced reset accurately.
2. Verify stock `#155` within `120 s` using bounded `4 s` probes:
   - `boot_id` differs from `identity-pre.txt` (proving reboot occurred).
   - `ro.boot.slot_suffix` matches `identity-pre.txt` / `slot-pre.txt`.
   - `sys.boot_completed` reaches `1` and operator confirms a clean stock panel.
3. Capture and hash post-run persistent logs using the exact `15 s` / `5 s` bounds (never overwriting pre-boot files):

```bash
timeout -k 1s 15s adb -s "$serial" exec-out \
  'su -c "cat /dev/block/by-name/oplusreserve5"' >"$out/reserve5-post.img"
timeout -k 1s 5s adb -s "$serial" exec-out \
  'su -c "tar -C /sys/fs/pstore -cf - ."' >"$out/pstore-post.tar"
test "$(wc -c <"$out/reserve5-post.img")" -eq 67108864
sha256sum "$out/reserve5-post.img" "$out/pstore-post.tar" >"$out/post.sha256"
```

---

## 4. Pass / Partial / Abort / Stop Criteria & Diagnostic Decision Tree

### Pass Criteria
- **Bind/Takeover Pass:** `FX3SEL E5AO intf_te_fallback intf=1 off=0x6e800`, `boot_ctl id=1 top=... route=0x2`, `boot_ctl_stopped id=1`, `boot_link_dropped rc=0 pll_on=0`, `cold_takeover_ready`, `guard_debugfs enable=0 panic=0 ok=1`, `cold_initial ... fb=0 valid=0`, `panel_reset steps=3`, `pps_first rc=0`, `cold_dsi_enable rc=0`, zero `fifo_first` / underflows, zero `vblank failed ret:-110`, `post_commit_crtc fb=... valid=1 match=1`, and **full-screen 8-color vertical bars** replacing fastboot UI in video.
- **Idle/ESD Pass:** Live capture reaches `uptime >= 13 s` with zero `PLL turned on before configuring PHY`, zero `rcg didn't update`, zero `status stuck at 'off'`, zero `PANEL_DEAD`, `delayed_status conn=32 rc=1` confirmed, and sane clock counts at `before_a` (`prepare=0 enable=0` on DSI0/VCO), `idle`, and `after_esd_window`.

### Abort / Stop Criteria & Decision Tree
Any first failure ends the single-boot budget (preserve raw logs/video and **STOP**, no automatic retry):

| First Observed Failure | Diagnosis | Next Engineering Action |
|---|---|---|
| `cold_takeover_abort rc=-19` / `-22` / `-95` | Route/panel/PHY check rejected at bind (`boot_ctl` / `phy_ver`). | Inspect `boot_ctl` and `boot_pll_on` values in `reserve5-log.txt`; verify actual DT/HW state before adjusting filter. |
| `boot_link_dropped rc=0 pll_on=1` (`rc=-16`) | Another clock consumer or unpatched parent still holds `dsi0pll_vco_clk` prepared. | Inspect `FX3SEL E5AO clock_count` or `dispcc` consumers (`state_synced`, debugfs `clk/dsi0pll_vco_clk/clk_prepare_count`). |
| `guard_stop no_commit=1` | Private debugfs `enable=0` or `panic=0` failed; worker cleanly aborted before any DRM commit. | Fix debugfs mount/permissions before touching KMS. |
| `cold_dsi_enable rc=0` + `pps_first rc=0`, `fifo_first` present or left-band optical artifact | Quiesce + cold init + TE succeeded, but DSI TX FIFO / DSC stream / panel command sequence mismatched. | Compare `link_request` & `stream_first` fields (`wide`, `slice_bytes`, `pkt`, `comp`) and panel init/PPS timing against stock 4.19 registers. |
| Frame A bars clean, then ESD `rcg` / `status stuck` / `PANEL_DEAD` at `t~9 s` | Cold modeset works, but `dsi_display_pre_clkoff` / `post_clkoff` / `vco_7nm` idle-disable <-> ESD re-enable corrupts PLL state. | Read `clock_count phase=idle` vs `after_esd_window` to pinpoint which clock/PLL state drifted between A and ESD. |
