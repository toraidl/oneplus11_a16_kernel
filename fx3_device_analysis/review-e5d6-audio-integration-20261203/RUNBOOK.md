# E5D6-audio runbook (planned one-shot; no boot authorized by this spec)

No boot is authorized until a built image ships with its own
image-specific `ALLOW_RUN`. When it does, the operator reviews
`STOP_ALL_TESTS`, stock #155 identity, and recovery first. One
temporary `fastboot boot` per image hash; the runner refuses a second
attempt for the same hash. No partition writes, ever.

## Phase 0 — preconditions (host, 8T path)

- Stock identity pre-check passes (`PEDM00/OP4E5D`, stock #155 hash
  recorded in the run log); post-run identity must return to stock.
- Stage the image + runner on the rooted 8T host at
  `/data/local/tmp/fx3-e5d6/` with the same names.
- Watchdog: host runner `WATCHDOG_S=90` (trimmed from E5D4's 130;
  M1 completes in <100 ms post-gate, 70 s ADB window is the bound).

## Phase 1 — kernel markers (dmesg, candidate boot ID, raw kernel timestamps)

Expected, in order (FAIL = stop, preserve ring, report first missing):

1. `glink_hold gate=start lpass freq=` + `gate=armed lpass ch=IPCRTR/APR …`
   (hold infrastructure alive). No `fifo_throttle` / `rxd_throttle` lines
   may appear — their absence is the strip proof.
2. `listener_match txn=N …` (first audio listener entered the FIFO).
3. `pdr_listener_result result=0 … state=0x1FFFFFFF origin=remote` +
   `pdr_state … state=UP ispdup=1` (M1, same as E5D4 run 1).
4. `apr_allow reason=listener+6s …` ~6 s after the listener outcome,
   then post-gate APR CORE `rc=0`.
5. `pd-mapper` spawn via mechanism (c) helper (pid, PPID 1, alive).

PASS/FAIL: all five present with ZERO APR DATA before the listener
outcome (`pdr_listener_wait` line) = PASS, continue to Phase 2.
Any APR DATA before the outcome, or no `listener_match` by the 30 s
cap (`reason=cap-30s-no-listener`), = FAIL with the first-missing-stage
rule (same decision table as E5D4 REPORT.md).

## Phase 2 — daemon handoff (logcat + kmsg, userspace)

Expected, in order:

1. `vendor.pd_mapper` / `vendor.adsprpcd` service registered
   (class main reached — impossible on E5D4; this is the full-boot
   payoff marker).
2. `vendor.adsprpcd_audiopd` INIT TX followed by INIT RX.
3. `audiopd` process present; APR CORE RX delivered to userspace
   (first CORE round trip beyond the kernel `rc=0`).
4. `vendor.audio-hal` service registered; `audioserver` running.

PASS/FAIL per marker; a stall at (1) re-opens the
vold/keystore2/class-main investigation (full-boot regression, not an
audio-kernel issue). A stall at (2)/(3) with kernel M1 green isolates
to the ADSP/audiopd firmware handshake.

## Phase 3 — Audio HAL + playback smoke (only after Phase 2 green)

1. `/proc/asound/cards` must list `kona-mtp-snd-card` (after vendor
   DLKM staging, Phase 4 — order matters: card appears only with
   rebuilt 960-ABI DLKMs loaded).
2. Speaker test tone (tinyalsa `tinyplay` or HAL test path): audible
   tone = PASS; silent with no error = FAIL (record HAL return code).
3. Mic record smoke (`tinycap` short capture, non-zero bytes) = PASS.

## Phase 4 — vendor DLKM staging (prerequisite for Phase 3.1)

Rebuilt 27 DLKMs (REPORT.md §6) pushed via ADB to a staging dir,
`insmod` in `modules.dep` order. Stock 896-ABI binaries must FAIL
with the `this_module_size=896 expected=960` rejection (sanity that
the running kernel is the 5.15 integration kernel); rebuilt binaries
must load with zero `__versions` complaints. `kona-mtp-snd-card`
probe + non-empty `/proc/asound/cards` = PASS.

## Phase 5 — recovery (mandatory)

Watchdog or `adb reboot` returns the phone to stock #155; record
post-run stock identity hash; preserve first-run dmesg/logcat before
any reboot. One-shot rule: no second boot of the same image hash
without a new reviewed `ALLOW_RUN`.
