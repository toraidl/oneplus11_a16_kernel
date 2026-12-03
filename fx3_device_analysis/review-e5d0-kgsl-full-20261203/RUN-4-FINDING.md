# E5D0 run 4: both GPU fault snapshots captured — attribution pending parse

Image `e9207919…` unchanged (ALLOW_RUN-4, attempt-e9207919/run.txt).
Booted once from stock #155 (`2545eb30…`); candidate alive past
132 s with ADB. `adb reboot` to stock #155 (`0f5d4077…`)
afterwards. No partition written.

## What worked

- On-device streams (setsid/nohup, Opus §3.1): `/data/local/tmp`
  writable; logcat pids 996/997/999 + dmesg pid 1842 survived the
  whole run. Pulled 39.5 MB tar: `lc.txt` + 4×8 MB rotations +
  `dm.txt`. Full 0–132 s coverage including the 13–20 s window
  run 3 missed.
- `snapshot/dump` single-pass reads: **snap1.bin 1,280,656 B**
  (magic `0x504D0002`, faultcount=2, ts=14) and **snap2.bin
  1,280,656 B** (after restart death, faultcount=3).
- Controlled restart: rc=0, pid 5156 @131.50 s, dead by 132.11 s
  (<1 s — faster than run 3's <3 s), faultcount 2→3, screencap
  black (`e1496ee9…`).
- Crash buffer 293 KB: zero bootanim mentions (camera HAL loop
  persists).

## What was missed / deviations

- Live poll 12–20 s LOST: the streams-setup tool call consumed its
  60 s timeout (first ADB ~07:04, device already 95 s uptime when
  the poll loop started). Covered retroactively by dm.txt/lc.txt —
  no evidence gap, only live-reaction gap.
- Runbook's `logcat -d -b all` at 22 s replaced by 8.8 MB
  `logcat-22late.txt` at ~125 s + full on-device rotations.
- `pkill -f` avoided per run 3 lesson; streams stopped via
  `pidof`/`kill` with exact pids (recorded in streams-stop.txt).

## Pending (Opus decision table)

- Parse snap1/snap2 (offline parser Spark task running in
  parallel): faulting process (bootanimation vs surfaceflinger),
  hang vs IOMMU fault, register/command-buffer state.
- Row 1 confirmation needs `comm=bootanimation` in either dump.
  `faultcount>0`-with-no-dump and userland-quit rows ruled by
  parse result + lc.txt 13–20 s bootanim lines (grep pending with
  parser delivery).

## Preserved

`run4/identity-pre.txt`, `run4/host-times.txt`,
`run4/fastboot-boot.txt`, `run4/identity-candidate.txt`,
`run4/streams.txt`, `run4/poll-12-20.txt` (1 sample @95 s — window
missed, see above), `run4/snap1.bin` + `snap1.err`,
`run4/logcat-22late.txt` (8.8 MB), `run4/restart.txt`,
`run4/restart-poll.txt`, `run4/snap2.bin` + `snap2.err`,
`run4/screen-restart.png`, `run4/fx3-logs.tar` (39.5 MB on-device
lc/dm rotations), `run4/streams-stop.txt`,
`run4/logcat-crash.txt` (293 KB), `run4/identity-after.txt`.
