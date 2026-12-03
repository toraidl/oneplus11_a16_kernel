# E5C5 run 1: stage 8 ringbuffer/CP init passed

Image `efef3fe2c346a166fdfd19558c0fe613f98e9fd1ae0cb3c625dbdd48bfe13c86`.
Booted once from stock #155 (`5bfedba0...`); ADB stayed alive and the
phone returned to stock #155 (`e6a63b20...`, boot_completed=1)
normally. No partition was written.

## Result

At 24.5 s with compiled `stop_stage=9`:

```
firmware_class.path = /vendor/firmware
fx3_kgsl_stop_stage = 9
fx3_kgsl_wdt_sec = 0
fx3_kgsl_last_stage = 8
fx3_kgsl_done_stage = 8
/dev/kgsl-3d0 = character device 505,0 (0666)
```

`done_stage=8` is set only when stage 8 (`gpu_start_rb_cp_init`)
exits ret=0; the compiled stop then returns before stage 9
(`zap_mdt_load`). Ringbuffer/CP init is therefore safe. ADB survives
and the GPU device node is present.

The GPU is now proven alive from secure-page allocation through GMU
clocks, firmware, device start, PDC/RSC, HFI, MMU OOB and CP/ringbuffer
— everything up to zap loading. Only stages 9/10 (zap MDT load +
PAS auth/reset) and 11 (CP secure mode) remain, and stage 9/10 is the
known 1 MiB alignment issue, not an unknown.

## Next

1. Build **E5C6 with compiled stop_stage=10** from E5C5 (only
   msm_kgsl.ko; E5C4 is the audio pd_mapper rebuild). Expected stage 9
   (`zap_mdt_load`) EXIT ret=0, stage 10 STOP, `done_stage=9`. Note:
   stage 9 loads `a650_zap.mdt` (p_align=1 MiB) into the fixed carveout
   `0x8e21a000` which is NOT 1 MiB-aligned — if stage 9 fails, that is
   the predicted alignment failure, and the fix is the stock-style
   dynamic 1 MiB-aligned allocation, not another stop move.
2. Then stop11; then the dynamic zap allocation fix.
3. The audio E5C4 build continues in parallel on its own thread.

## Preserved

`run1/identity-pre.txt`, `run1/fastboot-boot.txt`,
`run1/identity-candidate.txt`, `run1/live-stage.txt`,
`run1/identity-post.txt` (stock). The display image has no `su`, so
no live reserve5; sysfs stage params are the evidence.
