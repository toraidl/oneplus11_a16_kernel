# E5D9 run 1: GPU init FIXED — 0 faults over 239 s, bootanim stable (log-only, no optical)

Image `1a22b9068dd7371d50b73aa4295ec99e4d9c92a1f8a62924980db72ef8de4d8e`
(ALLOW_RUN, perfcounter=0 throughout). Booted from stock #155
(`ae330b3c…`); candidate boot_id `54c22c8a…`. **Phone left on
candidate per operator authorization (force-reboot in the morning);
no stock return this run.**

## Result: PASS (GPU-init gate)

- Baseline 10.24 s: perfcounter=0, faultcount=0, snapshot ts=0 (clean).
- `t=45→219 s`: **same bootanimation PID 1150 the entire run**
  (E5D8 instances died in <3 s each), 31% CPU / 53 s cputime =
  actively rendering, not stuck. surfaceflinger + system_server alive.
- **faultcount=0, snapshot ts=0 from first GPU use through 239 s**,
  including across one `setprop ctl.start bootanim` (no-op, already
  running — PID unchanged, still 0/0). Zero recovery resets.
- 5 live KGSL contexts (ctx 1,2,3,6,7), `/dev/kgsl-3d0` present,
  globals show APRIV-privileged mappings (ringbuffer `p----`,
  scratch `pw-r-`).
- kf capture (3.7 MB final): **0 `PAGE FAULT` lines** (E5D8 run2 had
  20 identical `EF05C000` write-permission faults). No `failed to
  idle`, no AFIRST fault lines. Remaining kf content is stock
  userspace noise (servicemanager/soundtrigger, avc) — no KGSL driver
  errors.
- Snapshot dump reads 0 bytes (nothing to dump — no fault ever
  materialized; timestamp stays 0). This is the expected shape of a
  clean run, not missing evidence.

## Reading: the init RPTR writeback is fixed

E5D8's deterministic `pos=E/E` writeback fault (scratch PRIV vs
unprivileged CP store after APRIV removal) is gone: with APRIV
restored (`0x29ca`) the 14-dword init batch + `CP_WHERE_AM_I`
retire without fault, and the `0x50e`/`0x50f` counter-clear bracket
(`cp_protected_mode(0/1)`) passes without a protect latch — first
run in the series with a stable bootanim past 100 s on
`perfcounter=0`.

## Gaps (explicit, for M2)

- `E5D9_STAGE8`/`AFIRST` printks scrolled out of the 453-line dmesg
  before the kf loop started (/data unmounted until ~30 s), so no
  captured `APRIV_CNTL`/shadow-`0xB`/`0x50f`-retirement line this
  run. Functional proof (0 faults + live rendering 239 s) stands;
  M2 should start the kf loop from init (or enlarge the printk
  buffer) to capture the stage-8 marker.
- No optical verdict (operator absent, screencap stays black) — logo
  confirmation deferred to a watched run.

## Preserved

`run1/identity-pre.txt`, `run1/host-times.txt`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`,
`run1/baseline.txt` (pc=0/fc=0/ts=0), `run1/kf-loop.txt`,
`run1/poll.txt` (45→102 s, PID 1150), `run1/kgsl-boot-lines.txt`,
`run1/gpu-state.txt`, `run1/dmesg-kgsl-check.txt`
(453-line buffer, 0 kgsl lines — rotated),
`run1/dmesg-tail.txt`, `run1/kgsl-debug.txt`,
`run1/kgsl-globals.txt`, `run1/kgsl-active.txt` (ctx 1,2,3,6,7),
`run1/logcat-bootanim.txt`, `run1/ctx-list.txt`,
`run1/restart.txt` + `run1/restart-poll.txt` (183→219 s, still 0/0),
`run1/kf-copy1.txt`, `run1/kf-final.txt` (3.7 MB, 0 faults),
`run1/fx3e9-logs.tar`. Phone left on candidate (239 s, fc=0,
bootanim 1150) for morning force-reboot to stock.
