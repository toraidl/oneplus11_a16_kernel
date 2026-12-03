# E5D7 one-run capture (production-fix: UBWC DT + APRIV removal + postamble wrap, perfcounter=0)

Image: `E5D7-kona-display-prod2.img`, SHA-256 `b2d9bd75a7b78a37aefa5e7f11db45afb3bac2be304f851840110038a2783125`, 80568320 bytes.
One temporary `fastboot boot` on PEDM00/OP4E5D, USB serial 7f95dee9, from
stock #155, with return to stock #155 afterwards. No partition writes.
REAL config: `perfcounter` stays default 0 for the whole run — no
workaround. Run only after the operator reviews `ALLOW_RUN` and any
active STOP_ALL_TESTS gate, and confirms the candidate hash matches
`ALLOW_RUN`.

## 0. Pre-boot (stock #155)

Identify the phone read-only and record the stock boot ID:

    RUN_ROOT=/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/run1
    RUN="$RUN_ROOT/run-$(date -u +%Y%m%dT%H%M%S)-$$"
    mkdir -p "$RUN"
    adb -s 7f95dee9 shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.soc.model; uname -r; uname -v; getprop sys.boot.completed; cat /proc/sys/kernel/random/boot_id' > "$RUN/identity-pre.txt"

If stock root exists, stream a full read-only reserve5 preimage to the
host (do not skip when available):

    adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' > "$RUN/oplusreserve5-pre.img"
    test "$(stat -c %s "$RUN/oplusreserve5-pre.img")" -eq 67108864
    sha256sum "$RUN/identity-pre.txt" "$RUN/oplusreserve5-pre.img" > "$RUN/pre.sha256"

## 1. Boot (one-shot)

    /home/bruce/platform-tools/fastboot -s 7f95dee9 boot /home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/E5D7-kona-display-prod2.img

Poll ADB until the kernel is 5.15 and the boot ID differs from
identity-pre.txt. If ADB never appears, stop: preserve
`fastboot-boot.txt` and the host log, then return to stock.

## 2. perfcounter reads 0 (no workaround)

At first ADB shell, confirm the REAL config and record the baseline
(no write to perfcounter — it must stay 0):

    adb -s 7f95dee9 shell 'cat /sys/class/kgsl/kgsl-3d0/perfcounter; cat /sys/class/kgsl/kgsl-3d0/faultcount' > "$RUN/pre-toggle.txt"

Require: `perfcounter` reads `0`. Record the faultcount; a pre-restart
increment from the first bootanim instance is expected, not a failure —
the test is the restart below.

## 3. Restart bootanim + original bootanim and setprop restart both survive

Both the original instance path and an explicit restart must survive
with FLAT faultcount from first GPU use. `bootanim` must then be left
running for at least 10 s while kickoffs + pp_done advance:

    adb -s 7f95dee9 shell 'setprop ctl.start bootanim; echo rc=$?' > "$RUN/restart.txt"
    for i in $(seq 1 10); do adb -s 7f95dee9 shell 'printf "t="; cat /proc/uptime | cut -d" " -f1; printf " ba="; pidof bootanimation; printf " fc="; cat /sys/class/kgsl/kgsl-3d0/faultcount' >> "$RUN/restart-poll.txt"; sleep 3; done

Require: FLAT faultcount across the poll (zero new faults vs the
baseline); one stable bootanimation PID survives the whole window
(original + `setprop` restart both covered — any death + respawn with
rising faultcount fails this gate). Survival must exceed 10 s with
advancing kickoffs + pp_done (see §4).

## 4. Competing-priority preemption pairs + advancing presents

    adb -s 7f95dee9 shell 'dmesg | grep -E "adreno_preempt_(trigger|done)" | tail -n 20' > "$RUN/preempt-pairs.txt"
    adb -s 7f95dee9 shell 'cat /sys/kernel/debug/dri/0/state 2>/dev/null || cat /sys/kernel/debug/dri/*/state' > "$RUN/state.txt"
    adb -s 7f95dee9 shell 'dmesg | grep -Ei "CP_APRIV_CNTL|protect|hang|snapshot" | tail -n 20' > "$RUN/apriv-protect.txt"
    adb -s 7f95dee9 shell 'cat /sys/class/kgsl/kgsl-3d0/gpubusy 2>/dev/null; pidof bootanimation' >> "$RUN/state.txt"

Require: competing-priority preemption pairs
(`adreno_preempt_trigger`/`adreno_preempt_done`) observed under
competing ring priorities; `kickoffs` + `pp_done` climb (advancing
presents); `CP_APRIV_CNTL == 0` on boot; zero protect/hang/snapshot
dmesg lines (state as expected markers). Verify rptr advances and no
`-ENOSPC` appears (RPTR now shadows via `CP_WHERE_AM_I`).

## 5. Display evidence (clean moving logo on compressed plane)

    adb -s 7f95dee9 shell 'dmesg | grep -Ei "sde.*(ubwc|decode|ctrl_2|prediction|version|4\.[0-9])" | tail -n 40' > "$RUN/decoder.txt"
    adb -s 7f95dee9 shell 'dmesg | grep -Ei "UBWC_CTRL_2|PREDICTION_MODE" | tail -n 20' > "$RUN/ubwc-regs.txt"

Require: clean moving logo on the verified compressed plane (SF HWC
layer from the animation PID, `compressed: true`); `adb screencap` is
known-black (`e1496ee9…` precedent) and is NOT ground truth — the
coordinator films time-aligned optical video of the panel during the
poll window; note the host clock offset in `"$RUN/host-times.txt"` so
frames line up with `restart-poll.txt`.

## 6. Close out (one-shot + STOP/stock-155 + adb-reboot return)

- Do NOT start a second boot from this procedure.
- Preserve the first capture (`run1/…`, optical video reference, all
  `RUN/*.txt`) before any reboot. On ANY fault the first snapshot is
  preserved with the RB-T4 vs postamble-RMW distinction: ringbuffer
  T4 stall shows sec_rptr at the context-switch packet; postamble
  `CP_REG_RMW` shows scratch `0xef86f320` (`adreno_a6xx_preempt.c:738-756`).
- STOP check: if any stage hangs or a new GPU fault appears
  (faultcount rises, animation PID dies early), keep the evidence and
  report the exact marker — do not retry from this procedure.
- Stock-155 check: after capture, `adb reboot` back to stock #155 and
  record identity-after (model/device/soc/uname/boot_id) proving return.

## 7. Decide (markers from REPORT.md)

M1: clean logo + flat faultcount + preempt pairs with perfcounter=0 => production direction confirmed (UBWC + APRIV removal + postamble wrap).
M2: fault recurs => preserve first snapshot; distinguish ringbuffer T4 stall (sec_rptr at context-switch packet) from postamble RMW (scratch 0xef86f320) before any patch revision.
M3: garble returns without fault => pixel-data path reopened (metadata/stride), DT fix insufficient alone.

This display image has no `su`, so reserve5 capture is expected to be
unavailable unless another root path exists; preserve live sysfs/dmesg
evidence and record the gap either way.
