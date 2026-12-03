# E5C2 run 1: stage 6 GMU HFI start passed

Image `1b1f617a530ec1a6ce4fce0c0332b9220a664ecd83282d8301ee8fb102273d51`.
Booted once from stock #155 (`1c5a7acb...`); ADB stayed alive and the
phone returned to stock #155 (`271aff74...`, boot_completed=1)
normally. No partition was written.

## Result

At 24.5 s with compiled `stop_stage=7`:

```
firmware_class.path = /vendor/firmware
fx3_kgsl_stop_stage = 7
fx3_kgsl_wdt_sec = 0
fx3_kgsl_last_stage = 6
fx3_kgsl_done_stage = 6
/dev/kgsl-3d0 = character device 505,0 (0666)
preemption_init ret=0 (both GPU-open attempts)
```

`done_stage=6` is set only when stage 6 (`gmu_hfi_start`) exits ret=0;
the compiled stop then returns before stage 7 (MMU OOB / HFI msg).
GMU HFI start is therefore safe. ADB survives and the GPU device node
is present.

## Next

1. Build **E5C3 with compiled stop_stage=8** from E5C2 (only
   msm_kgsl.ko). Expected stage 7 (MMU OOB HFI) EXIT ret=0, stage 8
   STOP, `done_stage=7`.
2. Then stop9; the zap/PAS 1 MiB alignment fix stays for stage 9/10.
3. The audio E5C0 run and the GPU stop8 build proceed in parallel.

## Preserved

`run1/identity-pre.txt`, `run1/fastboot-boot.txt`,
`run1/identity-candidate.txt`, `run1/live-stage.txt`,
`run1/identity-post.txt` (stock). The display image has no `su`, so
no live reserve5; sysfs stage params are the evidence.
