# E5D9-audio runbook v4 (planned one-shot; NO boot authorized by this spec)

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

Variant selection (new in v4): the falsification arms are separate PINNED
builds from one source (compile-time arm, no module parameters — the
donor ELF carries none and the audit forbids new imports).  Record the
arm from the image filename + `gate=start` line + SHA256SUMS entry:

- Arm H (hold-enabled): `E5D9-kona-audio-integration.img`
  (`FX3E5D9 arm=hold`, delay 0).
- Arm D (delay): `E5D9-kona-audio-integration-delay.img`
  (`FX3E5D9 arm=hold`, `delay_armed`/`delay_fire` present, 6000 ms).
- Arm O (open control): `E5D9-kona-audio-integration-bypass.img`
  (`FX3E5D9 arm=bypass`, identical instrumentation, no -EAGAIN).

## Phase F — falsification (FIRST, on the corrected 93-module base)

Primary comparison: arm H vs arm O (same firmware/mapper/trace; the ONLY
difference is the baked hold).  Delay comparison: arm H (delay 0) vs arm D
(delay 6000 ms) for decision row 5.

Pre-first-send deadline evidence (v4 P0): the PDR deadline timer is armed
at the notifier transaction (`FX3E5D9 notifier_arrival path=msm/adsp/audio_pd
gen=.. node=.. port=..`), which PRECEDES the first APR send (expected
dmesg order per E5D4 run1: mapper spawn → QRTR locator service 64 →
notifier instance 74 → listener txn → UP; the timer needs no send to fire).

Record per arm (all mandatory observables; a missing row is scored
below, never silently passed): baked arm (`gate=start` line), deadline
arm (`notifier_arrival`), first-APR frame identity (dst/op/token/len from
`apr_hold`), post-intent-selection occupancy (`avail_b`) + intent id
(`iid`) on the SAME line, first-frame attempt (`first_frame_tx` with
`tx_rc` AND `mbox_rc`, logged on ATTEMPT — a failed submit still logs,
with its rc), FIFO write-offset estimate (`rpos`, E5D1 formula), listener
txn (`listener_first`, wire-correlated, success-only), UP event
(`audio_pd_up` + `apr_allow` pair with gen/origin), release reason,
retry evidence (`apr_resume ... matched=1`, emitted ONLY after the
matching frame is submitted, never on gate-open alone), and the
first-unread frame identity around any stall.

Decision table (first matching row wins):

1. Arm O reaches UP after APR DATA already crossed ⇒ the hold as
   specified is unnecessary. Redesign; do NOT ship the hold.
2. First APR pins the FIFO (repeated `apr_hold` with flat `avail_b`
   and no `first_frame_tx`) while arm H drains ⇒ the stall is below GLINK.
   Capture IPCC submit + receiver IRQ/dispatch if firmware telemetry
   exposes them; if that telemetry does not exist, score the
   IRQ/dispatch row INCONCLUSIVE (never a pass) and escalate to
   mailbox/IRQ, not to a longer hold.
3. Arm H stalls on a different first-unread frame (op/token/len not
   matching arm O's first frame) ⇒ follow that frame; the specified
   hold gates the wrong thing.
4. APR-first entry / late or missing notifier / failed listener
   registration / timeout without APR caller / SSR re-entry: each has a
   first-missing-stage line below. Row 4 is void unless an APR caller is
   present in the trace (a timeout with no `apr_hold` at all is a
   producer absence, not a hold verdict). Any of them FAILs the hold arm
   and the evidence (not the gate) decides the next step.
5. `delay` arm (D) vs zero-delay arm (H), SAME first-frame identity: UP
   asserted, zero-delay drains at UP, delay arm holds post-UP frames
   (`apr_hold` continuing after `remote-up`) for the window then drains
   (`delay-elapsed` + `apr_resume matched=1`). The delay demonstrably
   reaches CORE (post-UP holds on CORE frames). A delayed-vs-undelayed
   comparison on different frames is void. No proof, no delay.

First-missing-stage lines: no `gate=start` ⇒ LPASS edge missing
(check the DT edge label — HOLD keys on `lpass`); `armed` without the
IPCRTR + apr_audio_svc channels ⇒ channel set wrong; `notifier_arrival`
missing ⇒ locator/notifier path broken (NOT a release failure);
`listener_first` missing by 30 s cap ⇒ listener path broken (NOT a
release failure); UP event missing ⇒ PDR/notifier path broken;
`apr_allow` without a preceding validated UP ⇒ release integrity
failure, FAIL the image; `reason=timeout-no-up` ⇒ UP path failed,
FAIL the hold (evidence, not a release); `reason=delay-elapsed` on a
zero-delay arm ⇒ wrong variant booted, FAIL the run setup;
`ssr_reset` without re-validation ⇒ FAIL; any `audio_pd_up_stale` /
`audio_pd_up_sender_mismatch` / `audio_pd_peer_mismatch` /
`audio_pd_up_dropped` line ⇒ generation/sender/peer discipline working
as designed — follow the generations before re-running.

## Phase 0 — preconditions (host, 8T path)

- Stock identity pre-check passes (PEDM00/OP4E5D, stock #155 hash
  recorded in the run log — AFTER the overnight E5D9 candidate is
  cleared by force-reboot); post-run identity must return to stock.
- Stage the image + runner on the rooted 8T host at
  `/data/local/tmp/fx3-e5d9/` with the same names. Record the image
  filename (arm) and its SHA256SUMS entry.
- Watchdog: host runner `WATCHDOG_S=90` (M1 completes in <100 ms
  post-gate; 70 s ADB window is the evidence bound).

## Phase 1 — kernel markers (dmesg, candidate boot ID, raw kernel timestamps)

Expected, in order (FAIL = stop, preserve ring, report first missing):

1. `glink_hold gate=start lpass gen=0 FX3E5D9 arm=<hold|bypass>
   timeout_ms=.. delay_ms=..` + `gate=armed lpass ch=IPCRTR/apr_audio_svc
   …` (hold infrastructure alive, arm pinned at load). No
   `fifo_throttle` / `rxd_throttle` / `adsprpc_throttle` /
   `FX3E5D1` / `fx3_e5d4_` lines may appear — their absence is the
   strip proof.
2. `FX3E5D9 notifier_arrival path=msm/adsp/audio_pd gen=.. node=..
   port=..` (deadline armed BEFORE the first APR send).
3. `listener_first txn=N …` (correlation only; NOT the release).
4. Validated UP: `FX3E5D9 audio_pd_up` (pdr side, with gen+origin)
   immediately followed by `apr_allow reason=remote-up hold=H gen=G`
   (glink side). `reason=timeout-no-up` = FAIL (UP path broken);
   on a delay arm, `delay_armed` then `delay-elapsed` then drain.
5. Hold evidence (H/D arms): `apr_hold … avail_b=.. iid=..` for the
   first frames; `first_frame_tx … tx_rc=.. mbox_rc=.. avail_a=..
   rpos=..`; then `apr_resume … matched=1` for the held identities
   (caller-driven retry through the open gate, post-submit only),
   then post-gate APR CORE answered `rc=0` with resumed-caller
   identity (which caller, which op/token — must match the deferred
   records).
6. `pd-mapper` spawn via mechanism (c) helper (pid, PPID 1, alive).

PASS = all six with ZERO APR DATA before the UP event (H/D arms); arm O
is exempt from the hold rows but must emit the IDENTICAL marker set
with `bypass=1`. Any APR DATA before UP (H/D), `apr_allow` without a
preceding validated UP, or an `audio_pd_up_sender_mismatch` storm with
no matching notifier = FAIL with the Phase F decision table.

## Phase 2 — daemon handoff (logcat + kmsg, userspace)

Expected, in order:

1. `vendor.pd_mapper` / `vendor.adsprpcd` service registered
   (class main reached — impossible on E5D4; this is the full-boot
   payoff marker). Stall here re-opens the
   vold/keystore2/class-main investigation (full-boot regression,
   not an audio-kernel issue). Record the mapper acceptance (a)
   below; if the mapper PID's comm/cmdline is not the stock daemon
   path, STOP (helper ownership: the carried `fx3-drm-test` helper
   overwrites the E5D0 firmware path but must preserve the GPU-lookup
   behavior; INIT owns the `pd-mapper` service registration — the
   runner must distinguish "helper staged the firmware" from "init
   registered the service" in the log).
2. `vendor.adsprpcd_audiopd` INIT TX followed by INIT RX, same PID —
   record (b) below. Kernel `q6core_rx` alone is NOT (b): the userspace
   RX side (same PID, fd via `/proc/<pid>/fd`, ctx→session join,
   `retval=0`, `static_init_done proc=audiopd rc=0`) completes the
   record. E5D4 run1 reference: kernel-side `pg_rx` lines (e.g.
   `pg_rx tgid=528 … retval=0`) are necessary but NOT sufficient —
   correlate the PID+fd or FAIL (b).
3. `vendor.audio-hal` service registered; `audioserver` running —
   record the HAL-early-open flag for Phase 3 ordering. Downstream
   symptom reference (audio stack absence blocks system_server):
   E5BH `device-run/soundtrigger.txt` (`Can't find service:
   soundtrigger`) and E5AY logcats (`system_server` pid 1985
   `Could not find android.hardware.soundtrigger3.ISoundTriggerHw`).

Acceptance records (all three required, same boot):

- (a) Mapper + QRTR: ONE `pd-mapper` PID (mechanism-c helper, PPID
  1) + QRTR locator service 64 (`0x40`) + PDR notifier instance 74 +
  `ispdup=1` + class-main evidence. Order pinned BEFORE UP
  (E5D4 run1 `dmesg-mid.txt`: spawn pid 507 at :9580 → locator
  `service=64 instance=257` → `pdr_locate … instance=74` → notifier
  `inst=74` (:9618) → listener txn=0 → UP `state=0x1fffffff`).
  Numbers are audit anchors; the runner records actuals and FAILs on
  unexplained deviation.
- (b) audiopd handoff: init-managed `/vendor/bin/adsprpcd audiopd`
  PID + fd (via `/proc`), `init_enter` (comm=adsprpcd),
  process-group TX→RX by ctx/session join, `retval=0`,
  `static_init_done proc=audiopd rc=0`. The record is incomplete
  without the userspace RX side (kernel `pg_rx`/`q6core_rx` alone
  is NOT (b)).
- (c) Audio path: loaded DLKM cohort + ALSA card + declared audio
  HAL instance + active route + audible playback + REAL mic
  capture with the KNOWN stimulus below. Stock daemon/card
  references: `review-e5bq-audio-pd-20261203/stock-readonly-
  evidence.txt`, `REPORT.md` (audiopd `rc=0`,
  `kona-mtp-snd-card`).

## Phase 3 — vendor DLKM staging (prerequisite for card probe)

Rebuild set (REPORT.md §8 manifest: 31 stock names = 28 init-list +
3 dep-closure, GPR dropped; per-module Kbuild outputs enumerated).
Push via ADB to a staging dir, `insmod` in `modules.dep` order — the
stock `audio_*.ko` closure (28 init names + `audio_mbhc`,
`audio_swr_ctrl`, `audio_wcd9xxx` as deps). Stock 896-ABI binaries
(`this_module` 0x380) must FAIL with the `this_module_size`
rejection on the 960-byte (0x3c0) 5.15 kernel (sanity that the
running kernel is the integration kernel; capture the rejection in
the run log); rebuilt binaries load with zero `__versions`
complaints. Per module: insmod return + driver bind + deferred-probe
resolution + controls/PCMs. `kona-mtp-snd-card` probe + non-empty
`/proc/asound/cards` = PASS. Stage BEFORE HAL acceptance; carry the
Phase 2 HAL-early-open flag into the run log; if the HAL was already
open in Phase 2, the route setup must be re-done against the staged
DLKMs, not the pre-existing instance.

## Phase 4 — Audio HAL + playback/record (only after Phase 2–3 green)

1. `/proc/asound/cards` lists `kona-mtp-snd-card`.
2. Speaker test tone (`tinyplay` or HAL test path): audible = PASS;
   silent with no error = FAIL (record HAL return code).
3. Mic record with the KNOWN acoustic stimulus (no loopback):
   - Stimulus: 1 kHz sine, 80 dB SPL at 10 cm from the handset
     bottom mic, 3 s duration, room noise floor < 40 dB SPL.
   - Capture: `tinycap` 48 kHz/16-bit/mono, 5 s window starting
     1 s before the stimulus.
   - Expected signature: non-zero RMS only during the stimulus
     window; spectral peak at 1 kHz ±2% at least 20 dB above the
     noise floor; no clipping (peak < -3 dBFS). The spectrum check
     runs offline on the pulled WAV. A flat line, a broadband-only
     spectrum, or a peak at the wrong frequency = FAIL (state which),
     not a pass. REAL mic path only — loopback is void.

## Phase 5 — recovery (mandatory)

Watchdog or `adb reboot` returns the phone to stock #155; record
post-run stock identity hash; preserve first-run dmesg/logcat
before any reboot. One-shot rule: no second boot of the same image
hash without a new reviewed `ALLOW_RUN`.
