# E5C8 run 1: stage 10 PAS auth/reset passed — 10 of 11 stages green

Image `00377395f5827f63822f19103821f90ffdb3605db61edf44c5df974943370b86`.
Booted once from stock #155 (`b8ed6336...`); ADB stayed alive and the
phone returned to stock #155 (`379f80e9...`, boot_completed=1)
normally. No partition was written.

## Result

At 25.0 s with compiled `stop_stage=11`:

```
firmware_class.path = /vendor/firmware
fx3_kgsl_stop_stage = 11
fx3_kgsl_wdt_sec = 0
fx3_kgsl_last_stage = 8
fx3_kgsl_done_stage = 10
/dev/kgsl-3d0 = character device 505,0 (0666)
```

`done_stage=10` is set only when stage 10 (`zap_pas_auth_reset`)
exits ret=0; the compiled stop then returns before stage 11
(`cp_set_secure_mode`). **PAS authentication + zap reset passed.**
`last_stage=8` is expected probe bookkeeping, not a failure: stages
9/10 return through the stop-checked path without executing ENTER
(which is the only writer of `last_stage`); `last_stage` therefore
stays at 8 from the last ENTER-path stage. The binding evidence is
`done_stage=10`.

## Significance

10 of 11 stages pass. The GPU is alive from secure-page through GMU,
PDC/RSC, HFI, MMU OOB, CP/ringbuffer, zap MDT load AND zap PAS
auth/reset. Only stage 11 (`cp_set_secure_mode`) remains. The
dynamic-alignment fix stays parked (never needed).

## Next

1. Build the final probe with compiled stop_stage=0 (no stop — run
   all) from E5C8 (only msm_kgsl.ko). Expected: full GMU boot, all 11
   stages EXIT ret=0, `/dev/kgsl-3d0` fully functional.
2. Then the true display validation: DRM modeset/atomic commit on the
   proven DSI panel, first non-zero BootAnimation GLES frame.
3. The audio E5C9 build proceeds in parallel.

## Preserved

`run1/identity-pre.txt`, `run1/fastboot-boot.txt`,
`run1/identity-candidate.txt`, `run1/live-stage.txt`,
`run1/identity-post.txt` (stock). The display image has no `su`, so
no live reserve5; sysfs stage params are the evidence.
