# v2.11 staged Bolero test

One separately authorized temporary boot. Verify the candidate against
`boot.img.sha256` and run `./verify.sh`. Record both results in a fresh
host capture directory. Verify the connected Find X3 is serial `7f95dee9`,
PEDM00 / SM8250, record the active slot and confirm the stock #155 recovery
path before booting. Preserve each first capture. Keep the existing STOP
and single-run authorization discipline.

## START, then live POPULATE

1. From the verified stock boot, remove stale trigger files and pre-plant
   only `/data/local/tmp/fx3_adsp_start` via same-directory atomic rename.
   The payload is `start\n` (6 bytes). Verify
   `/data/local/tmp/fx3_populate_start` is absent. There is no Bolero trigger
   file.
2. Temporarily boot the verified image once. Record candidate boot ID,
   device uptime, USB state and kmsg snapshots. Verify the sysctl confirmation
   before POPULATE. Expect the hung-task timeout readback to be 10 seconds.
3. Confirm START has been consumed, rproc is running, the nine APR services
   bind to `q6-apr-client-compat`, both APR/QRTR channels are present and
   `audio_pd_up` / `apr_allow reason=remote-up` are observed in this boot.
   Confirm `/sys/module/bolero_cdc_dlkm/parameters/fx3_bolero_gate` reads
   `closed`. If the gate cannot be read, keep POPULATE closed.
4. While this boot is live and within the existing populate window, submit
   the original request once with an atomic rename. Save device uptime and
   the command status in the capture.

   ```sh
   adb -s 7f95dee9 shell su -c '
     set -e
     cat /proc/uptime
     printf "populate\n" > /data/local/tmp/.fx3_populate_start.tmp
     mv /data/local/tmp/.fx3_populate_start.tmp /data/local/tmp/fx3_populate_start
   '
   ```

## Two preconditions before Bolero release

1. **Outer return and correct direct-child progress.** In this boot's kmsg,
   require `phase_outer_populate_return rc=0` and the original caller's
   `FX3E5D9 populate_return rc=0`, with paired enter/exit for the 11 q6core
   direct children and `q6core_nested_populate_return rc=0`. Check that the
   Bolero driver reported `phase_bolero_held` and that its child worker has
   produced neither `phase_bolero_queue` nor `phase_bolero_entry`. Record
   actual driver links separately from OF return values. If trace loss
   prevents checking these boundaries, leave the gate held.
2. **Fresh same-boot liveness while Bolero is held.** After outer return,
   save two successful shell samples with the same candidate boot ID and
   strictly increasing `/proc/uptime`, plus an advancing kernel FX3SEL
   heartbeat. Record the gate as `armed` after outer return and again
   immediately before releasing. Tie these samples to the same boot and
   the outer return timestamp.

If both preconditions are met, use one write and preserve its exit status.
The kernel atomically consumes an armed gate only after registering all
nine SoundWire probes.

```sh
adb -s 7f95dee9 shell su -c '
  set -e
  p=/sys/module/bolero_cdc_dlkm/parameters/fx3_bolero_gate
  test "$(cat "$p")" = armed
  printf "release\n" > "$p"
  cat "$p"
'
```

Readback is `released`. If the transport drops during the write, treat its
status as unknown until a same-boot gate record is recovered. Keep the first
capture and do not resend the write.

## Outcome and recovery

- **Wedge before release.** If the gate has no release/queue evidence and
  the channels agree, the Bolero child worker was unnecessary for this
  failure. Retain the last outer/q6core phase and which channel stopped.
- **Wedge after release.** If outer return and gate open were recorded, the
  nested q6core probe had already returned. Identify the last positive
  boundary in Bolero work, macro registration, SoundWire clock request,
  and the selected first register-read route. Retain both clock and read
  return evidence. Callback read status is unavailable through its u32
  API. On the AHB route, use the inner vote/access markers.
- **Both phases survive.** Require `phase_gate_open swr_probes=9`, Bolero
  queue/entry/return, macro registration, and completed first SoundWire clock
  and register-read pairs for the masters reached. Full candidate acceptance
  additionally requires a Kona ALSA card and PCM in `/proc/asound/cards`
  and `/proc/asound/pcm`, `sys.boot_completed=1`, and continued same-boot
  liveness. Save the card and PCM outputs, property, boot ID and uptime.
- **Probe install error, missing phase evidence or lost authorization.**
  Stop the experiment. Keep the first capture, transport errors and
  gate state. A missing diagnostic record is an inconclusive interval.

On a wedge, preserve the host timeline and first errors. Recover through
the reviewed stock #155 path once. Capture and hash the 2 MiB tail from
stock `oplusreserve5` (64 MiB partition, offset 62 MiB), then run
`tools/parse_reserve5_v26.py` against that tail. Read the JSON/JSONL
checkpoint, marker and heartbeat channels alongside the main text stream.
A `phase_stall` or per-task hung-task trace helps when the logger and
scheduler survive. The helper watchdog has no demonstrated recovery, and
the all-CPU knobs may lack an architecture backtrace hook. Keep STOP and
the raw evidence for the next review.
