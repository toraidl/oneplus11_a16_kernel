# E5aj one reviewed boot

The operator must watch the panel continuously from `fastboot boot`.
A is expected at ~3.5 s after kernel start: vertical bars, red at the
left, black at the right.  There is no B frame.

## Preflight

Stock PEDM00/OP4E5D, 4.19 #155, `boot_completed=1`, unlocked, host key
verified, image SHA
`5969b15a666d80648116425f099639d3fa14af5acd1117e8d8fc96a6545940b5`.
Bind the Find X3 serial explicitly (the 8T may be attached).  Clear only
the reserve5 last 2 MiB, save/hash the 64 MiB pre-image.

## Boot and capture

1. One `timeout 60 fastboot boot E5aj-guard-current.img`.
2. Every ADB call is bounded.  Wait up to 90 s for 5.15 ADB.
3. Poll every 2 s for 15 iterations: E5AI markers, underflow/RCG,
   PANEL_DEAD, wr_ptr/kickoff/reg-dump/debug-bus/panic, guard, mode,
   test_only, commit, post_commit, uptime, boot_completed, DSI status.
4. Stop immediately on a dump/panic/kickoff marker or two consecutive
   shell timeouts.  Issue at most one bounded `adb reboot`.
5. Wait up to 90 s for stock; print `FORCE RESET NOW` every 5 s if it
   does not return.  The operator force-resets with Power 10-15 s.
6. After stock: capture post reserve5/pstore, parse, record boot ID.

## Pass / partial / stop

- **Pass**: A bars visible; `guard_result debugfs=1`;
  `test_only_result rc=0`; `commit_result rc=0`;
  `post_commit_crtc match=1`; no underflow/RCG/PANEL_DEAD/timeout; clean
  stock return.  This proves the current-mode A path only.
- **Partial**: A visible but underflow/RCG/ESD present, or commit
  accepted without visible A.  Record the exact stage.
- **Stop**: `guard_stop no_commit=1`, dump/panic marker, hard hang,
  missing stock return.  Force-reset; do not issue a second boot.

## Recovery

Power long-press 10-15 s; stock 4.19 #155 is the recovery path.  Do not
change slots, vbmeta, or verity.  If it lands in fastboot, a bounded
`fastboot reboot` is allowed.
