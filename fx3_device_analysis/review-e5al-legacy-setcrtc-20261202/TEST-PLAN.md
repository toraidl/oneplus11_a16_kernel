# E5al one reviewed boot

The operator watches the panel from `fastboot boot`.  A is vertical
bars, red left, black right, at ~3.5 s; the FB is held until the 12 s
master release.  No B frame.

## Preflight

Stock PEDM00/OP4E5D, 4.19 #155, `boot_completed=1`, unlocked, host key
verified, image SHA
`5c98f545f1775d0a38285d65eb8398a7ffe57eb06bd8c97955f8be478c042657`.
Bind the Find X3 serial explicitly (the 8T may be attached).  Clear only
the reserve5 last 2 MiB and save/hash the 64 MiB pre-image.

## Boot and capture

1. One `timeout 60 fastboot boot E5al-legacy-setcrtc.img`.
2. Every ADB call is bounded; wait up to 90 s for 5.15 ADB.
3. Poll every 2 s for 15 iterations: plane scan, guard, buffer,
   setcrtc, post_commit, master_release, underflow, rcg, PANEL_DEAD,
   kickoff, reg-dump, panic, uptime, boot_completed, DSI status, plus a
   20-line dmesg tail.  `FX3ADB` command-echo lines are filtered from
   the fault match.
4. Stop on a real dump/panic/kickoff marker or two shell timeouts.  One
   bounded `adb reboot`.
5. Wait up to 90 s for stock; do not print `FORCE RESET NOW` until 20 s
   have elapsed.  Operator force-resets with Power 10-15 s if needed.
6. After stock: capture post reserve5/pstore, parse, record boot ID.

## Pass / partial / stop

- **Pass**: A bars visible; `guard_result debugfs=1`;
   `setcrtc_result rc=0`; `post_commit_crtc match=1`; no
   dump/panic/kickoff; clean stock return.
- **Partial**: A visible with underflow/RCG, or commit accepted without
   visible A.  Record the stage.
- **Stop**: guard_stop, dump/panic marker, kickoff timeout, hard hang,
  forced reset, or missing stock.  No second boot.

## Recovery

Power long-press 10-15 s; stock 4.19 #155 is the recovery path.  Do not
change slots, vbmeta, or verity.  If it lands in fastboot, a bounded
`fastboot reboot` is allowed.
