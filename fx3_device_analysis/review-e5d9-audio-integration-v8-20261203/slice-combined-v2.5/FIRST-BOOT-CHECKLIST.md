# v2.5 first-boot capture checklist (START-only, populate CLOSED)

Offline plan only. One temporary authorized boot of the v2.5 candidate,
**one** START, population gate **closed for the entire run**. No flash;
stock build #155 remains the tested recovery baseline. Preserve every first
capture unchanged in a new host directory; never overwrite a capture.

Candidate: `boot.img` SHA-256
`e393ff16460d64ceae1b554e3d86e33fcd7466c38d31dadf6741d1eb3f9dd337`.

**Pre-boot CFI proof is REQUIRED and CLOSED:** do not boot unless
`verify.sh` (llvm-objdump CFI gate) has passed on the exact staged
`ko/q6_dlkm.ko` and `pack-combined.py --verify` shows
`0xa6ff7d7aa39faa30` bound to probe/remove `.cfi_jt` and
`0xd0150f4c9621c42a` bound to callback `.cfi_jt` with shadow IDs absent.
Record the gate output hash before proceeding.

## Pre-boot: stock verify and both triggers absent

Record before booting the candidate:

- Serial `7f95dee9`; model PEDM00 / SM8250; active slot; stock build
  **#155**; stock `boot_completed=1`; host UTC time and host ADB/fastboot
  identity.
- Reviewed stock recovery path available and tested; the exact v2.5 file
  that will be temporarily booted is the hash above (verify on host).
- On the stock boot, remove stale triggers and confirm **both are absent**:
  - `/data/local/tmp/fx3_adsp_start`
  - `/data/local/tmp/fx3_populate_start`
- Confirm the 96 MiB boot partition plan is a **temporary boot only**; do
  not flash, do not change slot/vbmeta/verity.

## First ADB action: dense dmesg snapshots (`/dev/kmsg` denied for shell)

Both prior runs saw `Permission denied` on `/dev/kmsg` from shell, so:

1. Attempt a retained `/dev/kmsg` stream (authorized root reader) into a
   new host file, but **expect denial**; record the exact error.
2. Primary capture is **dense bounded `dmesg` snapshots** (W0/W1/S1–S4/T+85/
   140/165) plus a kernel-logger-active check (`logcat -b kernel`/logger
   status). Verify each snapshot grows and contains current boot lines
   (record line count/offset and a known early line) before proceeding.
3. Never proceed as if a retained kmsg stream existed when it does not;
   record the fallback explicitly for every phase.

## W0 at T+5–7 s (both gates closed)

Capture and hash:

- Identity/build, boot ID, `/proc/uptime`, first 60 `dmesg` lines and full
  `dmesg`.
- `boot_completed` state, helper diagnostics `/dev/fx3-e5bq-diag.txt`,
  logger status.
- Firmware path and filesystem mount state; remoteproc name/state/firmware;
  PAS and q6v5 trace attributes (ADSP must not be started yet).
- Both trigger paths absent; no `start_trigger_consumed`,
  `start_write_enter`, `populate_gate_open`, `populate_enter`, or
  `populate_return` marker.

## W1 seal at T+20 s (both gates closed)

Repeat W0 (uptime, boot ID, dmesg snapshot, diag, logger, firmware,
PAS/remoteproc, both trigger paths) into new files and hash them before
proceeding.

- Confirm the start result is `not_sent` and no start marker exists before
  the window.
- Confirm no populate marker exists and
  `/data/local/tmp/fx3_populate_start` is absent.
- Confirm the shell is alive, a heartbeat/uptime sample increases, and both
  gates are still closed. Save and hash W0/W1 before any trigger.

## ONE atomic-rename START at ~T+39–40 s

Only after W1 is saved and hashed, and only inside the window (hard cutoff
T+44 s). Use an atomic rename so the helper never observes a partial write:

```sh
adb -s 7f95dee9 shell "printf 'start\n' > /data/local/tmp/.fx3_adsp_start.tmp && mv /data/local/tmp/.fx3_adsp_start.tmp /data/local/tmp/fx3_adsp_start"
```

- The final file must contain exactly 6 bytes: `start` plus `\n`. The
  helper unlinks it before its one write attempt; the start observer is
  capped at 8 s. Do not create it twice and do not issue a second start.
- **A missed window means leave both gates closed for the rest of the run.**
  Do not retry late.
- Keep `/data/local/tmp/fx3_populate_start` absent at all times. Population
  is not part of this run.

## Post-START captures at +1 s, +5 s, +15 s, +35 s (S1–S4)

At each point (S1…S4), save a new capture with host timestamp and on-device
uptime:

- Shell alive + heartbeat; boot ID unchanged.
- `start_trigger_consumed`, start result/preflight, `start_write_enter`/
  write result and the detached observer outcome.
- Remoteproc/PAS/q6v5 state transitions; GLINK `rproc_start`,
  `glink_announce_done`, `apr_hold`/`apr_allow` markers.
- **S1–S2 must show:** `rx_open fastrpcglink-apps-dsp` + `fastrpc_rpmsg_probe`,
  `rx_open/tx_open apr_audio_svc`, **all 9** `Adding APR dev:
  aprsvc:apr-service:4:{3,4,7,8,9,10,11,12,13}` **and all 9**
  `q6_apr_probe svc_id={3,4,7,8,9,10,11,12,13} domain_id=4`, then
  `APR channel=apr_audio_svc domain=4 pdr=none` +
  `glink_rpmsg_open apr_audio_svc rc=0`.
- **S2–S4 must show PDR lifecycle:** `pdr_indication`, `audio_pd_up`,
  `apr_allow`, `pdr_state UP ispdup=1`, `Indication ack sent`.
- **Sysfs readbacks at S2 and S4 with driver-link checks:** `aprbus`
  (9 entries bound) and `rpmsg` readbacks; every APR service `driver` link
  must point at the expected driver.
- PDR result/callback records, explicitly including `pdr_listener_send`,
  `pdr_listener_result` (`result`, `error`, `state_valid`, `state`,
  `origin`) and `pdr_listener path=… state=… rc=…`.
- Confirm `/data/local/tmp/fx3_populate_start` remains absent and no
  populate marker appears.
- **Acceptance:** shell + heartbeat alive past START+35 s with the APR and
  PDR markers above present. Anything less is not acceptance.

## Late checkpoints: T+85, T+140, T+165

- **T+85 s:** full snapshot — identity/uptime, boot ID, boot_completed,
  both trigger paths, helper diagnostics, remoteproc/PAS/q6v5, GLINK/APR
  traffic, PDR result/callbacks, q6core readiness, display/KGSL state,
  relevant processes, `dmesg` and `logcat`. Hash each new file.
- **T+140 s:** repeat. This is the last checkpoint before the helper's
  population monitor/closed-timeout branch may itself query CORE readiness,
  so capture APR traffic and q6core readiness around this sample; note that
  any late APR traffic can come from the timeout branch even with
  population closed.
- **T+165 s:** repeat and close the latch observation. Confirm
  `/data/local/tmp/fx3_populate_start` is still absent and
  `populate_gate_open`/`populate_enter`/`populate_return` never appeared.
  The existing watchdog deadline is T+180 s; note any late sample may carry
  the population worker's closed-timeout branch traffic. Do not create the
  population trigger to “clean up” or “test” anything.

## Liveness loss and recovery

- On liveness loss, immediately record host timestamp, USB device state,
  ADB/fastboot failure text, and the last captured dmesg offset; do not
  loop resets.
- Use the reviewed stock recovery path; verify stock identity/build (#155)
  and `boot_completed=1` before any further action.
- Before the next boot, preserve and hash raw evidence first:
  - **pstore:** copy each `/sys/fs/pstore/*` entry individually as raw
    bytes, preserving names, and hash each copy.
  - **reserves:** map `/dev/block/by-name/oplusreserve2` and
    `oplusreserve5` (and bootdevice paths), copy each to a unique
    on-device temporary file, hash on-device, pull the raw file, verify
    the host hash, and record exact path, byte count, hash and boot
    identity. Never overwrite an earlier dump.
- Validate reserve5 geometry, boot-count chronology, slot/release and the
  active-record boundary before searching strings; correlate the E5D9V22
  helper records, `q6_apr_probe`/`Adding APR dev` markers, start/PAS, APR,
  PDR, watchdog, lockup/panic/Oops/BUG and call traces. A missing tail is
  **inconclusive**, not success. Preserve raw evidence even if parsing
  fails.
- Stop after this single run. No second START, no population trigger, no
  flash.
