# E5am one reviewed boot

Watch the panel from `fastboot boot`: the fastboot UI may go black when
the helper disables the CRTC, then vertical bars (red left, black right)
after ~0.5 s.  No B.

## Preflight

Stock PEDM00/OP4E5D, 4.19 #155, boot_completed=1, unlocked; image
`ce08366f...`; bind the Find X3 serial (8T may be attached).  Clear only
the reserve5 last 2 MiB and save the 64 MiB pre-image.

## Boot and capture

1. One bounded `fastboot boot E5am-takeover.img`.
2. Wait up to 90 s for 5.15 ADB; every ADB call bounded.
3. Poll every 2 s for 15 iterations: `takeover_off`, `takeover_off_done`,
   `setcrtc`, guard, underflow, rcg, PANEL_DEAD, kickoff, reg-dump,
   panic, uptime, boot_completed, DSI status, dmesg tail.
4. Stop on a real dump/panic/kickoff marker or two shell timeouts; one
   bounded `adb reboot`.
5. Wait up to 90 s for stock; `FORCE RESET NOW` only after 20 s;
   operator force-reset with Power 10-15 s.
6. After stock: capture post reserve5/pstore, parse, record boot ID.

## Pass / partial / stop

- **Pass**: takeover off `mode_valid=0`; A `rc=0`, `post_commit match=1`;
  vertical bars visible; no underflow/RCG/PANEL_DEAD; clean stock.
- **Partial**: takeover off succeeds but A underflows/RCG/PANEL_DEAD;
  or A accepted without visible bars.
- **Stop**: `probe_stop step=takeover_off`, dump/panic, hard hang,
  forced reset, or missing stock.  No second boot.

## Recovery

Power long-press 10-15 s; stock #155.  No flash, no slot/vbmeta change.
