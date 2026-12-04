# v2.2 first-boot capture checklist

Offline package only. This checklist is for the separately authorized device run. No phone was accessed while producing v2.2. Preserve one run's first captures and use a unique host output directory.

## Before boot

- Confirm serial, model PEDM00, boot slot, and stock build. Start continuous `/dev/kmsg` capture as the first successful ADB action and retain the original stream through W3.
- Remove stale trigger files before boot and confirm both paths are absent:
  - `/data/local/tmp/fx3_adsp_start`
  - `/data/local/tmp/fx3_populate_start`
- The start trigger accepts only a regular file containing exactly `start\n`. The independent population trigger accepts only a regular file containing exactly `populate\n`. Each is unlinked before its one allowed action.

## W0 and W1: both gates closed

- **W0, T+5–6 seconds:** capture identity, `/proc/uptime`, boot ID, the first 60 `dmesg` lines, full `dmesg`, boot-completed state, remoteproc name/state/firmware, PAS and q6v5 trace attributes, and `/dev/fx3-e5bq-diag.txt`. Confirm both trigger files are absent and no `start_write_enter`, `populate_gate_open`, `populate_enter`, or `populate_return` marker exists.
- **W1, T+20 seconds:** repeat uptime, boot ID, remoteproc/PAS/q6v5 state, firmware path, audio card/PCM, APR/rpmsg/audio platform devices, display/KGSL state, boot-completed state, helper diagnostics, and both trigger-file checks. Save and hash the W0/W1 files before opening either gate. Confirm the start result is `not_sent` and population has no open/enter/return marker.

## Start ADSP once, keep population closed

- After W1 is saved and hashed, create the one-shot start trigger:

  ```sh
  adb -s "$SERIAL" shell "printf 'start\\n' > /data/local/tmp/fx3_adsp_start"
  ```

- v2.1 start semantics are retained: 100 ms polling, the 6-second start floor, and a T+44-second cutoff. The helper consumes/unlinks the file before one write attempt. Its detached observer is capped at 8 seconds; a stuck write stays in the detached worker and is not retried.
- After `start_trigger_consumed` and the start result appear, but **before creating the population trigger**, capture and hash remoteproc state, PAS/q6v5 traces, GLINK/IPCRTR/QRTR state, helper diagnostics, the kmsg stream position/snapshot, and confirm `/data/local/tmp/fx3_populate_start` remains absent. This is the post-start, population-closed checkpoint.

## Open population once

- Only after that checkpoint is saved and hashed, create the independent trigger:

  ```sh
  adb -s "$SERIAL" shell "printf 'populate\\n' > /data/local/tmp/fx3_populate_start"
  ```

- The detached helper polls every 100 ms for up to 130 seconds, accepts only the exact regular-file contents, and unlinks it before writing `open\n` once to `/sys/module/q6_dlkm/parameters/fx3_populate_gate`. If the module parameter is not available within 10 seconds after consumption, or the trigger is absent/invalid, the gate remains closed. The kernel gate latch itself accepts one write only.
- The Q6 APR probe schedules delayed work and returns immediately. Its worker checks the one-shot latch before ADSP readiness and `of_platform_populate()`, polling every 500 ms for up to 150 seconds from probe. With no request, it logs a closed fallback and never populates. After a request, it still waits for ADSP-UP before entering population.
- Capture and retain `FX3E5D9 populate_gate_open`, `populate_enter`, and `populate_return rc=...` with `adsp_up` values. The detached helper mirrors those printk records from its independent `/dev/kmsg` read cursor into `/dev/fx3-e5bq-diag.txt`; it does not consume the external kmsg stream. Also capture q6core AVS readiness, APR service probe IDs/results, SoundWire master/slave binding, audio devices, and GLINK/PDR `apr_hold`, `apr_allow`, and `audio_pd_up` records.

## W2 and W3

- **W2, T+85 seconds:** capture uptime, boot ID, boot-completed state, both trigger paths, helper diagnostics, remoteproc/PAS/q6v5, APR/rpmsg, q6core AVS, APR services, SoundWire, audio cards/PCM, display/KGSL state, relevant processes, logcat, and a dmesg snapshot. Copy each capture to a new host file and hash it.
- **W3, T+165 seconds:** repeat W2 and capture the final helper diagnostics and kmsg. The existing watchdog deadline remains T+180 seconds. Do not infer a successful boot from USB enumeration alone. Preserve first-run files unchanged.

## After recovery: pstore and reserve evidence

- Record post-recovery identity/build first. Copy each `/sys/fs/pstore/*` entry individually, preserving names and raw bytes; hash the copies.
- Record the reserve partition mappings before reading:

  ```sh
  adb -s "$SERIAL" shell 'ls -l /dev/block/by-name/oplusreserve2 /dev/block/by-name/oplusreserve5 /dev/block/bootdevice/by-name/oplusreserve2 /dev/block/bootdevice/by-name/oplusreserve5 2>&1'
  ```

- With the run's authorized root shell, copy `oplusreserve2` and `oplusreserve5` to unique on-device temporary files, compute on-device hashes, pull each raw file, and verify host hashes. Record exact partition path, byte count, hash, and boot identity. Never overwrite earlier dumps.
- Validate reserve5 geometry, boot-count chronology, slot/release, and active-record boundary before searching strings. Correlate the E5D9V22 helper records, populate markers, watchdog, start/PAS, APR, lockup, panic, Oops, BUG, and call-trace records. Preserve raw evidence even if parsing fails.
