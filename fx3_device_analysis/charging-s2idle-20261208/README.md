# host-driven s2idle observation — shared capture script

One-shot, host-driven observation of a single `freeze` (s2idle) cycle on the
Find X3. Written for the charging investigation (GENI `-EACCES` retry storm at
the suspend edge) and shared, unmodified in intent, with the freeze investigation.
The copy in this directory is the shared one; the charging run that used it
lives in `../geni-se-resources-eacces-20261208/`.

## What it does

1. Records identity and a baseline on the host: serial, boot id, uptime,
   `/sys/power/state`, `888000.i2c` runtime-PM counters and `/proc/interrupts`.
2. Enables a small ftrace event set (power/rpm/workqueue/i2c, optionally
   display) and clears the trace buffer.
3. Optionally writes one `/dev/kmsg` marker line, so a host trace and a
   reserve5 slot can be aligned by boot id plus monotonic clock.
4. Arms one RTC wake alarm, then runs exactly one `echo freeze > /sys/power/state`,
   with a host-side timeout and a wake-key fallback.
5. Keeps a short post-resume dwell, then reads back the trace and dmesg.
6. An `EXIT` trap disables every event it enabled and clears `tracing_on`,
   including on failure.

All captures are written **on the host**. The device side receives only
volatile writes: tracefs event enables, one RTC wakealarm, one `/sys/power/state`
write, one optional `input keyevent`, one optional `/dev/kmsg` line.

It never writes a partition, `/data`, `/vendor`, `reserve5`, module state,
settings or services, and never reboots or flashes.

## Usage

```sh
fx3_device_analysis/charging-s2idle-20261208/capture-s2idle-once.sh \
  <serial> <out-dir> [--arm=12] [--dwell=20] [--marker=TAG] [--display-events]
```

| Option | Meaning |
| --- | --- |
| `--arm=N` | seconds until the RTC wake alarm (default 12) |
| `--dwell=N` | seconds kept after the cycle before readback (default 20) |
| `--marker=TAG` | one `/dev/kmsg` line `TAG boot=<id> host=<utc>` before the freeze |
| `--display-events` | additionally enable the verified display events: `sde/sde_encoder_underrun`, `sde/sde_evtlog`, `sde/sde_hw_fence_status`, `drm/drm_vblank_event` |
| `--extra-events=LIST` | comma-separated additional `group/event` names, e.g. `arm_smmu/smmu,qrtr/qrtr_ns`; absent names are recorded `MISSING` |

Example, with the alignment marker and display events:

```sh
fx3_device_analysis/charging-s2idle-20261208/capture-s2idle-once.sh \
  7f95dee9 /tmp/fx3-s2idle-run --arm=15 --dwell=30 \
  --marker=FX3_S2IDLE_PROBE --display-events
```

## Output

| File | Content |
| --- | --- |
| `identity.txt` | serial, boot id, uptime, host UTC, adb state |
| `baseline-before.txt`, `baseline-after.txt` | PM counters, interrupts, tracing state |
| `events-1.txt`, `events-0.txt` (via trap) | which events existed and were enabled / `MISSING` |
| `trigger.txt` | wake epoch, arm/dwell, marker, suspend return code |
| `trace.txt` | the ftrace buffer |
| `dmesg-follow.txt`, `dmesg-final.txt` | live follow and final ring |
| `summary.txt` | counts: `turning SE resources`, negative `rpm_return_int`, `-13`, suspend entries |

## Known limits

- Event names differ between kernels; anything absent is recorded `MISSING`
  rather than silently skipped.
- The event set can materially change timing. Do not compare failure rates
  between instrumented and uninstrumented runs.
- A suspend that never returns leaves the run unfinished; the host timeout
  stops the client, the trace stays on the device, and the first partial
  output is kept.
- The `--display-events` list was verified on the device on 2026-12-08: `sde`
  exposes `sde_encoder_underrun`, `sde_evtlog`, `sde_hw_fence_status` (among
  11 events) and `drm` exposes `drm_vblank_event`. **There is no `dsi` trace
  group on this tree**, so any `dsi/*` request is recorded `MISSING`.
- Other groups present on this kernel and useful for suspend work: `devfreq`,
  `interconnect`, `clk`, `clk_gdsc`, `rpmh`, `iommu`, `arm_smmu`, `qrtr`,
  `rproc_qcom`. Pass them with `--extra-events=`.

## Provenance

Extracted from the charging thread's discriminator run
(`../geni-se-resources-eacces-20261208/capture-geni-pm-once.sh`, executed once
as `coordinator-run-02`). This copy adds option parsing, the optional
`/dev/kmsg` alignment marker, an optional display event group, and a
`summary.txt` counter block.
