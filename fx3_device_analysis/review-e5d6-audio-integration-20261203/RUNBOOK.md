# E5D6-audio runbook v2 (planned one-shot; NO boot authorized by this spec)

No boot is authorized until a built image ships with its own
image-specific `ALLOW_RUN`. When it does, the operator reviews
`STOP_ALL_TESTS`, stock #155 identity, and recovery first. One
temporary `fastboot boot` per image hash; the runner refuses a second
attempt for the same hash. No partition writes, ever.

## Phase F — falsification (FIRST, on the corrected 93-module base)

Two arms, everything else fixed (firmware/modules/mapper/trace):

- Arm H (hold-enabled): v2 diagnostic hold active.
- Arm O (open control): APR fully enabled from first send — same
  firmware/modules/mapper/trace, hold compiled OUT (or
  `fx3_e5d6_defer_ms=0` + gate pre-opened at build; the arm must be
  a matched control, not a different image family).

Record per arm: first-APR frame identity (dst/op/token), listener
txn, UP event (path/state/origin), release reason, resumed-caller
evidence (post-gate APR `rc=0` + which caller), rpos/first-unread
frame, IPCC submit + receiver IRQ/dispatch around the stall.

Decision table (first matching row wins):

1. Arm O reaches UP after APR DATA already crossed => the hold as
   specified is unnecessary. Redesign; do NOT ship v2.
2. First APR pins `rpos` while arm H drains => the stall is below
   GLINK. Capture IPCC submit + receiver IRQ/dispatch; escalate to
   mailbox/IRQ, not a longer hold.
3. Arm H stalls on a different first unread frame => follow that
   frame; the specified hold gates the wrong thing.
4. APR-first entry / late or missing notifier / failed listener
   registration / timeout with no APR caller / SSR re-entry =>
   FAIL the hold arm with the first-missing-stage line below; the
   evidence (not the gate) decides the next step.
5. `fx3_e5d6_up_delay_ms` stays 0 unless matched arms prove UP alone
   insufficient (UP asserted, APR still lost without a short
   delay). No proof, no delay.

First-missing-stage lines: no `gate=start` => LPASS edge missing;
`armed` without 3 channels (IPCRTR + apr_audio_svc + SSR) =>
channel set wrong; `listener_first` missing by 30 s cap =>
listener path broken (NOT a release failure); UP event missing =>
PDR/notifier path broken; `apr_allow` without prior UP event =>
release integrity failure, FAIL the image; `ssr_reset` without
re-validation => FAIL.

## Phase 0 — preconditions (host, 8T path)

- Stock identity pre-check passes (PEDM00/OP4E5D, stock #155 hash
  recorded in the run log); post-run identity must return to stock.
- Stage the image + runner on the rooted 8T host at
  `/data/local/tmp/fx3-e5d6/` with the same names.
- Watchdog: host runner `WATCHDOG_S=90` (M1 completes in <100 ms
  post-gate; 70 s ADB window is the evidence bound).

## Phase 1 — kernel markers (dmesg, candidate boot ID, raw kernel timestamps)

Expected, in order (FAIL = stop, preserve ring, report first missing):

1. `glink_hold gate=start lpass … gen=0` + `gate=armed lpass
   ch=IPCRTR/apr_audio_svc …` (hold infrastructure alive). No
   `fifo_throttle` / `rxd_throttle` / `adsprpc_throttle` /
   `FX3E5D1` / `fx3_e5d4_` lines may appear — their absence is the
   strip proof.
2. `listener_first txn=N …` (correlation only; NOT the release).
3. Validated UP: `FX3E5D6 audio_pd_up` path (pdr side) immediately
   followed by `apr_allow reason=remote-up hold=H gen=G` (glink
   side). `reason=timeout-no-up` = FAIL (UP path broken).
4. Post-gate APR CORE answered `rc=0` with resumed-caller identity
   (which caller, which op/token — matches the deferred records).
5. `pd-mapper` spawn via mechanism (c) helper (pid, PPID 1, alive).

PASS = all five with ZERO APR DATA before the UP event; any APR
DATA before UP, or `allow` without a preceding validated UP, =
FAIL with the Phase F decision table.

## Phase 2 — daemon handoff (logcat + kmsg, userspace)

Expected, in order:

1. `vendor.pd_mapper` / `vendor.adsprpcd` service registered
   (class main reached — impossible on E5D4; this is the full-boot
   payoff marker). Stall here re-opens the
   vold/keystore2/class-main investigation (full-boot regression,
   not an audio-kernel issue).
2. `vendor.adsprpcd_audiopd` INIT TX followed by INIT RX, same PID.
3. `audiopd` process present; APR CORE RX delivered to userspace
   (first CORE round trip beyond the kernel `rc=0`).
4. `vendor.audio-hal` service registered; `audioserver` running.

Record per the (a)/(b) acceptance records (REPORT.md §7): mapper
PID + QRTR `0x40` endpoint + notifier 74 + listener result +
`ispdup=1` + class-main (a); audiopd PID + fd + `init_enter` +
TX→RX by ctx/session + `retval=0` + `static_init_done
proc=audiopd rc=0` (b). Kernel `q6core_rx` alone is NOT (b).

## Phase 3 — vendor DLKM staging (prerequisite for card probe)

Rebuilt DLKMs (REPORT.md §8 set, count set at build time) pushed via
ADB to a staging dir, `insmod` in `modules.dep` order. Stock
896-ABI binaries must FAIL with the `this_module_size` rejection
(sanity that the running kernel is the 5.15 integration kernel);
rebuilt binaries load with zero `__versions` complaints. Per module:
insmod return + driver bind + deferred-probe resolution +
controls/PCMs. `kona-mtp-snd-card` probe + non-empty
`/proc/asound/cards` = PASS.

## Phase 4 — Audio HAL + playback/record (only after Phase 2–3 green)

1. `/proc/asound/cards` lists `kona-mtp-snd-card`.
2. Speaker test tone (`tinyplay` or HAL test path): audible = PASS;
   silent with no error = FAIL (record HAL return code).
3. Mic record (`tinycap` short capture, non-zero bytes) = PASS.

## Phase 5 — recovery (mandatory)

Watchdog or `adb reboot` returns the phone to stock #155; record
post-run stock identity hash; preserve first-run dmesg/logcat
before any reboot. One-shot rule: no second boot of the same image
hash without a new reviewed `ALLOW_RUN`.
