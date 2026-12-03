# E5BW run 1: stage 2 GMU GDSC/clks passed

Image `47eeefddfe062d508e4acc9b0bd7f02c252a3b1803fa5879a490a0dbea0d7553`.
Booted once from stock #155 (`e8d28141...`); ADB stayed alive and the
phone returned to stock normally. No partition was written.

## Result

At 24.9 s with compiled `stop_stage=3`:

```
firmware_class.path = /vendor/firmware
fx3_kgsl_stop_stage = 3
fx3_kgsl_wdt_sec = 0
fx3_kgsl_last_stage = 2
fx3_kgsl_done_stage = 2
/dev/kgsl-3d0 = character device 1f9,0 (0666)
```

`done_stage=2` is set only when stage 2 (`gmu_gdsc_clks`) exits ret=0;
the compiled stop then returns before stage 3. ADB survives and the GPU
device node is present. Stage 2 GDSC/clock enable is therefore safe.

The live dmesg ring had already wrapped by the 24.9 s capture and the
image has no `su`, so the live reserve5 capture was 46 bytes (failed);
the sysfs stage params are the evidence. The runbook's reserve5 capture
requires a root/su path that this display image does not provide.

## Next

1. Build **E5BX with compiled stop_stage=4** from E5BW (only
   msm_kgsl.ko). Expected stage 3 (`gmu_fw_load`) EXIT ret=0, stage 4
   STOP, `done_stage=3`. Stage 3 loads `a650_gmu.bin` from
   `/vendor/firmware`; the bootconfig path is already proven.
2. Then stop5 (stage 4 `gmu_device_start`), stop6 (stage 5 PDC/RSC),
   etc. The zap/PAS 1 MiB alignment remains for stage 9/10.
3. The audio E5BV image is ready and waits for its own run.

## Preserved

`run1/identity-pre.txt`, `run1/live-stage.txt`,
`run1/dmesg-markers.txt` and the failed 46-byte reserve5 attempt. The
E5BW package is in `review-e5bw-kgsl-stop3-20261203/`.
