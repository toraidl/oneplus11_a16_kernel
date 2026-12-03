# E5D0 run 4: both GPU fault snapshots captured — both rows GPU faults, protect unconfirmed (Opus verdict)

Image `e9207919…` unchanged (ALLOW_RUN-4, attempt-e9207919/run.txt).
Booted once from stock #155 (`2545eb30…`); candidate alive past
132 s with ADB. `adb reboot` to stock #155 (`0f5d4077…`)
afterwards. No partition written.

## What worked

- On-device streams (setsid/nohup, Opus §3.1): `/data/local/tmp`
  writable; logcat pids 996/997/999 + dmesg pid 1842 survived the
  whole run. Pulled 39.5 MB tar: `lc.txt` + 4×8 MB rotations +
  `dm.txt`. **Coverage correction (Opus verdict): the logcat
  rotations span 127.5–153 s, NOT 0–132 s; `dm.txt` covers only
  19.3–20.6 s (toybox `dmesg -w` exited).** The 13–20 s
  original-death window remains directly unobserved; the restart
  death is fully covered in `lc.txt.3` (130.9–134.7 s): bootanim
  drew frames 0–2, then `IOCTL_KGSL_GPU_COMMAND failed: errno 35`
  (EDEADLK after context invalidation) → SF logged client removed
  → clean quit, no tombstone.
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

## Pending → Opus verdict (both rows GPU faults; E5D3 stays off)

- snap1: SurfaceFlinger GPU fault (~14 s, pid 1136, guilty ctx).
  snap2: bootanimation GPU fault (pid 5165, full chain in lc.txt.3).
- "CP-protect" NOT established: `0x60050E` = WRITE to
  `RBBM_PERFCTR_SRAM_INIT_CMD`, but `CP_HW_FAULT`/`CP_INTERRUPT`/
  `RBBM_INT_0` all 0 — fits a stale latch (bring-up/perf-counter
  path) as well as a cause. Ringbuffer points to stall (snap1: 6
  queued/0 completed; snap2: 26/23, matching 3 presented kickoffs;
  `CP_IB1_BASE=0` in snap2 = stuck in ringbuffer). Same pagetable
  base `0x128f0f000` in both = kernel default PT at fault time.
- Parser note: committed `parse_snap.py` compiles and produced both
  verdicts (Opus hit a SyntaxError in a different copy it ran).
- Next: Sol KGSL-owner brief per Opus §2 (decode stall packet,
  protect cause-vs-stale, rank a–f incl. page-table-switch,
  preemption, secure-context, IFPC/AOP, IOCOHERENT/LLCC, ACD/LM;
  single feature-disable toggle as E5D5 or missing-field capture
  via on-device dmesg-grep loop — no build).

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
