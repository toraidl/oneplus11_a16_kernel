# E5D9-audio runbook v3 (planned one-shot; NO boot authorized by this spec)

No boot is authorized until a built image ships with its own
image-specific `ALLOW_RUN`. When it does, the operator reviews
`STOP_ALL_TESTS`, stock #155 identity, and recovery first. One
temporary `fastboot boot` per image hash; the runner refuses a second
attempt for the same hash. No partition writes, ever.

MANDATORY PRECONDITION (this line only): the E5D9 candidate currently
on the device overnight must be cleared FIRST — force-reboot to stock
#155 and record the stock identity hash BEFORE any audio boot is even
considered (see ALLOW_RUN). The falsification run (Phase F) is
mandatory before any hold promotion.

## Phase F — falsification (FIRST, on the corrected 93-module base)

Two arms, everything else fixed (firmware/modules/mapper/trace).
Both arms run the SAME modules; the ONLY difference is the module
parameter:

- Arm H (hold-enabled): `fx3_e5d9_hold_bypass=0` (default).
- Arm O (open control): `fx3_e5d9_hold_bypass=1` — the hold is
  skipped while ALL instrumentation stays identical
  (`gate=start/armed`, `listener_first`, `rxd_first`,
  `first_frame_tx`, `apr_hold … bypass=1`). The arms differ by one
  knob, never by firmware, modules, or trace.

Record per arm (all mandatory observables; a missing row is scored
below, never silently passed): first-APR frame identity
(dst/op/token/len from `apr_hold`), FIFO occupancy proxy (`avail_b`)
and mailbox submit rc (`tx_rc` from `first_frame_tx`), listener txn
(`listener_first`), UP event (path/state/gen/origin from the
`FX3E5D9 audio_pd_up` + `apr_allow` pair), release reason, retry
evidence (`apr_resume` with `matched=1` or `queued=1`), and the
first-unread frame identity around any stall.

Decision table (first matching row wins):

1. Arm O reaches UP after APR DATA already crossed ⇒ the hold as
   specified is unnecessary. Redesign; do NOT ship the hold.
2. First APR pins the FIFO (repeated `apr_hold` with flat `avail_b`
   and no `tx_rc`) while arm H drains ⇒ the stall is below GLINK.
   Capture IPCC submit + receiver IRQ/dispatch if firmware telemetry
   exposes them; if that telemetry does not exist, score the
   IRQ/dispatch row INCONCLUSIVE (never a pass) and escalate to
   mailbox/IRQ, not to a longer hold.
3. Arm H stalls on a different first-unread frame (op/token/len not
   matching arm O's first frame) ⇒ follow that frame; the specified
   hold gates the wrong thing.
4. APR-first entry / late or missing notifier / failed listener
   registration / timeout without APR caller / SSR re-entry ⇒ FAIL
   the hold arm with the first-missing-stage line below. Row 4 is
   void unless an APR caller is present in the trace (a timeout with
   no `apr_hold` at all is a producer absence, not a hold verdict).
   The evidence (not the gate) decides the next step.
5. `fx3_e5d9_up_delay_ms` stays 0 unless matched arms prove UP alone
   insufficient (UP asserted, same-identity APR still lost without a
   short delay, and the delayed re-run of the SAME identity drains).
   A delayed-vs-undelayed comparison on different frames is void. No
   proof, no delay.

First-missing-stage lines: no `gate=start` ⇒ LPASS edge missing
(check the DT edge label — HOLD keys on `lpass`); `armed` without
the IPCRTR + apr_audio_svc channels ⇒ channel set wrong;
`listener_first` missing by 30 s cap ⇒ listener path broken (NOT a
release failure); UP event missing ⇒ PDR/notifier path broken;
`apr_allow` without a preceding validated UP ⇒ release integrity
failure, FAIL the image; `reason=timeout-no-up` ⇒ UP path failed,
FAIL the hold (evidence, not a release); `ssr_reset` without
re-validation ⇒ FAIL; any `audio_pd_up_stale` /
`audio_pd_up_sender_mismatch` line ⇒ generation/sender discipline
working as designed — follow the generations before re-running.

## Phase 0 — preconditions (host, 8T path)

- Stock identity pre-check passes (PEDM00/OP4E5D, stock #155 hash
  recorded in the run log — AFTER the overnight E5D9 candidate is
  cleared by force-reboot); post-run identity must return to stock.
- Stage the image + runner on the rooted 8T host at
  `/data/local/tmp/fx3-e5d9/` with the same names.
- Watchdog: host runner `WATCHDOG_S=90` (M1 completes in <100 ms
  post-gate; 70 s ADB window is the evidence bound).

## Phase 1 — kernel markers (dmesg, candidate boot ID, raw kernel timestamps)

Expected, in order (FAIL = stop, preserve ring, report first missing):

1. `glink_hold gate=start lpass gen=0 bypass=0` + `gate=armed lpass
   ch=IPCRTR/apr_audio_svc …` (hold infrastructure alive). No
   `fifo_throttle` / `rxd_throttle` / `adsprpc_throttle` /
   `FX3E5D1` / `fx3_e5d4_` lines may appear — their absence is the
   strip proof.
2. `listener_first txn=N …` (correlation only; NOT the release).
3. Validated UP: `FX3E5D9 audio_pd_up` (pdr side, with gen+origin)
   immediately followed by `apr_allow reason=remote-up hold=H gen=G`
   (glink side). `reason=timeout-no-up` = FAIL (UP path broken).
4. Retry evidence: `apr_resume … matched=1` for the held identities
   (caller-driven retry through the open gate), then post-gate APR
   CORE answered `rc=0` with resumed-caller identity (which caller,
   which op/token — must match the deferred records).
5. `pd-mapper` spawn via mechanism (c) helper (pid, PPID 1, alive).

PASS = all five with ZERO APR DATA before the UP event; any APR DATA
before UP, `apr_allow` without a preceding validated UP, or an
`audio_pd_up_sender_mismatch` storm with no matching notifier = FAIL
with the Phase F decision table.

## Phase 2 — daemon handoff (logcat + kmsg, userspace)

Expected, in order:

1. `vendor.pd_mapper` / `vendor.adsprpcd` service registered
   (class main reached — impossible on E5D4; this is the full-boot
   payoff marker). Stall here re-opens the
   vold/keystore2/class-main investigation (full-boot regression,
   not an audio-kernel issue). Record the mapper acceptance (a)
   below; if the mapper PID's comm/cmdline is not the stock daemon
   path, STOP — the helper overwrote the firmware path.
2. `vendor.adsprpcd_audiopd` INIT TX followed by INIT RX, same PID
   — record (b) below. Kernel `q6core_rx` alone is NOT (b).
3. `vendor.audio-hal` service registered; `audioserver` running —
   record the HAL-early-open flag for Phase 3 ordering.

Acceptance records (all three required, same boot):

- (a) Mapper + QRTR: ONE `pd-mapper` PID (mechanism-c helper, PPID
  1) + QRTR endpoint `0x40` + PDR notifier 74 + bounded listener
  correlation result + `ispdup=1` + class-main evidence. Numbers are
  audit anchors; the runner records actuals and FAILs on unexplained
  deviation.
- (b) audiopd handoff: init-managed `/vendor/bin/adsprpcd audiopd`
  PID + fd (via `/proc`), `init_enter` (comm=adsprpcd),
  process-group TX→RX by ctx/session, `retval=0`,
  `static_init_done proc=audiopd rc=0`. The record is incomplete
  without the userspace RX side.
- (c) Audio path: loaded DLKM cohort + ALSA card + declared audio
  HAL instance + active route + audible playback + recording
  (`tinyplay`/`tinycap` acceptable). Stock daemon/card references:
  `review-e5bq-audio-pd-20261203/stock-readonly-evidence.txt`,
  `REPORT.md` (audiopd `rc=0`, `kona-mtp-snd-card`).

## Phase 3 — vendor DLKM staging (prerequisite for card probe)

Rebuilt DLKMs (REPORT.md §8 set, count set at build time) pushed via
ADB to a staging dir, `insmod` in `modules.dep` order — the 31 stock
`audio_*.ko` names from the init-list closure plus `audio_mbhc`,
`audio_swr_ctrl`, `audio_wcd9xxx` resolve as deps. Stock 896-ABI
binaries must FAIL with the `this_module_size` rejection (sanity
that the running kernel is the 5.15 integration kernel); rebuilt
binaries load with zero `__versions` complaints. Per module: insmod
return + driver bind + deferred-probe resolution +
controls/PCMs. `kona-mtp-snd-card` probe + non-empty
`/proc/asound/cards` = PASS. Stage BEFORE HAL acceptance; carry the
Phase 2 HAL-early-open flag into the run log.

## Phase 4 — Audio HAL + playback/record (only after Phase 2–3 green)

1. `/proc/asound/cards` lists `kona-mtp-snd-card`.
2. Speaker test tone (`tinyplay` or HAL test path): audible = PASS;
   silent with no error = FAIL (record HAL return code). If the HAL
   was already open in Phase 2, the route setup must be re-done
   against the staged DLKMs, not the pre-existing instance.
3. Mic record (`tinycap` short capture, non-zero bytes, REAL mic
   path — not loopback) = PASS.

## Phase 5 — recovery (mandatory)

Watchdog or `adb reboot` returns the phone to stock #155; record
post-run stock identity hash; preserve first-run dmesg/logcat
before any reboot. One-shot rule: no second boot of the same image
hash without a new reviewed `ALLOW_RUN`.
