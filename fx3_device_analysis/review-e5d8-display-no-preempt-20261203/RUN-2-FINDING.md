# E5D8 run 2: perfcounter=1 does NOT stop the fault — deterministic init writeback fault at EF05C000

Image `f0aae634cd8090cc5a209b49c73cfe7dd9f9b9b0035f0c796601b695dffbeced`
(ALLOW_RUN-2). Booted once from stock #155 (`e5c5fc54…`); candidate
alive past 237 s with ADB (on-device kf loop kept running);
`adb reboot` to stock #155 (`ae330b3c…`) afterwards. No partition
written. Optical: user reports screen fully black, no animation.

## Result: toggle ineffective — same fault with perfcounter=1

- Baseline 11.59 s: faultcount=0, ts=0 (clean). Toggle at ~125 s
  (loop/startup overhead): rc=0, reads back 1 — but faultcount
  was already 33 (original + restarts faulted pre-toggle).
- Post-toggle restarts: faultcount 40→49 over ~30 s, then 53→64
  by 238 s — **+1 per restart, perfcounter=1 active the whole
  time**. Each instance dead <3 s. Pipe never enabled.
- On-device kf loop (2.24 MB tar) captured the full filtered
  fault record: **20 identical faults, `addr = EF05C000`,
  `TTBR0=0x12ba39000`, write permission fault, faulting block CP,
  context gfx3d_user**, each followed by `CP initialization
  failed to idle` (`rb=0 pos=E/E`, `rbbm_status=00000001/
  `00000000`, `int_0_status=0`, `hwfault=0`). Zero
  `preemption_init` lines (preemption correctly disabled).
- New snapshot (snap2.bin, 981,336 B, ts still 15 = first-fault
  retained): pid=0, no contexts, RBBM_STATUS=0x1 only, wptr=14
  rptr=0, no IB — the 14-dword CP init batch fetched, RPTR
  writeback missing.

## Reading: RPTR shadow writeback faults, not counter-clear

`pos=E/E` (14/14) = the full `CP_ME_INIT` (11) + `CP_WHERE_AM_I`
(3) batch fetched; scratch RPTR stays 0. The writeback write to
scratch faults (write permission) every time, deterministically
at the same VA. perfcounter=1 changes nothing because the fault
is in the init writeback, not the counter-clear path. This
matches Sol's lead suspect (scratch retains IOMMU_PRIV after
APRIV removal while the read-only ring mapping drops it) and
explains E5D7 too: its wrap never mattered because the failure
is earlier — the postamble never runs (no draw-context amble
submit without a working init).

## Preserved

`run2/identity-pre.txt`, `run2/host-times.txt`,
`run2/fastboot-boot.txt`, `run2/identity-candidate.txt`,
`run2/baseline.txt`, `run2/kf-loop.txt`, `run2/toggle.txt`
(rc=0, reads 1), `run2/restart.txt`, `run2/restart-poll.txt`,
`run2/pre-snap.txt`, `run2/snap2.bin` + `run2/snap2.err`,
`run2/parse-snap2.txt`, `run2/fx3e8-logs.tar` (2.24 MB kf),
`run2/kf/` (extracted), `run2/final-state.txt` (fc=64),
`run2/state.txt` (pipe never enabled), `run2/identity-after.txt`
(stock). Background shell completion record reconciled
(toggle applied 238 s, fc=64).
