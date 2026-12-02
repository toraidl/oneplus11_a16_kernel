# One reviewed E5ai boot

Purpose is to compare the initial Linux mode to E5ag's mode and test one first-buffer transaction with modesets disallowed. The candidate excludes the delayed B flip while leaving both driver status paths available for attribution. A single boot cannot independently vary the three causes or guarantee that a faulty kernel will not stall.

## Entry gate

- One temporary boot of the exact reviewed candidate. Match USB serial `<device-serial>`, PEDM00 / OP4E5D / kona, stock #155, current slot as observed, source and packed hashes. Confirm fastboot serial from the same connection and approved stock recovery. Preserve `STOP_ALL_TESTS` and other active run guards. Existing evidence does not justify clearing a pending guard.
- Operator at the handset. Reconfirm the physical force-reset gesture and hold duration that recovered the repeat to stock #155. Have an independent host stopwatch and uninterrupted full-panel camera video. Watch the bootloader transfer and keep stock recovery available. Host timeout limits waiting. It cannot reset a wedged CPU or interrupt a blocked ioctl on the phone.
- Create a fresh evidence directory and use immutable pre-copy and post-copy names. Capture pre identity, running build/slot/boot ID, raw reserve5 and baseline pstore. Verify block size 67,108,864 bytes and hash the capture. Account for the candidate's existing reserve5 logger writes. Avoid reusing the E5ag runner directly, since its unbounded ADB calls and explicit tail clear change this experiment. Validate the parse's current boot-magic and sequence against the pre-copy. Stop before boot if reliable attribution requires an unreviewed write or a different logger policy.

## Host command budget

Example commands for the reviewer, after the identity and payload gates. Use one USB ADB server. `out` is the fresh absolute capture directory and `image` is the hash-verified absolute candidate path. Take the stock-side captures first. Use the already working stock root channel for raw reads.

```bash
set -euo pipefail
serial=<device-serial>
timeout -k 1s 3s adb devices -l
timeout -k 1s 4s adb -s "$serial" shell '
  uname -a
  getprop ro.product.model
  getprop ro.boot.hardware
  getprop ro.boot.slot_suffix
  getprop ro.build.fingerprint
  getprop sys.boot_completed
  cat /proc/sys/kernel/random/boot_id
' >"$out/identity-pre.txt"
timeout -k 1s 15s adb -s "$serial" exec-out \
  'su -c "cat /dev/block/by-name/oplusreserve5"' >"$out/reserve5-pre.img"
timeout -k 1s 5s adb -s "$serial" exec-out \
  'su -c "tar -C /sys/fs/pstore -cf - ."' >"$out/pstore-pre.tar"
test "$(wc -c <"$out/reserve5-pre.img")" -eq 67108864
sha256sum "$out/reserve5-pre.img" "$out/pstore-pre.tar" >"$out/pre.sha256"
# Confirm identity-pre.txt identifies the authorized stock device before continuing.
timeout -k 1s 4s adb -s "$serial" reboot bootloader
timeout -k 1s 12s bash -c '
  while ! fastboot devices | cut -f1 | grep -Fxq "$1"; do sleep 1; done
' _ "$serial"
timeout -k 1s 3s fastboot -s "$serial" getvar current-slot
```

Check each return and validate the printed serial and slot. Start the camera and the separate force-reset stopwatch before entering the following bounded host session. The outer deadline covers transfer and polling. Each output file is append-free and tolerates a partial capture. The 15 s USB readiness bound includes ADB server wait. The loop stops on a shell timeout, including one during adbd handoff. Preserve that outcome and classify it using video, USB events and reserve5.

```bash
timeout -k 1s 34s bash -c '
  set -eu
  serial=$1 image=$2 out=$3
  timeout -k 1s 10s fastboot -s "$serial" boot "$image" \
    >"$out/fastboot-boot.txt" 2>&1
  timeout -k 1s 15s adb -s "$serial" wait-for-device
  for n in 1 2 3 4 5 6 7 8 9 10 11 12; do
    date -u +%FT%T.%NZ >"$out/host-time-$n.txt"
    timeout -k 1s 2s adb -s "$serial" shell \
      "uname -r; cat /proc/sys/kernel/random/boot_id /proc/uptime; cat /proc/interrupts; dmesg" \
      >"$out/live-$n.txt" 2>"$out/live-$n.err"
    if rg -qi "handle DSI FIFO underflow|rcg didn.t update|PANEL_DEAD|kickoff timed out|Kernel panic|Internal error: Oops|probe_stop" "$out/live-$n.txt"; then
      exit 20
    fi
    if ! rg -q "^5\.15\.197" "$out/live-$n.txt"; then
      exit 21
    fi
    if awk "NR==3 { ok=(\$1+0 >= 12) } END { exit !ok }" "$out/live-$n.txt"; then
      exit 0
    fi
    sleep 1
  done
  exit 22
' _ "$serial" "$image" "$out"
```

Watch output and panel continuously. On a hard fault or loss of progress, cut the capture loop immediately. A fastboot timeout may mean the image started. Never issue a second boot. Treat the outer deadline as a hard go-to-recovery threshold even when an ADB subprocess reports `device`. If the link and shell are still responsive, take at most one separately bounded reboot request. If progress is absent or the reboot times out, invoke the confirmed physical force-reset procedure immediately. Use a hardware watchdog only if it is already characterized for this exact candidate/recovery path and can return to stock without a boot loop. With the supplied evidence the physical operator is the watchdog. Wait at most 120 s for stock to become responsive, then stop and preserve evidence if recovery is unconfirmed.

```bash
# Only if the active candidate still answers shell.
timeout -k 1s 4s adb -s "$serial" reboot
# After normal or physical recovery.
timeout -k 1s 120s adb -s "$serial" wait-for-device
timeout -k 1s 4s adb -s "$serial" shell '
  uname -a
  getprop ro.product.model
  getprop ro.boot.slot_suffix
  cat /proc/sys/kernel/random/boot_id
  getprop sys.boot_completed
' >"$out/identity-post.txt"
```

Verify #155, changed boot ID, restored stock, unchanged slot and boot readiness before reading stock-side reserve5 and pstore using the same 15 s / 5 s caps and unique post filenames. A boot ID that changes inside live samples invalidates a same-boot comparison. Preserve and hash raw bytes before parsing. Capture the USB transport events and time of any physical reset. After confirmed stock return, record whether the whole panel has returned to normal. Preserve failure artifacts and record STOP through the established runner policy.

## Determine the outcome

| Observation | Interpretation |
| --- | --- |
| Initial software tuple equals the logged E5ag target | Evidence against the proposed Linux DRM timing change. Firmware PPS/ROI/mode may still differ, and a prior forced probe could have altered the returned mode list. |
| Tuple differs, the new A is visible and clean | The timing/handoff mismatch becomes more plausible. Omission of B, no forced connector reprobe and atomic plane-only submission are additional differences. |
| Underflow during same-mode A | Mode request change is unnecessary for failure. Prioritize splash state and frame delivery, using active HW timing/DSC, achieved link clocks, source fetch, tearcheck and trigger measurements. |
| RCG timeout on the A commit thread with no B | Idle B is unnecessary for clock failure. Follow the clock-state transition and parent readiness before touching panel timings. |
| A completes and only a later delayed status worker faults | Status-only clock/command path implicated in this boot. Separate from synchronous commit tail status and inspect before any worker policy change. |
| TEST_ONLY fails, helper guards stop it or mode evidence is absent | No qualifying active-mode scanout experiment. Retain exact errno and object state, and end the one-boot budget. |
| Full A bars, successful readback, no underflow/RCG/timeout/ESD fault and healthy same-boot progress across both historical windows (through at least boot uptime 12 s) | Pass for this one-frame control. No B, vblank or Android UI acceptance. |
| Kernel loss, missing output, unexpected reset, partial corruption, failed GETCRTC or missing required capture | Preserve raw evidence and stop. Treat an unobserved ESD window or unreadable log as inconclusive even if A appeared. |

The logger, bounded shell and camera are independent evidence channels. Preserve all repeat-tail dump markers if they occur again. Useful additional readings when already exposed and the phone is responsive include IRQ deltas for TE, SDE/PP and DSI controller, task names/wchan for the commit thread, status worker and adbd, and a powered clock snapshot with the last successfully applied parent/divider. Do not trigger a manual SDE debug dump, write ESD controls, or add raw MMIO reads to this one boot.
