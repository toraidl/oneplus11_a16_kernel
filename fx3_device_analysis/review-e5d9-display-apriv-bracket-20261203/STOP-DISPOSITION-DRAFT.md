# STOP_ALL_TESTS disposition draft for E5D9 M2 (operator decision — NOT cleared)

Marker: `exp-boot1/device-logs/STOP_ALL_TESTS`
(`2026-12-01T11:38:24+08:00 tag=e4f-r14-r15 reason=logger flush
exposes UFS ICC -22 ib/ab; qnoc order alone insufficient;
next wait/preload qnoc`).

Root cause on record (`e4f-r14-flush-20261201/UFS-ICC-FINDING.md`):
r14 changed only the logger loop (no 150 ms sleep on progress);
downstream `ufshcd-qcom 1d84000.ufshc: ERROR: failed (-22) to get
ib/ab` repeated ~9.4→11.3 s; r15 qnoc-before-UFS reorder did not
help; stock init has no provider-bind wait (E2c custom init does).
Failure is specific to the r14/r15 experimental init path.

Why it does not implicate E5D9 (evidence, operator to judge):

1. E5D9 payload delta vs E5D8 is `msm_kgsl.ko` only (Image+DTB
   byte-identical, `0x29ca` + `0x50e` bracket + telemetry). Neither
   touches UFS probe, qnoc ordering, or init.
2. Zero `ufshcd.*ib/ab.*-22` lines in E5D9 run-1 kf-final (3.7 MB,
   15,605 lines), E5D8 run-2 kf (2.2 MB), and every E5-line boot
   since Dec 1 (~22 boots): UFS-backed `/data` mounted (~30 s on
   E5D9), logs written, clean reboots.
3. Stock's own 10 `-22` lines are unrelated drivers (wsa881x
   soundwire, qdss_bridge, qpnp-revid) — different subsystem, benign
   on stock, no `ufshcd` ib/ab failure.

Residual risk (honest): E5 images share the 5.15 base whose printk
buffer is 128 KiB (vs 1 MiB stock) and whose probe timing differs
from stock init; a UFS-timing sensitivity outside the r14 path
cannot be ruled out from logs alone. M2's host-streamed `dmesg -w`
(Sol §4, now in ALLOW_RUN-2) captures UFS probe + `ib/ab` lines
from handoff, so any recurrence is caught live.

Coordinator note: E5D9 run 1 booted while this marker was
transiently absent (cleanup deleted `device-logs/`, restore
brought it back). The gate check used the wrong path
(`fx3_device_analysis/STOP_ALL_TESTS`). Run-1 evidence is
preserved; the procedural gap is mine.

Clearance: operator only. Clearing M2 requires acknowledging (1)–(3)
above, or directing a UFS-specific pre-check first.
