# E5D8 one-run capture (no-preemption isolation: UBWC + APRIV removal carried, PREEMPTION off, perfcounter=0)

Image: `E5D8-kona-display-no-preempt.img`, SHA-256 `f0aae634cd8090cc5a209b49c73cfe7dd9f9b9b0035f0c796601b695dffbeced`, 80568320 bytes.
One temporary `fastboot boot` on PEDM00/OP4E5D, USB serial 7f95dee9, from
stock #155, with return to stock #155 afterwards. No partition writes.
REAL config: `perfcounter` stays default 0 for the whole run — no
workaround. Run only after the operator reviews `ALLOW_RUN` and any
active STOP_ALL_TESTS gate, and confirms the candidate hash matches
`ALLOW_RUN`.

## 0. Pre-boot (stock #155)

Identify the phone read-only and record the stock boot ID:

    RUN_ROOT=/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/run1
    RUN="$RUN_ROOT/run-$(date -u +%Y%m%dT%H%M%S)-$$"
    mkdir -p "$RUN"
    adb -s 7f95dee9 shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.soc.model; uname -r; uname -v; getprop sys.boot_completed; cat /proc/sys/kernel/random/boot_id' > "$RUN/identity-pre.txt"

If stock root exists, stream a full read-only reserve5 preimage to the
host (do not skip when available):

    adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' > "$RUN/oplusreserve5-pre.img"
    test "$(stat -c %s "$RUN/oplusreserve5-pre.img")" -eq 67108864
    sha256sum "$RUN/identity-pre.txt" "$RUN/oplusreserve5-pre.img" > "$RUN/pre.sha256"

## 1. Boot (one-shot)

    /home/bruce/platform-tools/fastboot -s 7f95dee9 boot /home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/E5D8-kona-display-no-preempt.img

Poll ADB until the kernel is 5.15 and the boot ID differs from
identity-pre.txt. If ADB never appears, stop: preserve
`fastboot-boot.txt` and the host log, then return to stock.

## 2. First-ADB baseline: boot ID, perfcounter, faultcount, snapshot/timestamp, reset_count

At first ADB shell, record the candidate boot ID plus the full KGSL
baseline in one pass (no write to perfcounter — it must stay 0):

    adb -s 7f95dee9 shell 'cat /proc/sys/kernel/random/boot_id; echo perfcounter=$(cat /sys/class/kgsl/kgsl-3d0/perfcounter); echo faultcount=$(cat /sys/class/kgsl/kgsl-3d0/snapshot/faultcount); echo timestamp=$(cat /sys/class/kgsl/kgsl-3d0/snapshot/timestamp); echo reset_count=$(cat /sys/class/kgsl/kgsl-3d0/reset_count); cat /proc/uptime' > "$RUN/baseline.txt"

Require: `perfcounter` reads `0`. Record faultcount / snapshot-timestamp
/ reset_count; a pre-restart increment from the first bootanim instance
is expected, not a failure — the test is the restart below.

Capture the kgsl globals map once at baseline (debugfs, read-only):

    adb -s 7f95dee9 shell 'cat /sys/kernel/debug/kgsl/kgsl-3d0/globals 2>&1 || cat /sys/kernel/debug/kgsl/globals 2>&1' > "$RUN/kgsl-globals-baseline.txt"

## 3. Bounded on-device dmesg sampling loop (dmesg -w may exit)

`dmesg -w` (toybox) may exit early, so sample in a bounded loop from the
host instead of relying on one long follow. Run in the background and
keep the exact pids for a clean stop (never `pkill -f`):

    adb -s 7f95dee9 shell 'for i in $(seq 1 40); do dmesg | tail -n 60; echo "--- sample $i $(cat /proc/uptime | cut -d" " -f1)"; sleep 3; done' > "$RUN/dmesg-samples.txt" 2>&1 & echo $! > "$RUN/dmesg-loop.pid"

The loop covers ~120 s. If it exits early, the file still holds every
sample up to the exit; do not restart it (one-shot evidence).

## 4. Subsecond PID+counter sampling; original bootanim + at most one restart

Sample bootanim PID plus faultcount/snapshot-timestamp/reset_count at
subsecond cadence so a <1 s death + respawn cannot hide between polls:

    adb -s 7f95dee9 shell 'for i in $(seq 1 240); do printf "t="; cat /proc/uptime | cut -d" " -f1; printf " ba="; pidof bootanimation; printf " fc="; cat /sys/class/kgsl/kgsl-3d0/snapshot/faultcount; printf " ts="; cat /sys/class/kgsl/kgsl-3d0/snapshot/timestamp; printf " rc="; cat /sys/class/kgsl/kgsl-3d0/reset_count; echo; sleep 0.5; done' > "$RUN/pid-counters.txt" 2>&1 & echo $! > "$RUN/pid-loop.pid"

Let the ORIGINAL bootanim instance run first. Only if it survives with a
flat faultcount, do at most ONE explicit restart:

    adb -s 7f95dee9 shell 'setprop ctl.start bootanim; echo rc=$?' > "$RUN/restart.txt"

Require: flat faultcount across the whole window (zero new faults vs
the baseline); one stable bootanimation PID survives >10 s; kickoffs +
pp_done climb (advancing presents, see §5); RPTR advances with no
`-ENOSPC`; ZERO `adreno_preempt_trigger`/`adreno_preempt_done` pairs
expected (preemption path removed — any pair fails the isolation
expectation).

## 5. First new fault / snapshot-timestamp: stream snapshot/dump ONCE, preserve first snapshot

Watch `pid-counters.txt` for the first new fault (faultcount increment
or snapshot-timestamp change). On the FIRST such event, stream the
snapshot dump ONCE to a fresh host file — a read-to-EOF consumes it, so
never re-read:

    adb -s 7f95dee9 shell 'cat /sys/class/kgsl/kgsl-3d0/snapshot/dump' > "$RUN/snap1.bin" 2> "$RUN/snap1.err"; ls -l "$RUN/snap1.bin"

Preserve `snap1.bin` + `snap1.err` before any reboot. On fault, also
re-capture the globals map once (`kgsl-globals-fault.txt`) for the
`device->scratch+0` / `CP_WHERE_AM_I` triage. Do NOT take a second
snapshot from this procedure (the first snapshot is the evidence; a
second read returns empty/consumed data).

Also capture at steady state (or at fault, whichever comes first):

    adb -s 7f95dee9 shell 'dmesg | grep -E "adreno_preempt_(trigger|done)" | tail -n 20' > "$RUN/preempt-pairs.txt"
    adb -s 7f95dee9 shell 'cat /sys/kernel/debug/dri/0/state 2>/dev/null || cat /sys/kernel/debug/dri/*/state' > "$RUN/state.txt"
    adb -s 7f95dee9 shell 'dmesg | grep -Ei "CP_APRIV_CNTL|protect|hang|snapshot|PAGE FAULT|TTBR0|faulting block" | tail -n 30' > "$RUN/apriv-protect.txt"
    adb -s 7f95dee9 shell 'cat /sys/class/kgsl/kgsl-3d0/gpubusy 2>/dev/null; pidof bootanimation' >> "$RUN/state.txt"
    adb -s 7f95dee9 shell 'dmesg | grep -Ei "sde.*(ubwc|decode|ctrl_2|prediction|version|4\.[0-9])" | tail -n 40' > "$RUN/decoder.txt"
    adb -s 7f95dee9 shell 'dmesg | grep -Ei "UBWC_CTRL_2|PREDICTION_MODE" | tail -n 20' > "$RUN/ubwc-regs.txt"

Require for M1: zero preempt pairs; `CP_APRIV_CNTL == 0` on boot; zero
protect/hang/snapshot dmesg lines; kickoffs + pp_done climb with RPTR
advancing. For M2 the `PAGE FAULT`/`TTBR0`/`faulting block` lines plus
`snap1.bin` carry the ME-init packet triage.

## 6. Display evidence (optical logo is ground truth)

Require: clean moving logo on the verified compressed plane (SF HWC
layer from the animation PID, `compressed: true`); `adb screencap` is
known-black (`e1496ee9…` precedent) and is NOT ground truth — the
coordinator films time-aligned optical video of the panel during the
poll window; note the host clock offset in `"$RUN/host-times.txt"` so
frames line up with `pid-counters.txt`.

## 7. Close out (one-shot + STOP/stock-155 + adb-reboot return)

- Do NOT start a second boot from this procedure. Stop the sampling
  loops by exact pid (`kill $(cat "$RUN/dmesg-loop.pid" "$RUN/pid-loop.pid")`).
- Preserve the first capture (`run1/…`, optical video reference, all
  `RUN/*.txt`, `snap1.bin` on fault) before any reboot. On ANY fault
  the first snapshot is preserved (read-once semantics above).
- STOP check: if any stage hangs or a new GPU fault appears
  (faultcount rises, animation PID dies early), keep the evidence and
  report the exact marker — do not retry from this procedure.
- Stock-155 check: after capture, `adb reboot` back to stock #155 and
  record identity-after (model/device/soc/uname/boot_id) proving return.

## 8. Decide (markers from REPORT.md)

M1 (pass): flat faultcount + sustained bootanim + presents + zero preempt pairs => E5D6 failure depends on removed preemption path.
M2 (fail): CP write fault recurs during ME init => shared RPTR path (scratch+0, CP_WHERE_AM_I) goes first; capture packet on failure.
M3: garble without fault => pixel path reopened.

This display image has no `su`, so reserve5 capture is expected to be
unavailable unless another root path exists; preserve live sysfs/dmesg
evidence and record the gap either way.
