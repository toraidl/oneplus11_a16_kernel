# E5D5 run 1: M1 — clean boot animation on 5.15, UBWC decode implicated

Image `b38d2255207f18e4c1196309d478592b377b98d8643884df82848e05481051f1`
(DT-only delta vs E5D0: `sde-ubwc-version <0x400> → <0x40000000>`).
Booted once from stock #155 (`5bf7df71…`); candidate alive past
67 s with ADB; `adb reboot` to stock #155 (`2d656cf6…`)
afterwards. No partition written. Booting-OKAY host 08:03:25 UTC
(optical reference for the user video).

## Result: M1, optical + pipeline agree

- Control: `perfcounter=1` (rc=0, reads back 1) with pre-toggle
  faultcount=2 (original instance, same as run5).
- Restart pid 3142 @28.05 s: alive 28 s+ at poll end, faultcount
  flat at 2, no new fault.
- `commits=1194 kickoffs=1170 pp_done=1169`, real gpubusy,
  `esd_0a=0x9f`, `fb=149:1088x2416 fmt=0x34324258`, DSI enabled.
- SF: `[BBQ] BootAnimation` layers from pid 3142, active HWC
  layer present, `compressed: true`, fourcc/mod recorded —
  verified compressed plane carrying the animation.
- **Optical (user): clean moving logo — the first clean boot
  animation ever rendered by the 5.15 candidate.** (Animation
  assets come from the stock system image; the kernel, GPU
  drivers and display pipeline doing the work are the candidate —
  this is NOT stock: `uname -r` was `5.15.197` throughout.)

Per the table: **M1 — clean logo on verified compressed plane ⇒
SDE decode configuration implicated, independent of APRIV.**
Production direction: carry the `<0x40000000>` encoding (and
audit every other 4.19-era DT value the 5.15 parsers read in a
different encoding) rather than the E5D0 `<0x400>`.

## Preserved

`run1/identity-pre.txt`, `run1/host-times.txt`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`,
`run1/uptime-first.txt`, `run1/control.txt`,
`run1/restart.txt`, `run1/restart-poll.txt` (10 samples),
`run1/state.txt`, `run1/sf-full.txt` (122 KB),
`run1/dmesg.txt` (135 KB, wrapped — decoder lines lost, optical
decides), `run1/identity-after.txt` (stock). Optical: user video
 Booting-OKAY 08:03:25 UTC.
