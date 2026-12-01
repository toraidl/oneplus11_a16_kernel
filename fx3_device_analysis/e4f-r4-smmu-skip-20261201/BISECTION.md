# E4f early-module hard-reset bisection (r2-r7)

Date: 2026-12-01.  All runs used the E4f 5.15 image family, one temporary
fastboot boot each, reserve5 tail cleared before each run, and physical
recovery available.  No flash/erase/EDL.  Stock return was via
`PM: HARD RESET by PS_HOLD`, `PonReason=0x1`, `startupmode=hard_reset`.

| Run | Change | Last persisted/observed state | Result |
|---|---|---|---|
| r2 | none (base E4f + breadcrumb arm_smmu) | `SMMU-PROBE-BREADCRUMB reset_scr0_write_before`, then hard reset | first concrete SMMU reset point |
| r4 | skip final sCR0 write when SKIP_INIT | `SMMU-PROBE-BREADCRUMB cfg_id0_after`, then hard reset | sCR0 skip alone insufficient; reset occurs earlier/elsewhere |
| r5 | remove `arm_smmu.ko` from modules.load | init last at `Loading qti-regmap-debugfs.ko`; kernel logs continue ~1.5 s; hard reset | SMMU load not required for the hard reset |
| r6 | also remove `qti-regmap-debugfs.ko` from modules.load | `qti-regmap-debugfs.ko` still loaded (qcom-spmi-pmic dependency in modules.dep); hard reset | modules.load edit alone insufficient |
| r7 | also remove the qti dependency from modules.dep | reserve5 tail all zero; no logger header; hard reset | logger never opened sdf17; hard reset happens before/around UFS |

## Interpretation

The hard reset is not a single deterministic sCR0 write: r4/r5 move the last
visible point earlier, and r7 loses the reserve5 channel entirely.  The common
window is early module load/probe (SMMU/regmap/qcom-spmi-pmic), before the
logger can reliably maintain reserve5.  The reserve5 logger is therefore not a
dependable channel for this failure.

H5-B metadata widening was not exercised: r2 logs stop around 1 s and r7 has no
reserve5 data; metadata changes observed after a run are attributable to the
stock return boot, not 5.15.

## Next diagnostic (not yet run)

Use the E2c custom init/ADB, which boots reliably and does not require stock
init, to load the 50 modules in stock order one at a time with an ADB result
line per module.  A hard reset then leaves the last successful module in the
host ADB transcript.  This avoids reserve5 and stock-init coupling.  If ADB is
not reliable at the failing module, UART/pstore remains the alternative.

## Artifacts

- r2: `../e4f-r2-20261201/RESULT.md`
- r4: `run-20261201T022622Z/` (image `c3c9a2e0...`)
- r5: `../e4f-r5-no-smmu-20261201/run-20261201T022855Z/` (image `f7969711...`)
- r6: `../e4f-r6-no-smmu-regmap-20261201/run-20261201T023107Z/` (image `668cd7ca...`)
- r7: `../e4f-r7-no-smmu-regmap-dep-20261201/run-20261201T023342Z/` (image `10d93429...`)

All raw images are local and hash-pinned in the run `*.sha256` files.
