# v2.7 first-boot capture checklist — EARLY schedule, one START, one populate

Offline plan only. One temporary authorized boot of the v2.7 diagnostic
candidate; **one** START, **one** populate trigger, and populate only if the
persistent checkpoint channel is proven working first. No flash; stock build
#155 remains the tested recovery baseline. Preserve every first capture
unchanged in a new host directory; never overwrite a capture.

Candidate: `boot.img` SHA-256
`df17aa57ec7811423a19ad50a72f783f70d9e0b8ae352269bac53b6542ea10c8`
(95,809,536 B; 4,853,760 B below the 96 MiB boot partition).

Delta vs v2.6: only `/init` and `lib/modules/5.15/q6_dlkm.ko` changed. Image
`94c4cc16…3ef53`, DTB `8f5378f8…5dfae`, bootconfig, CFI bindings, gates,
watchdog, firmware, all other modules and load order are unchanged. Populate
is the **only** new runtime variable; the v2.7 additions are observers.

## Pre-boot gate (CLOSED until all items are recorded)

1. `verify.sh` PASS on this exact directory, including the LLVM CFI gate and
   the v2.7 capture-retention gate. Record the output SHA-256.
2. `pack-combined-v27.py --verify` PASS: Image byte-identical to v2.6/pinned
   E5D9 (`94c4cc16`), DTB identical (`8f5378f8`), bootconfig identical,
   ramdisk delta exactly `init` + `q6_dlkm.ko`, module delta exactly
   `q6_dlkm.ko`.
3. CFI: `0xa6ff7d7aa39faa30` bound to the q6_apr probe/remove `.cfi_jt`
   (2 entries) and `0xd0150f4c9621c42a` bound to the q6_apr callback
   `.cfi_jt`; shadow IDs absent (`logs/cfi-check-v27.txt`).
4. `/init` contains `FX3CKP01`, `FX3HBT01`, the `FX3E5BQ dev_open
   comm=sscrpcd` filter and the `FX3E5D9 populate_enter` latch.
   `q6_dlkm.ko` contains `FX3E5D9 q6core_child_enter name=` and
   `FX3E5D9 q6core_child_exit name=` in addition to every v2.6 marker.
5. Offline gate RESULT PASS (0 unresolved) and the capture proof PASS
   (recorded 69k-line flood + 520-record synthetic stream + 11 child enters +
   non-FX3 WARN/oops + interrupted tail write; sscrpcd excluded; CRC/boot-ID
   binding intact).
6. `ALLOW_RUN` names this image hash, the serial and the host-key hash.
   If any item is missing, **do not boot**.

## Pre-boot: stock verify and both triggers absent

Record before booting the candidate:

- Serial `7f95dee9`; model PEDM00 / SM8250; active slot; stock build
  **#155**; stock `boot_completed=1`; host UTC time and host ADB/fastboot
  identity; vbmeta `unlocked`.
- Reviewed stock recovery path available and tested; the exact v2.7 file that
  will be temporarily booted is the hash above (verify on host first).
- On the stock boot, remove stale triggers and confirm **both absent**:
  - `/data/local/tmp/fx3_adsp_start`
  - `/data/local/tmp/fx3_populate_start`
- Confirm temporary boot only: no flash, no slot/vbmeta/verity change, no
  userdata wipe. `oplusreserve5` is 64 MiB; the v2.7 tail is at 62 MiB
  (2 MiB), marker page at 64 MiB−4 KiB.

## W0 at T+5–7 s (both gates closed)

Capture and hash in a new run directory:

- Identity/build, boot ID, `/proc/uptime`, top of `dmesg` and full `dmesg`,
  `logcat -b kernel`, `boot_completed`, helper diagnostics
  `/dev/fx3-e5bq-diag.txt`.
- Firmware path, `/vendor/firmware_mnt` mount state, remoteproc ADSP
  name/state, PAS/q6v5 parameters (ADSP must not be started).
- Both trigger paths absent; no `start_trigger_consumed`,
  `populate_setter_accept`, `populate_gate_open`, `populate_enter`.
- **Checkpoint channel first read (2 MiB tail only):**

```sh
adb -s 7f95dee9 exec-out su -c \
 'dd if=/dev/block/by-name/oplusreserve5 bs=1048576 skip=62 count=2 2>/dev/null' \
 > W0-tail.bin
sha256sum W0-tail.bin
python3 tools/parse_reserve5_v26.py W0-tail.bin --outdir W0-parse --stem W0
```

Accept W0 if `FX3E4LG1` header CRC is valid with the current `boot_magic`, and
`FX3HBT01` is `valid` within ~10 s of the sample. Record
`checkpoint_summary.valid` (may be 0 this early; heartbeat is the channel proof
at W0).

## Sealed W1 at T+15–20 s (both gates closed; channel must WORK)

Repeat W0 into new files (uptime, boot ID, dmesg, logcat, diag, firmware,
PAS/remoteproc, both trigger paths, 2 MiB tail + parse). Hash everything before
proceeding.

- Confirm no start/populate marker; both triggers absent.
- Confirm shell alive, a heartbeat/uptime sample increases, both gates closed.
- Confirm `FX3HBT01` `t_ms` advanced and its `boot_magic` still matches the
  header.
- **Require at least one valid non-heartbeat checkpoint** (normally the
  helper's `FX3SEL … helper_start` line; a `FX3E5D9` line also counts) with
  the current boot magic, plus a valid marker page. If the header/heartbeat
  page reads torn because the live writer is mid-page, re-pull the 2 MiB tail
  once and re-parse before deciding.
- **If W1 channel verification fails, populate stays CLOSED and the run is a
  gate failure.** Continue captures only; do not START.

## Recheck and ONE atomic-rename START at T+20–25 s (hard cutoff T+44 s)

Only after W1 is saved and hashed. The helper's START poll ends at +44 s, and
the USB/ADB link has dropped around +10 s in earlier runs, so the absence
checks, the atomic rename and the readback must be **one** adb shell command —
never a second round-trip after the trigger:

```sh
adb -s 7f95dee9 shell 'set -e
  test ! -e /data/local/tmp/fx3_populate_start
  test ! -e /data/local/tmp/fx3_adsp_start
  printf "start\n" > /data/local/tmp/.fx3_adsp_start.tmp
  mv /data/local/tmp/.fx3_adsp_start.tmp /data/local/tmp/fx3_adsp_start
  wc -c /data/local/tmp/fx3_adsp_start'
```

- Final file exactly 6 bytes `start\n`; the helper unlinks it before its one
  observer write. Never create it twice.
- A missed window means leave both gates closed for the rest of the run.
- Keep `/data/local/tmp/fx3_populate_start` absent through S1.

## S1 at T+24–30 s (START evidence + gate proof)

Save a new capture with host timestamp and on-device uptime:

- Shell alive + heartbeat; boot ID unchanged.
- `start_trigger_consumed`, preflight/observer result, `start_write_enter` /
  write result.
- Remoteproc/PAS/q6v5 transitions; GLINK `rproc_start`,
  `glink_announce_done`, `apr_hold`/`apr_allow`.
- **Both RPMSG channels:** `rx_open fastrpcglink-apps-dsp` +
  `fastrpc_rpmsg_probe`, and `rx_open`/`tx_open apr_audio_svc` +
  `glink_rpmsg_open apr_audio_svc rc=0`.
- **All 9** `Adding APR dev: aprsvc:apr-service:4:{3,4,7,8,9,10,11,12,13}`
  and all 9 `q6_apr_probe svc_id=… domain_id=4`; sysfs driver links for all 9
  APR services point at `q6-apr-client-compat`.
- PDR lifecycle: `pdr_indication`, `audio_pd_up`, `apr_allow`,
  `pdr_state UP`, indication ack.
- **Checkpoint channel VERIFIED WORKING again (mandatory):** pull/parse the
  2 MiB tail as in W1. Require `checkpoint_summary.valid >= 1`, the current
  `boot_magic`, a fresh `FX3HBT01` and a valid marker page. Save the tail,
  parser JSON and hash.
- Confirm `/data/local/tmp/fx3_populate_start` absent and no populate marker.
- **If S1 is not green, populate stays CLOSED.**

## The single populate window at T+30–40 s

Preconditions: S1 PASS (9 driver links + UP/allow + both RPMSG), checkpoint
channel fresh at T+29, shell/heartbeat alive, populate trigger still absent,
and this is the **only** new variable in the run. Take a final tail+parse
sample immediately before the window.

One atomic rename, one 9-byte file, no retry:

```sh
adb -s 7f95dee9 shell 'set -e
  test ! -e /data/local/tmp/fx3_populate_start
  printf "populate\n" > /data/local/tmp/.fx3_populate_start.tmp
  mv /data/local/tmp/.fx3_populate_start.tmp /data/local/tmp/fx3_populate_start
  wc -c /data/local/tmp/fx3_populate_start'
```

## S2 at T+31–45 s: dense snapshots + optional dmesg -w

The proven primary channel is **dense repeated `dmesg` snapshots** (the wedge
is ~0.1 s after nested entry; the checkpoint ring keeps the newest 64 selected
lines):

```sh
for i in $(seq -w 1 40); do
  adb -s 7f95dee9 exec-out dmesg > S2-dmesg-$i.txt 2> S2-err-$i.txt || break
  sleep 0.25
done
```

Optional secondary only: `adb -s 7f95dee9 shell 'dmesg -w' | tee
S2-dmesg-w.log`. Toybox may dump existing dmesg and exit instead of following;
do not treat a short/absent stream as a failure of the image.

Also pull/parse the 2 MiB tail at T+32, +35, +40 and +45 into new files.

Expected marker chain (in order):

`populate_trigger_consumed` → `populate_gate_request_sent` →
`FX3E5D9 populate_setter_accept` → `FX3E5D9 populate_latch_consumed` (before
the first readiness) → `core_send opcode=0x1290c` → `core_send_rc` →
`core_wait_rc` → `core_reply` → `populate_gate_open` → `populate_enter` →
`populate_of_entry` → `q6core_probe avs_up rc=0 state=5` →
`q6core_nested_populate_enter` → **`q6core_child_enter name=<child>`** →
`q6core_child_exit name=<child> dev=1 rc=0` for each completed child →
the wedge child's `q6core_child_enter` with **no matching exit** →
any post-latch non-FX3 `WARNING`/`Oops`/`SError`/`CFI`/`Call trace`/`pc :`/
`lr :`/register dump → no `q6core_nested_populate_return`.

Read the result:

- `populate_enter` + no `populate_of_entry` → hang before/at the nested call.
- `q6core_child_enter name=X` + no `q6core_child_exit name=X` → **child X is
  the wedge**; this is the primary v2.7 answer. Record X's compatible string
  and the trailing non-FX3 fault dump.
- `q6core_nested_populate_return` appears, then a non-FX3 oops/async fault →
  the populate returned and the fault is asynchronous; the latch still
  retains it because it is after `populate_enter`.
- 11 enters + 10 exits is the complete-child case with the last child
  faulting; fewer enters means the wedge is earlier and the missing exit
  identifies it.
- sscrpcd `dev_open` lines are deliberately absent from the checkpoint ring;
  their presence would indicate a filter failure, not useful evidence.
- Preserve the first failing sample; do not rerun populate, do not retry the
  trigger, do not create a second file.

## W2 at T+50–60 s and W3 at T+100–120 s

- Repeat identity/uptime/boot ID, full dmesg + `logcat -b kernel`, helper
  diagnostics, remoteproc/PAS, GLINK/APR, PDR, driver links, processes,
  display/KGSL state. Hash every file.
- Parse the 2 MiB tail at each point; record checkpoint/heartbeat seqs,
  `blocks_written`, `lost_count`, `disk_frozen`, `ckp_write_errors`.
- W3 is the last routine sample. The helper watchdog deadline is T+180 s;
  late traffic may come from helper timeout branches. Do not create any
  trigger to “clean up” or “test”.

## Liveness loss and recovery

- On loss of shell/USB, immediately record host timestamp, USB state,
  ADB/fastboot error text, and the last successful dmesg offset/tail parse.
  Do not loop resets.
- Recover through the reviewed stock path; verify stock identity/build #155
  and `boot_completed=1` before any further action.
- Before the next boot, preserve raw evidence first:
  - **pstore:** copy each `/sys/fs/pstore/*` entry individually as raw bytes,
    keep names, hash each copy.
  - **reserves:** map `oplusreserve5` (and `oplusreserve2` if relevant), copy
    the full 64 MiB and the 2 MiB tail to unique on-device names, hash
    on-device, pull, verify host hash, record byte count/path/boot ID.
  - Parse the full image with `tools/parse_reserve5_v26.py`; the v2.7
    checkpoint ring and `FX3HBT01` are designed to survive
    `DISK_FROZEN_FULL`. A missing tail is **inconclusive**, not success.
- Stop after this single run. No second START, no second populate, no flash.

## Acceptance

PASS only if all of: v2.7 image hash verified; pre-boot gates green; W0/W1
sealed with both triggers absent and the W1 checkpoint channel proven working;
one START at T+20–25 s; S1 shows both RPMSG, 9 driver links and UP/allow; one
populate at T+30–40 s with the request→setter→latch→CORE→nested-enter→
per-child enter/exit chain captured (or a precise missing boundary), including
any post-latch non-FX3 fault; W2/W3 preserved; shell/USB liveness recorded
independently. Populate is the only new variable.
