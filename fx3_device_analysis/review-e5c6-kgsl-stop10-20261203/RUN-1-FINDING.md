# E5C6 run 1: stage 9 zap MDT load passed — alignment fear disproven

Image `99915c4fee8157d08bc73e7811b1770ac7755573865daea1df2e56e632e4afc7`.
Booted once from stock #155 (`96692349...`); ADB stayed alive and the
phone returned to stock #155 (`d8a72c33...`, boot_completed=1)
normally. No partition was written.

## Result

At 24.0 s with compiled `stop_stage=10`:

```
firmware_class.path = /vendor/firmware
fx3_kgsl_stop_stage = 10
fx3_kgsl_wdt_sec = 0
fx3_kgsl_last_stage = 9
fx3_kgsl_done_stage = 9
/dev/kgsl-3d0 = character device 505,0 (0666)
```

`done_stage=9` is set only when stage 9 (`zap_mdt_load`) exits ret=0;
the compiled stop then returns before stage 10 (`zap_pas_auth_reset`).
The predicted 1 MiB alignment failure did NOT happen: `a650_zap.mdt`
loaded into the fixed carveout path without error at this stage. The
MDT load evidently does not enforce the segment `p_align` against the
carveout base (that check, if any, lives in the PAS/auth step or the
firmware itself tolerates it).

## Significance

Nine of eleven stages pass. The GPU is alive from secure-page through
CP/ringbuffer AND zap MDT loading. Remaining:

- stage 10 (`zap_pas_auth_reset`): PAS authenticate + reset the zap
  shader — the true auth gate;
- stage 11 (`cp_set_secure_mode`): CP secure mode — final step.

The dynamic-alignment fix is NOT needed yet; keep it parked unless
stage 10 fails with an alignment/auth error naming the carveout.

## Next

1. Build **E5C8 with compiled stop_stage=11** from E5C6 (only
   msm_kgsl.ko; E5C7 is the audio pdup build). Expected stage 10
   (`zap_pas_auth_reset`) EXIT ret=0, stage 11 STOP, `done_stage=10`.
2. Then the final stop12 (no stop: run all) or directly the full GPU
   bring-up validation.
3. The audio E5C7 run proceeds in parallel when its package is
   verified.

## Preserved

`run1/identity-pre.txt`, `run1/fastboot-boot.txt`,
`run1/identity-candidate.txt`, `run1/live-stage.txt`,
`run1/identity-post.txt` (stock). The display image has no `su`, so
no live reserve5; sysfs stage params are the evidence.
