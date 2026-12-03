# E5D8 run 1: M2 — new early fault signature, no protect latch

Image `f0aae634cd8090cc5a209b49c73cfe7dd9f9b9b0035f0c796601b695dffbeced`
(APRIV+preemption removed, UBWC carried, perfcounter default 0).
Booted once from stock #155 (`a7b59ae2…`); candidate alive past
120 s with ADB; `adb reboot` to stock #155 (`e5c5fc54…`)
afterwards. No partition written. Optical: screen fully black.

## Result: M2 with a NEW signature (not the postamble RMW)

- Baseline 25.79 s: faultcount=4 ts=15 (original instance died
  pre-ADB, as usual); perfcounter=0 verified.
- Restart poll: faultcount 8→19 over ~35 s; every instance dead
  <3 s; pipe never enabled (`commits=24 kickoffs=0`);
  `bl_req=-1` (backlight never requested).
- First-fault snapshot (ts=15, 981,336 B, parsed with committed
  parser): **fault pid=0 comm=(empty), no contexts,
  `RBBM_STATUS=0x1`, `CP_CRASH_DUMP_STATUS=0x1`, NO
  CP_PROTECT_STATUS, NO CP_STATUS_1 fault bits, RB wptr=14
  rptr=0, no IB.** This is NOT the E5D6/E5D7 signature
  (`0x800005/0x60050E/0x8000C106`, wptr 266/514). The ringbuffer
  barely started (14 dwords = CP init region); no user or KMD
  context-switch packet ever executed; no hang bits set.
- Per Sol's M2 triage, this points at the **shared RPTR path**
  (`device->scratch+0`, `CP_WHERE_AM_I` after APRIV removal
  switches RPTR shadowing) or an SMMU mapping fault on first
  submit — NOT the postamble `CP_REG_RMW` (which never ran:
  postamble needs a draw-context amble submit that never
  happened). dmesg wrapped (no fault lines surviving).

## Preserved

`run1/identity-pre.txt`, `run1/host-times.txt`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`,
`run1/baseline.txt`, `run1/globals.txt`, `run1/restart.txt`,
`run1/restart-poll.txt` (12 samples), `run1/snap1.bin`
(981,336 B) + `run1/snap1.err`, `run1/parse-snap1.txt`,
`run1/state.txt`, `run1/sf-full.txt` (no BootAnimation layers),
`run1/dmesg.txt` (135 KB, wrapped), `run1/final-state.txt`
(faultcount=12 pre-reboot), `run1/identity-after.txt` (stock).
