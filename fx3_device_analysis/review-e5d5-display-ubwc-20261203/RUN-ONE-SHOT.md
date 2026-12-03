# E5D5 one-run capture (UBWC-version isolation)

Image: `E5D5-kona-display-ubwc.img`, SHA-256 `b38d2255207f18e4c1196309d478592b377b98d8643884df82848e05481051f1`, 80568320 bytes.
One temporary `fastboot boot` on PEDM00/OP4E5D, USB serial 7f95dee9, from
stock #155, with return to stock #155 afterwards. No partition writes.
Run only after the operator reviews `ALLOW_RUN` and any active
STOP_ALL_TESTS gate, and confirms the candidate hash matches `ALLOW_RUN`.

## 0. Pre-boot (stock #155)

Identify the phone read-only and record the stock boot ID:

    RUN_ROOT=/home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/run1
    RUN="$RUN_ROOT/run-$(date -u +%Y%m%dT%H%M%S)-$$"
    mkdir -p "$RUN"
    adb -s 7f95dee9 shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.soc.model; uname -r; uname -v; getprop sys.boot_completed; cat /proc/sys/kernel/random/boot_id' > "$RUN/identity-pre.txt"

If stock root exists, stream a full read-only reserve5 preimage to the
host (do not skip when available):

    adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' > "$RUN/oplusreserve5-pre.img"
    test "$(stat -c %s "$RUN/oplusreserve5-pre.img")" -eq 67108864
    sha256sum "$RUN/identity-pre.txt" "$RUN/oplusreserve5-pre.img" > "$RUN/pre.sha256"

## 1. Boot (one-shot)

    /home/bruce/platform-tools/fastboot -s 7f95dee9 boot /home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/E5D5-kona-display-ubwc.img

Poll ADB until the kernel is 5.15 and the boot ID differs from
identity-pre.txt. If ADB never appears, stop: preserve
`fastboot-boot.txt` and the host log, then return to stock.

## 2. perfcounter=1 control (required first, repeats run-5)

Without this control a GPU stall cannot be separated from the UBWC
question. At first ADB shell (matches run-5 control):

    adb -s 7f95dee9 shell 'cat /sys/class/kgsl/kgsl-3d0/perfcounter; cat /sys/class/kgsl/kgsl-3d0/faultcount' > "$RUN/pre-toggle.txt"
    adb -s 7f95dee9 shell 'echo 1 > /sys/class/kgsl/kgsl-3d0/perfcounter; echo rc=$?; cat /sys/class/kgsl/kgsl-3d0/perfcounter' > "$RUN/toggle.txt"

Require the readback to be `1`. Record the pre-toggle faultcount; the
restart below is the test, so a pre-toggle increment from the first
bootanim instance is expected, not a failure.

## 3. Restart bootanim and poll (fault-free + progress evidence)

    adb -s 7f95dee9 shell 'setprop ctl.start bootanim; echo rc=$?' > "$RUN/restart.txt"
    for i in $(seq 1 10); do adb -s 7f95dee9 shell 'printf "t="; cat /proc/uptime | cut -d" " -f1; printf " ba="; pidof bootanimation; printf " fc="; cat /sys/class/kgsl/kgsl-3d0/faultcount' >> "$RUN/restart-poll.txt"; sleep 3; done

Require: post-toggle faultcount shows ZERO NEW faults across the poll
(flat vs the toggle-time value); one stable bootanimation PID (survives
the whole window).

## 4. Rendering + display state (advancing presents)

    adb -s 7f95dee9 shell 'cat /sys/kernel/debug/dri/0/state 2>/dev/null || cat /sys/kernel/debug/dri/*/state' > "$RUN/state.txt"
    adb -s 7f95dee9 shell 'cat /sys/class/kgsl/kgsl-3d0/gpubusy 2>/dev/null; pidof bootanimation' >> "$RUN/state.txt"

Require advancing `kickoffs` + `pp_done` counters (presents flowing).
Keep the full `state.txt`: it carries the composition-buffer addresses,
strides and plane setup for the M2 branch.

## 5. Sol capture list (mode / decoder / plane evidence)

Capture all of the following while the animation PID is alive:

    adb -s 7f95dee9 shell 'for f in /sys/kernel/debug/dri/0/sde_fb*/fb_modifier /sys/kernel/debug/dri/0/*plane*/modifier /sys/kernel/debug/dri/0/planes/*/modifier; do echo "== $f"; cat "$f" 2>/dev/null; done' > "$RUN/plane-modifiers.txt"
    adb -s 7f95dee9 shell 'dmesg | grep -Ei "sde.*(ubwc|decode|ctrl_2|prediction|version|4\.[0-9])" | tail -n 40' > "$RUN/decoder.txt"
    adb -s 7f95dee9 shell 'dmesg | grep -Ei "UBWC_CTRL_2|PREDICTION_MODE" | tail -n 20' > "$RUN/ubwc-regs.txt"

Require: both plane modifiers captured; decoder HW version line
captured; the `0/0 -> 2/1` mode change where the decoder reports `4.x`.
`adb screencap` is known-black (`e1496ee9…` precedent) and is NOT ground
truth — the coordinator films time-aligned optical video of the panel
during the poll window; note the host clock offset in
`"$RUN/host-times.txt"` so frames line up with `restart-poll.txt`.

## 6. Close out (one-shot + STOP/stock-155 checks)

- Do NOT start a second boot from this procedure.
- Preserve the first capture (`run1/…`, optical video reference, all
  `RUN/*.txt`) before any reboot.
- STOP check: if any stage hangs or a new GPU fault appears
  (`faultcount` rises post-toggle, animation PID dies early), keep the
  evidence and report the exact marker — do not retry from this
  procedure.
- Stock-155 check: after capture, `adb reboot` back to stock #155 and
  record identity-after (model/device/soc/uname/boot_id) proving return.

## 7. Decide (markers from REPORT.md)

M1: clean moving logo on verified compressed plane + expected reg values => SDE decode config implicated, independent of APRIV.
M2: continued noise with correct regs + healthy counters => metadata addresses/strides, then dma-buf/fence checks.
M3: linear logo-bearing plane, missing reg transition, or new GPU fault => inconclusive; preserve first capture.

This display image has no `su`, so reserve5 capture is expected to be
unavailable unless another root path exists; preserve live sysfs/dmesg
evidence and record the gap either way.
