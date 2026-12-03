# E5C1 run 1: stage 5 PDC/RSC ucode passed

Image `60d1700529ee4527edf40781bd139813dae0ce844baafb851a8d82ca4f6f4b61`.
Booted once from stock #155 (`890cc85f...`); ADB stayed alive and the
phone returned to stock #155 (`1c5a7acb...`, boot_completed=1)
normally. No partition was written.

## Result

At 25.1 s with compiled `stop_stage=6`:

```
firmware_class.path = /vendor/firmware
fx3_kgsl_stop_stage = 6
fx3_kgsl_wdt_sec = 0
fx3_kgsl_last_stage = 5
fx3_kgsl_done_stage = 5
/dev/kgsl-3d0 = character device 505,0 (0666)
```

`done_stage=5` is set only when stage 5 (`pdc_rsc_ucode`) exits ret=0;
the compiled stop then returns before stage 6 (`gmu_hfi_start`). PDC /
RSC programming is therefore safe. ADB survives and the GPU device
node is present.

## Next

1. Build **E5C2 with compiled stop_stage=7** from E5C1 (only
   msm_kgsl.ko). Expected stage 6 (`gmu_hfi_start`) EXIT ret=0,
   stage 7 STOP, `done_stage=6`.
2. Then stop8 (stage 7 MMU/HFI), stop9; the zap/PAS 1 MiB alignment
   fix stays for stage 9/10.
3. The audio E5C0 build continues in parallel on its own thread.

## Preserved

`run1/identity-pre.txt`, `run1/fastboot-boot.txt`,
`run1/identity-candidate.txt`, `run1/live-stage.txt`,
`run1/identity-post.txt` (stock). The display image has no `su`, so
no live reserve5; sysfs stage params are the evidence.
