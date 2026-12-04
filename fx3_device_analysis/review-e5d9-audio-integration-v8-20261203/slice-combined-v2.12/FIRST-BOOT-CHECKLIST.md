# v2.12 two-step staged Bolero test

One separately authorized temporary boot. Verify `boot.img` against
`boot.img.sha256` and run `./verify.sh` before touching the device. Confirm the
connected Find X3 is serial `7f95dee9` (PEDM00 / SM8250), record the active
slot, and confirm the stock #155 recovery path. Preserve every first capture
and keep single-run authorization discipline.

## Step 1: Pre-plant START, boot candidate, trigger POPULATE live

1. From the verified stock boot, clear stale trigger files and pre-plant ONLY
   `/data/local/tmp/fx3_adsp_start` via same-directory atomic rename (`start\n`,
   6 bytes). Confirm `/data/local/tmp/fx3_populate_start` and
   `/data/local/tmp/fx3_bolero_release` are both absent.
2. Temporarily boot `slice-combined-v2.12/boot.img` once. Record candidate
   boot ID, device uptime, USB state, and initial kmsg/sysfs snapshots.
3. Confirm START was consumed, ADSP rproc is running, all 9 APR service devices
   are bound to `q6-apr-client-compat`, both APR/QRTR channels are present, and
   `audio_pd_up` / `apr_allow reason=remote-up` are observed in this boot.
4. While the candidate is live and within the populate window, submit POPULATE
   once via atomic rename (no root required):

   ```sh
   adb -s 7f95dee9 shell '
     set -e
     cat /proc/uptime
     printf "populate\n" > /data/local/tmp/.fx3_populate_start.tmp
     mv /data/local/tmp/.fx3_populate_start.tmp /data/local/tmp/fx3_populate_start
   '
   ```

## Preconditions REQUIRED before Step 2 (Bolero release)

Do NOT create `/data/local/tmp/fx3_bolero_release` until ALL of the following
are confirmed in the same candidate boot:

1. **Outer population returned `rc=0` and all direct children paired.** Confirm
   `phase_outer_populate_return rc=0`, `FX3E5D9 populate_return rc=0`,
   `q6core_nested_populate_return rc=0`, all 11 q6core direct-child enter/exit
   pairs (or present `/sys/bus/platform/devices` direct children with zero
   macro devices yet), `phase_bolero_held`, and `phase_gate_armed outer_rc=0`.
   (These are also latched to dedicated write-once `FX3EVN01` pages 422..427
   outside the rings so they survive main-ring freeze and shutdown traffic.)
2. **Fresh same-boot liveness while Bolero is held.** Record two consecutive
   shell samples after outer return with the same `/proc/sys/kernel/random/boot_id`
   and strictly increasing `/proc/uptime`, confirming the system remains
   serviceable while Bolero child creation is held.

## Step 2: One-shot Bolero release (same boot, unprivileged shell)

Once both preconditions are verified, create `/data/local/tmp/fx3_bolero_release`
**once** via atomic rename. `/init`'s root-side release helper polls this path
every 100 ms, verifies `/sys/module/bolero_cdc_dlkm/parameters/fx3_bolero_gate`
reads `armed`, writes `"release"`, unlinks the request file, and records
`phase_release_requested` and `phase_release_done` into kmsg and the durable
`FX3EVN01` event area.

```sh
adb -s 7f95dee9 shell '
  set -e
  cat /proc/uptime
  printf "release\n" > /data/local/tmp/.fx3_bolero_release.tmp
  mv /data/local/tmp/.fx3_bolero_release.tmp /data/local/tmp/fx3_bolero_release
'
```

Confirm the request file is unlinked within ~1 s (indicating `/init` consumed
it). Do NOT recreate the file if the transport drops; `/init` is strictly
one-shot per boot.

## Explicit outcome mapping

1. **Problem before release** (device becomes unserviceable or fails before
   `/data/local/tmp/fx3_bolero_release` is created; durable `FX3EVN01` shows
   no `phase_release_requested` / `phase_gate_open` / `phase_bolero_queue`):
   - **Verdict:** the Bolero child-creation branch was NOT involved in that
     failure. Inspect the last populated `FX3EVN01` slot (`0..5`) and main/ckp
     records.
2. **Problem after release** (durable `FX3EVN01` confirms
   `phase_outer_populate_return rc=0`, `phase_gate_armed`, `phase_release_requested`,
   and `phase_release_done` / `phase_gate_open`, then the device becomes
   unserviceable):
   - **Verdict:** the failure is inside the Bolero child-creation branch itself
     (independent of startup overlap with the outer populate pass). Localize
     the exact failing boundary from `FX3EVN01` slots `9..23`:
     - `bolero_queue` -> `bolero_entry` -> `macro_registered id=0..3`
     - `swr_clock_req stage=enter` vs `stage=return` (check signed `rc=`)
     - `swr_first_reg_access stage=enter` vs `stage=return` (check `dev=`, `route=`, `rc=`)
     - `swr_ahb_status` and `phase_stall_or_probe_error`.
3. **Survival through both steps** (durable `FX3EVN01` confirms
   `phase_outer_populate_return rc=0`, `phase_release_done write_rc=0 gate_after=released`,
   `phase_gate_open swr_probes=9`, `phase_bolero_return rc=0`,
   `phase_populate_done`, plus continued same-boot liveness):
   - **Verdict:** startup-ordering / overlap hazard between the outer populate
     pass and Bolero async child creation is confirmed; the Bolero branch
     succeeds once serialized after outer return. Additionally check
     `/proc/asound/cards`, `/proc/asound/pcm`, and `sys.boot_completed`.

## Recovery and immediate reserve pull

After reboot or stock #155 recovery, pull the 2 MiB tail of `oplusreserve5`
(64 MiB partition, offset 62 MiB) **immediately** before further boot noise,
hash it, and parse it with `slice-combined-v2.12/tools/parse_reserve5_v26.py`:

```sh
python3 slice-combined-v2.12/tools/parse_reserve5_v26.py \
  <captured-tail-or-raw> --outdir <parsed-dir> --stem reserve5-v212
```

Inspect `durable_events` and `durable_event_summary` in `reserve5-v212-report.json`
and `channel=="durable_event"` entries in `reserve5-v212-records.jsonl` first;
they are immune to both main-ring freeze and shutdown checkpoint wrap.
