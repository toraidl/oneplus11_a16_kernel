# E5C0 run 1: boot hang fixed, overlay probe misses (safe no-op)

Image `7f4f37fc0d3539b0c294868309b889b3cfef1388ab5df97e12f447a887418fab`.
Booted once from stock #155 (`271aff74...`); candidate
`5.15.197-o-g5f6c469e916c-dirty` (`8c25ef86...`) lived past 53 s
device uptime with ADB. The +130 s watchdog rebooted and stock #155
(`b8dd1da9...`, boot_completed shown empty at the early poll, kernel
`#155`) returned. No partition was written.

## What passed

- **No first-stage hang.** Unlike E5BY, init proceeded normally past
  3.9 s (`Parsing file /init.qcom.rc...` etc.) and the candidate
  reached ADB with full E5BV-class evidence. The no-fstab-change
  property holds.
- QRTR/IPCRTR binds, APR announce + TX, q6core retries behave exactly
  like E5BV (5 retries by 53 s, all `-110`).

## What failed (the predicted safe no-op)

- The `/init.qcom.rc` probe **misses after switch_root**:
  `init: Unable to read config file '/init.qcom.rc': open() failed:
  No such file or directory` at 3.898 s. The ramdisk overlay is never
  parsed, so `vendor.pd_mapper` never starts (state empty at 53 s,
  0 pd_mapper lines).
- Consequently `pdr_locator_server=0`, no PDR UP, no APR RX — the run
  is E5BV-equivalent. Late window lost in the watchdog reboot as usual.

## Next

The mechanism needs a probe that survives switch_root. Options for
the builder (E5C4; E5C3 is the GPU stop8 build):

1. Find where second-stage init can import a ramdisk file that
   remains visible after switch_root (`/first_stage_ramdisk/...`
   absolute path import? a `/system`- or `/vendor`-relative path that
   the overlay can supply without touching first-stage mount?).
2. If init only imports fixed paths, check which of those paths the
   candidate ramdisk controls without a first-stage fstab entry
   (e.g. does second-stage init read an rc from the ramdisk root via
   a different import statement that survives?).
3. Alternative: start pd_mapper from the existing helper path — the
   E5BQ helper already runs in-process early with root (it writes
   `/dev/fx3-e5bq-diag.txt` and starts ADSP); whether it can
   `start`/exec the stock `/vendor/bin/pd-mapper` (or trigger init to
   start it) without SELinux breakage. This keeps zero fstab change.

Do not retry E5C0 or E5BY; keep the no-fstab-change invariant and the
E5BV marker set. A re-run is only useful after the probe-hit question
is answered offline.

## Preserved

`run1/identity-pre.txt`, `run1/image.sha256`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`,
`run1/dmesg-mid.txt` (1.51 MB), `run1/counts-mid.txt`,
`run1/init-mid.txt`, `run1/uptime-mid.txt`,
`run1/identity-after.txt` (stock). Late-window captures empty (ADB
dropped during watchdog reboot).
