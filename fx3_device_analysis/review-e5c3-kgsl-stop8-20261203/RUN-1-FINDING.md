# E5C3 run 1: stage 7 MMU OOB HFI passed

Image `68961304c3f7265de7ba214505044dcc8103aa9edaa5c9ebd64c257c4e9cdde2`.
Booted once from stock #155 (`b8dd1da9...`); ADB stayed alive and the
phone returned to stock #155 (`5bfedba0...`, boot_completed=1)
normally. No partition was written.

## Result

At 25.1 s with compiled `stop_stage=8`:

```
firmware_class.path = /vendor/firmware
fx3_kgsl_stop_stage = 8
fx3_kgsl_wdt_sec = 0
fx3_kgsl_last_stage = 7
fx3_kgsl_done_stage = 7
/dev/kgsl-3d0 = character device 505,0 (0666)
```

`done_stage=7` is set only when stage 7 (MMU OOB HFI message) exits
ret=0; the compiled stop then returns before stage 8
(`gpu_start_rb_cp_init`). The MMU out-of-band HFI handshake is
therefore safe. ADB survives and the GPU device node is present.

## Next

1. Build **E5C5 with compiled stop_stage=9** from E5C3 (only
   msm_kgsl.ko; E5C4 is the audio pd_mapper rebuild). Expected stage 8
   (`gpu_start_rb_cp_init`) EXIT ret=0, stage 9 STOP, `done_stage=8`.
2. Then stop10/11; the zap/PAS 1 MiB alignment fix stays for stage
   9/10 (stage 8 clean ringbuffer/CP init would confirm the GPU is
   alive all the way to zap loading).
3. The audio E5C4 build continues in parallel on its own thread.

## Preserved

`run1/identity-pre.txt`, `run1/fastboot-boot.txt`,
`run1/identity-candidate.txt`, `run1/live-stage.txt`,
`run1/identity-post.txt` (stock). The display image has no `su`, so
no live reserve5; sysfs stage params are the evidence.
