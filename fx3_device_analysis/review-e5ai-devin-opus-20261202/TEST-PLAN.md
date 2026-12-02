# E5ai single reviewed boot

Device: Find X3 PEDM00 / OP4E5D. Recovery path: stock 4.19.325-perf+ #155. One `fastboot boot` of the E5ai image only. No flash, no slot/vbmeta/verity change. `STOP_ALL_TESTS` must be absent, or its root cause recorded first.

## What this boot distinguishes

| Hypothesis | Read-out |
|---|---|
| H-mode: the A underflow comes from changing away from the splash mode | `handle DSI FIFO underflow` count between `setcrtc_begin frame=A` and `setcrtc_result`. **0 supports H-mode.** One or more refutes it, or shows it is not the only cause. Also compare the `S0` VCO rate with what the splash mode needs. |
| H-clk: the clock restart at idle exit kills the held DSI PLL | B1 (inside the idle window) shows **no** `PLL turned on…` and no RCG WARN. `S2_idle` shows `dsi0pll_vco_clk prepare≥1` and `state_synced=0`. B2 shows `PLL turned on…` and the RCG WARN in the `crtc_commit` thread. |
| H-esd: the ESD worker races the commit | The WARN stack is `crtc_commit`, B2 finishes before about A + 5 s, and any ESD effect appears separately at `S4` / `vendor_event 0x80000006`. |
| Rank-1 hang path | The guard is verified, and a `wr_ptr`/`kickoff timed out` line appears **without** any `reg-dump logging` line or hang. That proves the guard removed the fatal path. |

Optical endpoint: the splash, then A (vertical bars) very briefly (about 0–100 ms), then B (horizontal reversed bars) held. If B2 succeeds, A appears again at about A + 1.6 s. H-clk predicts B2 fails and B stays on screen. Kernel markers are the fallback.

## Pre-run (stock)

1. Gate the image: run the SOLUTION packaging and readback and `offline-gate.py` PASS. Record the image SHA-256 and write a new `ALLOW_RUN`.
2. Take a **baseline photo**: stock → `reboot bootloader` → photograph the fastboot screen. This tests whether the top band exists without 5.15 (REPORT Q6). Record it, then continue with the run below. Use the bootloader you are already in, or boot stock again; follow the existing runner flow.
3. Camera: frame the whole panel and record **≥120 fps** (slow motion) from fastboot `boot` through 20 s after kernel start. A is expected to be visible for only a few frames.
4. Run stock identity, pre-image reserve5 and pstore as in the E5ag runner. Every adb call has a `timeout` (template below).

## Host command template (every device call is bounded)

```bash
A() { timeout -k 2 "$1" "$ADB" -s "$SER" "${@:2}"; }   # A <sec> <adb args…>
T0=$(date +%s)
timeout 60 "$FB" -s "$FS" boot "$IMG" > "$CAP/fastboot-boot.txt" 2>&1; echo "fb_rc=$?" >> "$CAP/run.log"

# Wait for 5.15 ADB: at most 90 s of 3 s probes.
for i in $(seq 30); do R=$(A 3 shell uname -r 2>/dev/null | tr -d '\r'); case "$R" in 5.15*) break;; esac; sleep 3; done

# Background streams with hard caps (they end on their own).
A 70 exec-out dmesg -w > "$CAP/live-kmsg-stream.txt" 2>&1 &
# Bounded snapshots. Each is one short adb call; never chain long scripts.
A 6 shell 'cat /proc/uptime /proc/sys/kernel/random/boot_id' > "$CAP/id.txt"
A 8 shell 'cat /sys/kernel/debug/clk/clk_summary 2>&1 | grep -E "dsi0|pclk0|byte0|esc0|mdss_mdp_clk"' > "$CAP/clk-summary-1.txt"
A 6 shell 'cat /sys/devices/platform/soc/af00000.qcom,dispcc/state_synced; ls /sys/devices/platform/soc/af00000.qcom,dispcc/ | grep -i consumer' > "$CAP/dispcc-sync.txt" 2>&1
A 6 shell 'cat /sys/kernel/debug/devices_deferred' > "$CAP/deferred.txt" 2>&1
A 6 shell 'grep -h "pin 66 " /sys/kernel/debug/pinctrl/*/pinmux-pins' > "$CAP/te-pinmux.txt" 2>&1
A 6 shell 'grep -E "msm_drm|mdss|dsi|sde" /proc/interrupts' > "$CAP/irq-1.txt" 2>&1
# Polls: every 3 s until uptime 55 s. Each poll is one 6 s-capped call.
for n in $(seq 1 15); do A 6 shell 'cat /proc/uptime; dmesg | grep -aE "FX3SEL E5AI|E5AI_INIT|underflow|PLL turned|rcg didn|wr_ptr|kickoff timed|reg-dump|debug-bus|PANEL_DEAD|panic" | tail -40' > "$CAP/poll-$n.txt" 2>&1 || echo "poll_timeout n=$n" >> "$CAP/run.log"; sleep 3; done
A 8 shell 'dmesg' > "$CAP/live-dmesg-final.txt" 2>&1
A 8 shell 'cat /sys/kernel/debug/clk/clk_summary 2>&1 | grep -E "dsi0|pclk0|byte0|esc0|mdss_mdp_clk"' > "$CAP/clk-summary-2.txt"
A 10 reboot || echo "reboot_timeout" >> "$CAP/run.log"
```

Rules:
- **No unbounded `adb shell`.** No `logcat` dump before the KMS window is over (logcat is not needed for this test).
- No `dumpsys`.

## Hang detection and force-reset path

- **Hang declared** if either:
  - two consecutive bounded calls time out after 5.15 ADB was up; or
  - 5.15 ADB never comes up within 90 s and stock does not return.
- **On hang:**
  1. Stop issuing adb commands. Kill background jobs (`kill %1`).
  2. Log the wall time and the last good poll.
  3. Have the operator force-reset with the reviewed key combination (hold Power + Volume Down until the screen resets, about 10–15 s). Expect the phone to come back to stock #155. If it lands in fastboot, run `fastboot reboot` (bounded `timeout 20`).
  4. Take a photo of the panel at the first bootloader/stock screen (band check).
  5. On stock, acquire reserve5 (post) and pstore exactly as in E5ag, then parse.
  6. Create `STOP_ALL_TESTS` with the root cause before any further run.
- There is no hardware watchdog, so a hang does not recover by itself. Do not wait longer than the 90 s budget before force-resetting.

## Capture list

Raw first captures are preserved; derived files are kept separately:

- `fastboot-boot.txt`, `run.log` with wall times, camera video, and photos (baseline fastboot, end of run, next fastboot).
- `live-kmsg-stream.txt`, polls, `live-dmesg-final.txt`.
- `clk-summary-1/2.txt`, `dispcc-sync.txt`, `deferred.txt`, `te-pinmux.txt`, `irq-1.txt`.
- Post-run on stock: reserve5 image + SHA-256 + parser output (the FX3SEL markers persist immediately even on a hang), and `pstore.tar`.

## Pass / fail / stop

| Outcome | Classification | Next |
|---|---|---|
| `guard_stop no_commit=1` | Inconclusive (safe) | Fix debugfs access, or approve the recovery-event-only guard. |
| Guard verified, A rc=0, **0 underflows**, B1 event, B2 WARN, `S2` VCO held | **PASS: H-mode and H-clk confirmed** | Build K1 (dispcc) for E5aj; repeat the E5ai helper unchanged. |
| Guard verified, A has underflows at the native mode | H-mode refuted | Next look at the DSC/PPS/PHY handoff at the first commit; capture `dsi_ctrl`/`dsi_phy` debugfs regs. |
| B1 also shows `PLL turned on…` | B1 missed the idle window (check `since_a_ms`, A `dur_ms`), or H-clk is wrong | Read the `S1` clock counts. |
| `S2` shows `vco prepare=0` but B2 still WARNs | Hold-state refuted | Look for another holder (`clk_summary` consumers). |
| Any `reg-dump logging`/`debug-bus logging`/`Kernel panic` line | **FAIL: guard ineffective** | STOP. |
| Hard hang | **FAIL** | Force reset, recover evidence, STOP. Record whether the last persisted FX3SEL marker came before or after B2. |
| Stock does not return after force reset | Recovery incident | Use the existing stock #155 recovery procedure. Never change slots/vbmeta without explicit approval. |

Do not repeat this image automatically. One reviewed run per image; first-run evidence is never overwritten.
