# One temporary E5an Find X3 boot

This run compares the exact E5am helper takeover with the four DISPCC branch hold flags changed. The coordinator runs it only after reviewing the packed hash, ABI results and applicable STOP/authorization state. Budget is one temporary fastboot boot on USB serial 7f95dee9, PEDM00 / OP4E5D / kona. Stock 4.19 #155 is the recovery path. Observe and record the existing slot. Have the operator at the phone with the E5am-proven force reboot gesture (Power held about 10–15 seconds). Keep full-panel video from visible fastboot through A and stock return.

## Bounded commands

These commands are for the reviewed run. Set out to a new absolute directory, image to the hash-checked E5an artifact. Use one USB ADB server and the established stock-root channel. Check all pre-boot results before starting the candidate. No reserve5 tail clear is required by this plan. If existing logger attribution depends on a reviewed capture policy, validate it before the run. Keep the raw pre-copy.

~~~bash
set -euo pipefail
serial=7f95dee9
timeout -k 1s 3s adb devices -l
timeout -k 1s 4s adb -s "$serial" shell \
  'uname -a; getprop ro.product.model; getprop ro.boot.hardware; getprop ro.boot.slot_suffix; getprop ro.build.fingerprint; getprop sys.boot_completed; cat /proc/sys/kernel/random/boot_id' >"$out/identity-pre.txt"
timeout -k 1s 15s adb -s "$serial" exec-out \
  'su -c "cat /dev/block/by-name/oplusreserve5"' >"$out/reserve5-pre.img"
timeout -k 1s 5s adb -s "$serial" exec-out \
  'su -c "tar -C /sys/fs/pstore -cf - ."' >"$out/pstore-pre.tar"
test "$(wc -c <"$out/reserve5-pre.img")" -eq 67108864
sha256sum "$out/reserve5-pre.img" "$out/pstore-pre.tar" >"$out/pre.sha256"
# Verify the exact stock identity, camera and reset readiness before continuing.
timeout -k 1s 4s adb -s "$serial" reboot bootloader
timeout -k 1s 12s bash -c '
  while ! fastboot devices | cut -f1 | grep -Fxq "$1"; do sleep 1; done
' _ "$serial"
timeout -k 1s 3s fastboot -s "$serial" getvar current-slot
~~~

Start independent host timers at the temporary boot command. At 34 seconds, end live capture and start recovery if still in the candidate. By 90 seconds from the same start, require confirmed stock or mark recovery unconfirmed and stop automated steps. Candidate ADB wait, each shell and transfer are separately bounded. Never retry the fastboot boot, even after a transfer timeout. Fault detection happens on the host after removing the adbd shell-command echo from the filtered view. Preserve the unfiltered log.

~~~bash
timeout -k 1s 34s bash -c '
  set -eu
  serial=$1 image=$2 out=$3
  timeout -k 1s 10s fastboot -s "$serial" boot "$image" >"$out/fastboot-boot.txt" 2>&1
  timeout -k 1s 15s adb -s "$serial" wait-for-device
  for n in 1 2 3 4 5 6 7 8 9 10 11 12; do
    date -u +%FT%T.%NZ >"$out/host-time-$n.txt"
    timeout -k 1s 2s adb -s "$serial" shell \
      "uname -r; cat /proc/sys/kernel/random/boot_id /proc/uptime; cat /proc/interrupts; cat /sys/bus/platform/devices/af00000.qcom,dispcc/state_synced; dmesg" \
      >"$out/live-$n.txt" 2>"$out/live-$n.err"
    if ! rg -q "^5\.15\.197" "$out/live-$n.txt"; then
      exit 21
    fi
    if sed "/FX3ADB ev=adbd_stderr/d" "$out/live-$n.txt" |
      rg -i "guard_stop|probe_stop|kickoff timed out|reg-dump logging|debug-bus logging|PANEL_DEAD|Kernel panic|Internal error: Oops" >"$out/fault-$n.txt"; then
      exit 20
    fi
    if awk "NR==3 { ok=(\$1+0 >= 13) } END { exit !ok }" "$out/live-$n.txt"; then
      exit 0
    fi
    sleep 1
  done
  exit 22
' _ "$serial" "$image" "$out"
~~~

An underflow or a pclk warning fails the associated acceptance check. When later kernel and panel progress is visibly healthy and the operator can reset promptly, observation alone may continue to the already-authorized ESD window under the 34-second cap. Stop early on PANEL_DEAD, repeat/storm errors, optical corruption, blocked shell, unexpected reset or any guard failure. No second display request.

If a fresh candidate shell still responds, make at most one timeout-bounded reboot to stock using the command below. Allow up to 20 seconds for stock after an acknowledged reboot, within the independent 90-second ceiling. If there is no fresh candidate shell during a fault or reboot times out, use the confirmed physical reset immediately. Host transport state reported as device is insufficient. Verify #155, unchanged slot, changed boot ID, boot completion and clean stock panel. Count physical recovery as forced, independently of the display outcome.

~~~bash
# From a still-responsive candidate, once.
timeout -k 1s 4s adb -s "$serial" reboot
# Probe after expected stock return, with retries bounded by the independent deadline.
timeout -k 1s 4s adb -s "$serial" shell \
  'uname -a; getprop ro.product.model; getprop ro.boot.slot_suffix; cat /proc/sys/kernel/random/boot_id; getprop sys.boot_completed' >"$out/identity-post.txt"
~~~

After stock identity is confirmed, capture the post reserve5 and pstore with the same 15/5-second command bounds, under distinct output names. Hash and validate the byte count before parsing. Preserve optically visible partial or full A timing, USB events and recovery exit status. If already available through the helper's private mount and permissions, read only individual software clk_prepare_count/clk_enable_count counters from clk debugfs for the DSI0 VCO, pclk branch, byte branches and escape branch. Capture state_synced where available. An absent node or denied access is unknown. No clock/ESD debugfs writes or raw register pokes.

## Markers and acceptance

- Same guard outcome as E5am, enable=0, panic=0 and ok=1, followed by takeover_off_begin, takeover_off_result rc=0 and GETCRTC mode_valid=0, then takeover_off_done after about 500 ms. The takeover-on marker is the unchanged helper's setcrtc_begin for A. Expected return rc=0 and matching post_commit_crtc precede master_release and worker_idle when the capture reaches 12 seconds.
- Expected mode request is nonzero, typically the same 825600000 Hz in dsi_display_set_mode. Record the separate “dsi bit clk has been configured to” value, including zero or absence. That message reports cached_clk_rate, which is not an achieved lane-rate measurement. An observed/measured nonzero byte and pixel rate or confirmed physical transport carries more weight. Neither the four hold flags nor a healthy full frame requires the cached message to become nonzero.
- Count the HS lane FIFO recovery messages, with E5am's five as the comparison. Record PLL-on-before-PHY, pclk/RCG and the BTA/DMA/status result. E5am already lacked the RCG warning, so its absence alone is not a change. Disappearance of the PLL-on warning, status-read failure and PANEL_DEAD, plus a clean full-panel A, is the desired result.
- A visible full stable arrangement of vertical bars, no first-frame underflow and a verified healthy delayed check through the observation window support acceptance for this temporary display test. If a successful delayed ESD read cannot be observed, report survival and no recorded error through the captured interval. Partial A or any hardware fault leaves the relevant path open. Keep forced recovery separate from display acceptance.
