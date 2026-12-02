# E5ak one reviewed boot

The operator watches the panel from `fastboot boot`.  A is expected at
~3.5 s after kernel start: vertical bars, red left, black right.  No B
frame.

## Preflight

Stock PEDM00/OP4E5D, 4.19 #155, `boot_completed=1`, unlocked, host key
verified, image SHA
`5c4b403216065148bb67ff9c6859be7fd34586a3a82a8abcf2a5fba499c97f8c`.
Bind the Find X3 serial explicitly (the 8T may be attached).  Clear only
the reserve5 last 2 MiB and save/hash the 64 MiB pre-image.

## Boot and capture

1. One `timeout 60 fastboot boot E5ak-primary-fix.img`.
2. Every ADB call is bounded; wait up to 90 s for 5.15 ADB.
3. Poll every 2 s for 15 iterations: `plane_scan`, `plane_splash`,
   guard, initial mode, test_only, commit, post_commit, underflow,
   rcg, PANEL_DEAD, kickoff, reg-dump, panic, uptime, boot_completed,
   DSI status, plus a 20-line dmesg tail.
4. Stop on a dump/panic/kickoff marker or two consecutive shell
   timeouts.  Issue at most one bounded `adb reboot`.
5. Wait up to 90 s for stock; print `FORCE RESET NOW` every 5 s and
   mark the run forced.  Operator force-resets with Power 10-15 s.
6. After stock: capture post reserve5/pstore, parse, record boot ID.

## Pass / partial / stop

- **Pass**: A bars visible; `guard_result debugfs=1`;
  `test_only_result rc=0`; `commit_result rc=0`;
  `post_commit_crtc match=1`; no underflow/RCG/PANEL_DEAD; clean stock
  return without a forced reset.
- **Partial**: commit accepted without visible A, or A visible with
  underflow/RCG.  Record the stage.
- **Stop**: `guard_stop no_commit=1`, dump/panic marker, hard hang,
  forced reset, or missing stock return.  No second boot.

## Recovery

Power long-press 10-15 s; stock 4.19 #155 is the recovery path.  Do not
change slots, vbmeta, or verity.  If it lands in fastboot, a bounded
`fastboot reboot` is allowed.
