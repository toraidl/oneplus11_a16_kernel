# v2.3 first-boot capture checklist (SOL schedule)

Offline plan only. One temporary authorized boot of the v2.3 candidate, **one** START, population gate **closed for the entire run**. No flash; stock build #155 remains the tested recovery baseline. Preserve every first capture unchanged in a new host directory; never overwrite a capture.

Candidate: `boot.img` SHA-256 `7915b85d92f97416f1f636613dbe62102b769851217dfb6ca9d5b7999c540af6`.

## Pre-boot: stock verify and both triggers absent

Record before booting the candidate:

- Serial `7f95dee9`; model PEDM00 / SM8250; active slot; stock build **#155**; stock `boot_completed=1`; host UTC time and host ADB/fastboot identity.
- Reviewed stock recovery path available and tested; the exact v2.3 file that will be temporarily booted is the hash above (verify on host).
- On the stock boot, remove stale triggers and confirm **both are absent**:
  - `/data/local/tmp/fx3_adsp_start`
  - `/data/local/tmp/fx3_populate_start`
- Confirm the 96 MiB boot partition plan is a **temporary boot only**; do not flash, do not change slot/vbmeta/verity.

## First ADB action: retained kmsg reader, VERIFY it reads

Hang-B's shell reader failed with `Permission denied`, so arming is not enough:

1. Start a retained `/dev/kmsg` stream (authorized root reader) into a new host file and leave it open for the whole run.
2. **Verify the reader actually reads**: the capture file must grow and contain current boot lines (record line count/offset and a known early line) before W0. Record the reader's identity/permission path.
3. If a root `/dev/kmsg` reader is unavailable or still `Permission denied`, fall back to **bounded `dmesg`** plus a kernel-logger-active check (`logcat -b kernel`/logger status). Record the fallback explicitly; do not proceed as if a retained stream existed.

## W0 at T+5–7 s (both gates closed)

Capture and hash:

- Identity/build, boot ID, `/proc/uptime`, first 60 `dmesg` lines and full `dmesg`.
- `boot_completed` state, helper diagnostics `/dev/fx3-e5bq-diag.txt`, logger/kmsg-reader status.
- Firmware path and filesystem mount state; remoteproc name/state/firmware; PAS and q6v5 trace attributes (ADSP must not be started yet).
- Both trigger paths absent; no `start_trigger_consumed`, `start_write_enter`, `populate_gate_open`, `populate_enter`, or `populate_return` marker.

## W1 seal at T+20 s and W2 seal at T+30 s

At each seal, repeat W0 (uptime, boot ID, dmesg snapshot, diag, logger, firmware, PAS/remoteproc, both trigger paths) into new files and hash them before proceeding.

- Confirm the start result is `not_sent` and no start marker exists before the window.
- Confirm no populate marker exists and `/data/local/tmp/fx3_populate_start` is absent.
- At the T+30 s seal, confirm the shell is alive, a heartbeat/uptime sample increases, and both gates are still closed. Save and hash W0/W1/W2 before any trigger.

## ONE exact 6-byte START at ~T+39–40 s

Only after W2 is saved and hashed, and only inside the window (hard cutoff T+44 s):

```sh
adb -s 7f95dee9 shell "printf 'start\n' > /data/local/tmp/fx3_adsp_start"
```

- The file must contain exactly 6 bytes: `start` plus `\n`. The helper unlinks it before its one write attempt; the start observer is capped at 8 s. Do not create it twice and do not issue a second start write.
- **A missed window means leave both gates closed for the rest of the run.** Do not retry late.
- Keep `/data/local/tmp/fx3_populate_start` absent at all times. Population is not part of this run.

## Post-START captures at +1 s, +5 s, +15 s, +35 s

At each point (S1…S4), save a new capture with host timestamp and on-device uptime:

- Shell alive + heartbeat; boot ID unchanged; kmsg stream position.
- `start_trigger_consumed`, start result/preflight, `start_write_enter`/write result and the detached observer outcome.
- Remoteproc/PAS/q6v5 state transitions; GLINK `rproc_start`, `glink_announce_done`, `apr_hold`/`apr_allow` markers.
- PDR result/callback records, explicitly including `pdr_listener_send`, `pdr_listener_result` (`result`, `error`, `state_valid`, `state`, `origin`) and `pdr_listener path=… state=… rc=…`.
- **Fix marker**: record whether `FX3E5D9 pdr_uninit_ignored service=avs/audio state=0x7fffffff` appears. If it appears, confirm that no framework DOWN/`NO_SERVICE` latch follows from that callback and that the shell/heartbeat survive. If it never appears, record that the UNINIT hypothesis was **not exercised**; do not score a surviving boot as confirmation.
- Confirm `/data/local/tmp/fx3_populate_start` remains absent and no populate marker appears.

## Late checkpoints: T+85, T+140, T+165

- **T+85 s:** full snapshot — identity/uptime, boot ID, boot_completed, both trigger paths, helper diagnostics, remoteproc/PAS/q6v5, GLINK/APR traffic, PDR result/callbacks, q6core readiness, display/KGSL state, relevant processes, `dmesg` and `logcat`. Hash each new file.
- **T+140 s:** repeat. This is the last checkpoint before the helper's population monitor/closed-timeout branch may itself query CORE readiness (`q6-apr-compat.c:412`), so capture APR traffic and q6core readiness around this sample; note that any late APR traffic can come from the timeout branch even with population closed.
- **T+165 s:** repeat and close the latch observation. Confirm `/data/local/tmp/fx3_populate_start` is still absent and `populate_gate_open`/`populate_enter`/`populate_return` never appeared. The existing watchdog deadline is T+180 s; note any late sample may carry the population worker's closed-timeout branch traffic. Do not create the population trigger to “clean up” or “test” anything.

## Liveness loss and recovery

- On liveness loss, immediately record host timestamp, USB device state, ADB/fastboot failure text, and the last captured kmsg offset; do not loop resets.
- Use the reviewed stock recovery path; verify stock identity/build (#155) and `boot_completed=1` before any further action.
- Before the next boot, preserve and hash raw evidence first:
  - **pstore:** copy each `/sys/fs/pstore/*` entry individually as raw bytes, preserving names, and hash each copy.
  - **reserves:** map `/dev/block/by-name/oplusreserve2` and `oplusreserve5` (and bootdevice paths), copy each to a unique on-device temporary file, hash on-device, pull the raw file, verify the host hash, and record exact path, byte count, hash and boot identity. Never overwrite an earlier dump.
- Validate reserve5 geometry, boot-count chronology, slot/release and the active-record boundary before searching strings; correlate the E5D9V22 helper records, PDR `pdr_uninit_ignored` marker (if any), start/PAS, APR, watchdog, lockup/panic/Oops/BUG and call traces. Preserve raw evidence even if parsing fails.
- Stop after this single run. No second START, no population trigger, no flash.
