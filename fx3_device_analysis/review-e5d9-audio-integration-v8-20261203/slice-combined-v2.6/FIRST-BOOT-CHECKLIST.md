# v2.6 first-boot capture checklist — START, checkpoint gate, ONE populate

Offline plan only. One temporary authorized boot of the v2.6 candidate; **one**
START; **one** populate trigger at T+102–103 s, and only if the persistent
checkpoint channel is proven working first. No flash; stock build #155 remains
the tested recovery baseline. Preserve every first capture unchanged in a new
host directory; never overwrite a capture.

Candidate: `boot.img` SHA-256
`6ce2d22d3e692c3c63c5efddcac7761d8841c245ff17bccf6f044d3a5d3a51a8`
(95,813,632 B).

## Pre-boot gate (CLOSED until all four are recorded)

1. `verify.sh` PASS on this exact directory, including the LLVM CFI gate and
   the capture-retention gate. Record the output SHA-256.
2. `pack-combined-v26.py --verify` shows
   `0xa6ff7d7aa39faa30` bound to probe/remove `.cfi_jt`,
   `0xd0150f4c9621c42a` bound to callback `.cfi_jt`, shadow IDs absent.
3. `/init` contains `FX3CKP01`/`FX3HBT01`; `q6_dlkm.ko` contains every
   `FX3E5D9` marker; Image is still `94c4cc16…3ef53`.
4. `ALLOW_RUN` names this image hash, the serial and the host-key hash.
   If any item is missing, **do not boot**.

## Pre-boot: stock verify and both triggers absent

Record before booting the candidate:

- Serial `7f95dee9`; model PEDM00 / SM8250; active slot; stock build
  **#155**; stock `boot_completed=1`; host UTC time and host ADB/fastboot
  identity; vbmeta `unlocked`.
- Reviewed stock recovery path available and tested; the exact v2.6 file that
  will be temporarily booted is the hash above (verify on host first).
- On the stock boot, remove stale triggers and confirm **both are absent**:
  - `/data/local/tmp/fx3_adsp_start`
  - `/data/local/tmp/fx3_populate_start`
- Confirm this is a **temporary boot only**: no flash, no slot/vbmeta/verity
  change, no userdata wipe. `oplusreserve5` is 64 MiB; the v2.6 tail is at
  62 MiB (2 MiB), marker page at 64 MiB−4 KiB.

## W0 at T+5–7 s (both gates closed)

Capture and hash in a new run directory:

- Identity/build, boot ID, `/proc/uptime`, top of `dmesg` and full `dmesg`,
  `logcat -b kernel`, `boot_completed`, helper diagnostics
  `/dev/fx3-e5bq-diag.txt`.
- Firmware path (`firmware_class.path`), `/vendor/firmware_mnt` mount state,
  remoteproc ADSP name/state, PAS/q6v5 parameters (ADSP must not be started).
- Both trigger paths absent; no `start_trigger_consumed`,
  `populate_setter_accept`, `populate_gate_open`, `populate_enter`,
  `populate_return` marker.
- **Checkpoint channel first read (2 MiB tail only):**

```sh
adb -s 7f95dee9 exec-out su -c \
 'dd if=/dev/block/by-name/oplusreserve5 bs=1048576 skip=62 count=2 2>/dev/null' \
 > W0-tail.bin
sha256sum W0-tail.bin
python3 tools/parse_reserve5_v26.py W0-tail.bin --outdir W0-parse --stem W0
```

Accept W0 if the parser reports a valid `FX3E4LG1` header with the current
`boot_magic`, and `FX3HBT01` appears as `valid` within ~10 s of the sample.
Record `checkpoint_summary.valid` (may be 0 this early; heartbeat is the
channel proof at W0).

## Sealed W1 at T+20–25 s (both gates closed)

Repeat W0 into new files (uptime, boot ID, dmesg, logcat, diag, firmware,
PAS/remoteproc, both trigger paths, 2 MiB tail + parse). Hash everything
before proceeding.

- Confirm no start marker and no populate marker; both triggers absent.
- Confirm shell alive, a heartbeat/uptime sample increases, both gates closed.
- Confirm `FX3HBT01` `t_ms` advanced and its `boot_magic` still matches.
- **Do not start** while any W0/W1 file is unhashed or the checkpoint read
  fails.

## Recheck and ONE atomic-rename START at T+28–30 s (hard cutoff T+44 s)

Only after W1 is saved and hashed. Use an atomic rename so the helper never
sees a partial file:

```sh
adb -s 7f95dee9 shell \
 "printf 'start\n' > /data/local/tmp/.fx3_adsp_start.tmp && \
  mv /data/local/tmp/.fx3_adsp_start.tmp /data/local/tmp/fx3_adsp_start"
```

- Final file exactly 6 bytes `start\n`; helper unlinks it before its one write
  attempt; observer is capped at 8 s. Never create it twice.
- A missed window means leave both gates closed for the rest of the run.
- Keep `/data/local/tmp/fx3_populate_start` absent through S2.

## S1 at T+34–38 s and S2 at T+42–48 s (START evidence + gate proof)

At each point save a new capture with host timestamp and on-device uptime:

- Shell alive + heartbeat; boot ID unchanged.
- `start_trigger_consumed`, preflight/observer result, `start_write_enter` /
  write result.
- Remoteproc/PAS/q6v5 transitions; GLINK `rproc_start`,
  `glink_announce_done`, `apr_hold`/`apr_allow`.
- **Required in S1–S2:** both RPMSG channels present:
  `rx_open fastrpcglink-apps-dsp` + `fastrpc_rpmsg_probe`, and
  `rx_open`/`tx_open apr_audio_svc` + `glink_rpmsg_open apr_audio_svc rc=0`.
- **All 9** `Adding APR dev: aprsvc:apr-service:4:{3,4,7,8,9,10,11,12,13}`
  and all 9 `q6_apr_probe svc_id=… domain_id=4`; sysfs driver links for all
  9 APR services point at `q6-apr-client-compat`.
- PDR lifecycle: `pdr_indication`, `audio_pd_up`, `apr_allow`,
  `pdr_state UP`, indication ack.
- **Checkpoint channel VERIFIED WORKING (mandatory gate):** pull the 2 MiB
  tail again and parse as in W0. Require:
  - `checkpoint_summary.valid >= 1` with current `boot_magic`;
  - at least one non-heartbeat `FX3` record (e.g. `SDF17_SEEN` or `FX3E5D9`
    line);
  - `FX3HBT01` `state=valid`, `t_ms` within ~10 s of the sample;
  - marker page valid; no torn/foreign page beyond slots not yet written.
    If the header or heartbeat page itself reads torn (live writer), re-pull
    the 2 MiB tail once and re-parse before deciding.
  Save the tail, parser JSON and hash. **If this fails, populate stays
  CLOSED and the run is a gate failure** (continue captures only).
- Confirm `/data/local/tmp/fx3_populate_start` absent and no populate marker.

## The single populate window at T+102–103 s

Preconditions: S1/S2 checkpoint gate PASS; both RPMSG channels; 9 driver
links; remote UP/allow; shell + heartbeat alive at T+100 s; populate trigger
still absent; this is the **only** new variable in the run.

Immediately before the window take a tail+parse sample (T+100) and confirm
the channel is still fresh. Then one atomic rename:

```sh
adb -s 7f95dee9 shell \
 "printf 'populate\n' > /data/local/tmp/.fx3_populate_start.tmp && \
  mv /data/local/tmp/.fx3_populate_start.tmp /data/local/tmp/fx3_populate_start"
```

- Exactly one 9-byte file `populate\n`; helper unlinks it before the one sysfs
  write. Do not create it twice, do not retry.
- Expected marker chain (in order):
  `populate_trigger_consumed` → `populate_gate_request_sent` →
  `FX3E5D9 populate_setter_accept` → `FX3E5D9 populate_latch_consumed`
  (before the first readiness) → `core_send opcode=0x1290c` →
  `core_send_rc` → `core_wait_rc` → `core_reply` → `populate_gate_open` →
  `populate_enter` → `populate_of_entry` → `populate_return rc=<actual>` →
  `populate_adsp_up` → `q6core_probe avs_up` →
  `q6core_nested_populate_enter` → `child_bind svc_id={3,4,7,8,9,10,11,12,13}`
  → `q6core_nested_populate_return`.
- Capture at T+103–105, T+106–108, T+110–115 (W2) and T+150–160 (W3):
  full dmesg/logcat, shell/heartbeat, driver links, and a 2 MiB tail parse.
- Gate decision from the tail:
  - no `populate_setter_accept` → sysfs latch write never reached the module;
  - `latch_consumed` + `core_send` but no `core_wait_rc` → hang in CORE wait;
  - `core_wait_rc` + no `core_reply` → callback/reply boundary;
  - `populate_of_entry` + no `populate_return` → hang **inside**
    `of_platform_populate()`; the immediate rc line is authoritative;
  - `populate_return rc=0` + missing `child_bind` → child driver bind gap.
  Preserve the first failing sample; do not rerun populate.

## W2 (T+110–115 s) and W3 (T+150–160 s)

- Repeat identity/uptime/boot ID, full dmesg + `logcat -b kernel`, helper
  diagnostics, remoteproc/PAS, GLINK/APR, PDR, driver links, processes,
  display/KGSL state. Hash every file.
- Parse the 2 MiB tail at each point; record checkpoint and heartbeat seqs,
  `blocks_written`, `lost_count`, `disk_frozen`, `ckp_write_errors`.
- W3 is the last routine sample. The helper watchdog deadline is T+180 s;
  note that late traffic may come from helper timeout branches. Do not
  create any trigger to “clean up” or “test”.

## Liveness loss and recovery

- On loss of shell/USB, immediately record host timestamp, USB state,
  ADB/fastboot error text, and the last successful dmesg offset/tail parse.
  Do not loop resets.
- Recover through the reviewed stock path; verify stock identity/build #155
  and `boot_completed=1` before any further action.
- Before the next boot, preserve raw evidence first:
  - **pstore:** copy each `/sys/fs/pstore/*` entry individually as raw bytes,
    keep names, hash each copy.
  - **reserves:** map `oplusreserve5` (and `oplusreserve2` if relevant),
    copy the full 64 MiB and the 2 MiB tail to unique on-device names,
    hash on-device, pull, verify host hash, record byte count/path/boot ID.
  - Parse the full image with `tools/parse_reserve5_v26.py`; the checkpoint
    ring and `FX3HBT01` are designed to survive `DISK_FROZEN_FULL`. A missing
    tail is **inconclusive**, not success.
- Stop after this single run. No second START, no second populate, no flash.

## Acceptance

PASS only if all of: v2.6 image hash verified; pre-boot gates green; W0/W1
sealed with both triggers absent; one START at T+28–30 s; S1/S2 show both
RPMSG, 9 driver links, UP/allow and a **verified checkpoint channel**; one
populate at T+102–103 s with the request→setter→latch→CORE→populate→child
chain captured or a precise missing boundary; W2/W3 preserved; shell/USB
liveness recorded independently. Populate is the only new variable.
