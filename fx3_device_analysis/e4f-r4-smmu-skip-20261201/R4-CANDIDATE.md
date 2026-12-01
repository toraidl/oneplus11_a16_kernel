# E4f-r4 SMMU sCR0 skip candidate

Date: 2026-12-01T10:23:59+08:00  
Status: offline candidate only; not booted; device offline at build completion.

## Hypothesis

E4f-r2 captured stock-init logs up to:

```text
SMMU-PROBE-BREADCRUMB step=reset_scr0_write_before ret=0
```

with no `after` record, followed by `PM: HARD RESET by PS_HOLD`.  The
leading hypothesis is that the final `arm_smmu_gr0_write(sCR0)` in
`arm_smmu_device_reset()` is illegal while firmware owns the SMMU
(`qcom,skip-init=1`), causing the hard reset.

## Change

Only the final sCR0 write is skipped when
`ARM_SMMU_OPT_SKIP_INIT` is set; all other reset writes and breadcrumbs
are unchanged.  Patch: `arm-smmu-skip-scr0.patch`.

- baseline module in the E4f CPIO: `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`
- patched module: `81a5ff47bb9d4f4b4c77c1b596a970f279af55c35b14443fc02816e5bf6d1883`
- new boot image: `candidate/phase2-ufs-e4f-r4.img`,
  SHA-256 `c3c9a2e08606f635ef5d0164600c2610a76a62f2cd4a0b77d3e3ec4b7c76d04a`,
  53,633,024 B
- only `lib/modules/5.15/arm_smmu.ko` differs in the CPIO; wrapper,
  stock init, kernel, DTB and cmdline unchanged.

## Expected discriminating result

- If the hard reset was caused by sCR0: logs should show
  `reset_scr0_write_after` and continue past SMMU; stock init should
  reach later module loads.
- If the hard reset persists: sCR0 is not the sole trigger; next scope is
  the SMMU reset/TLBI/secure configuration.

## Run preconditions

Requires the user's explicit one-shot authorization, fresh reserve5
preimage, STOP handling, and physical recovery available.  No device
action was performed by this build.
