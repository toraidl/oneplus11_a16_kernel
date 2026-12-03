# E5BX run 1: stage 3 GMU firmware load passed

Image `72de2c721d72613b685ef246e0c0843aba96098e7897827d4ffcc328f234cf36`.
Booted once from stock #155 (`52ea83c1...`); ADB stayed alive and the
phone is expected back on stock normally. No partition was written.

## Result

At 24.8 s with compiled `stop_stage=4`:

```
firmware_class.path = /vendor/firmware
fx3_kgsl_stop_stage = 4
fx3_kgsl_wdt_sec = 0
fx3_kgsl_last_stage = 3
fx3_kgsl_done_stage = 3
/dev/kgsl-3d0 = character device 505,0 (0666)
```

`done_stage=3` is set only when stage 3 (`gmu_fw_load`, loading
`a650_gmu.bin` from `/vendor/firmware`) exits ret=0; the compiled stop
then returns before stage 4 (`gmu_device_start`). GMU firmware loading
is therefore safe. ADB survives and the GPU device node is present.

## Next

1. Build **E5BY-GPU? no — name E5BZ with compiled stop_stage=5**
   from E5BX (only msm_kgsl.ko). Expected stage 4
   (`gmu_device_start`) EXIT ret=0, stage 5 STOP, `done_stage=4`.
   (E5BY is taken by the audio pd_mapper image; use E5BZ for GPU
   stop5 to avoid collision.)
2. Then stop6/7/8; the zap/PAS 1 MiB alignment fix stays for stage
   9/10.
3. The audio E5BY build continues in parallel.

## Preserved

`run1/identity-pre.txt`, `run1/fastboot-boot.txt`,
`run1/identity-candidate.txt`, `run1/live-stage.txt`. The display
image has no `su`, so no live reserve5; sysfs stage params are the
evidence.
