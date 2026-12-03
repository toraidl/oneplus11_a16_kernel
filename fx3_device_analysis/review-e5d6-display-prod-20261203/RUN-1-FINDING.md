# E5D6 run 1: M2 — preemption postamble 0x50e fires, SMMU write fault, display stays dead

Image `55225f7d72d97991b5313001d8d0b7cb30058d28da6dabf2e66747bf308d648f`
(DT UBWC + ADRENO_APRIV removed, perfcounter default 0). Booted once
from stock #155 (`2d656cf6…`); candidate alive past 100 s with ADB;
`adb reboot` to stock #155 (`0f803559…`) afterwards. No partition
written.

## Result: M2 (Sol's secondary-risk prediction, confirmed)

- **perfcounter=0 verified** (`pre-toggle.txt` reads `0`, no toggle
  written; `unset_bl=4095` reveals the driver tried to set backlight
  before any commit).
- Restart sequence (30–93 s): `faultcount 12→24` over ~11 restart
  cycles; each instance died in <3 s. `init.svc.bootanim` stopped,
  no BootAnimation layers in SF list; pipe never enabled
  (`commits=24 kickoffs=0 pp_done=0 crtc_act=0 fb=0:0x0`).
- **Root cause is exactly Sol's risk #1**: at 93.42 s,
  `FX3_KGSL: preemption_init ret=0` then
  `kgsl kgsl-3d0: GPU PAGE FAULT: addr = EF9A9000 pid=0
  name=(null) drawctxt=-1478668466 context pid = 0`, faulting block
  CP, context=gfx3d_user, TTBR0=0x128f67000, **write permission
  fault**. `preemption_init` arms the scratch postamble
  (0xef86f320, CP_REG_RMW 0x50e + CP_WAIT_REG_MEM 0x50f) which
  is NOT wrapped in CP_SET_PROTECTED_MODE; with APRIV removed the
  KMD preemption path hits a protected register and faults.
- This is an SMMU write-permission fault, NOT a protect-stall
  (`CP_PROTECT_STATUS` not latched, no 0x50e protect latch). The
  APRIV removal fixed the T4 context-switch stall, but exposed the
  unwrapped postamble.
- Optical: screen stayed black (no logo); back-light never set
  (`bl_req=-1`).

## Reading (Sol's decision table, M2 branch)

M2: "fault recurs ⇒ preserve first snapshot; distinguish ringbuffer
T4 stall (sec_rptr at context-switch packet) from postamble
CP_REG_RMW (scratch 0xef86f320) before any patch revision."
The dmesg already distinguishes it: faulting block CP, addr EF9A9000
is in the scratch/preemption region, not the ringbuffer. The fix
is NOT another APRIV tweak — it is wrapping the preemption
postamble in `CP_SET_PROTECTED_MODE(0/1)` (or disabling preemption
as an isolation experiment).

## Preserved

`run1/identity-pre.txt`, `run1/fastboot-boot.txt`,
`run1/identity-candidate.txt`, `run1/pre-toggle.txt`,
`run1/restart.txt`, `run1/restart-poll.txt` (10 samples),
`run1/state.txt`, `run1/sf-full.txt` (51 KB),
`run1/dmesg.txt` (135 KB, contains the page-fault line),
`run1/state2.txt`, `run1/dmesg2.txt` (136 KB),
`run1/final-state.txt`, `run1/identity-after.txt` (stock).
Optical: user reports screen black.
