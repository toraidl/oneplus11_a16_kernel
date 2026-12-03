# E5BZ run 1: stage 4 GMU device start passed

Image `5e298dbdf04f3a1811c87e2f8347bc24179817c7f1686ccd5511dc7b6dcf5c61`.
Booted once from stock #155 (`071530f1...`); ADB stayed alive and the
phone returned to stock #155 (`890cc85f...`, boot_completed=1)
normally. No partition was written.

## Result

At 24.1 s with compiled `stop_stage=5`:

```
firmware_class.path = /vendor/firmware
fx3_kgsl_stop_stage = 5
fx3_kgsl_wdt_sec = 0
fx3_kgsl_last_stage = 4
fx3_kgsl_done_stage = 4
/dev/kgsl-3d0 = character device 505,0 (0666)
```

`done_stage=4` is set only when stage 4 (`gmu_device_start`) exits
ret=0; the compiled stop then returns before stage 5
(`pdc_rsc_ucode`). GMU device start is therefore safe. ADB survives
and the GPU device node is present.

## Next

1. Build **E5C1 with compiled stop_stage=6** from E5BZ (only
   msm_kgsl.ko; E5C0 is the audio pd_mapper rebuild). Expected stage 5
   (`pdc_rsc_ucode`) EXIT ret=0, stage 6 STOP, `done_stage=5`.
2. Then stop7 (stage 6 `gmu_hfi_start`), stop8 (stage 7 MMU/HFI),
   stop9; the zap/PAS 1 MiB alignment fix stays for stage 9/10.
3. The audio E5C0 build continues in parallel on its own thread.

## Preserved

`run1/identity-pre.txt`, `run1/fastboot-boot.txt`,
`run1/identity-candidate.txt`, `run1/live-stage.txt`,
`run1/identity-post.txt` (stock). The display image has no `su`, so
no live reserve5; sysfs stage params are the evidence.
