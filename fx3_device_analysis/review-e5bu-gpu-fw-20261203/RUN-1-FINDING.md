# E5BU run 1: stage 1 firmware/secure gate passed

Image `6e60464271b9f5db01e47e4ecda5fa7058ebde33aaec27e1151044185fae440c`.
Booted once from stock #155; ADB stayed alive, `/dev/kgsl-3d0`
appeared, and the phone returned to stock (`e8d28141...`) normally.
No partition was written.

## Result

At 21.7 s, with the compiled `stop_stage=2`:

```
/sys/module/firmware_class/parameters/path = /vendor/firmware
fx3_kgsl_stop_stage = 2
fx3_kgsl_last_stage = 1
fx3_kgsl_done_stage = 1
fx3_kgsl_wdt_sec = 0
/dev/kgsl-3d0 = crw-rw-rw- 505,0
```

`preemption_init ret=0` was captured on both GPU-open attempts. The
`FX3_KGSL` stage markers were not in the live dmesg ring at the 41 s
capture (audit flood had wrapped it), and the reserve5 partition was
overwritten by the stock boot before the post-reset dump. However,
`fx3_kgsl_done_stage=1` is set only when stage 1 exits with ret=0; E5BT
with the missing firmware had `done_stage=0`. Therefore:

- secure-page allocation: fixed;
- `a650_sqe.fw` and the GMU firmware inside stage 1: loaded from
  `/vendor/firmware` via the kernel bootconfig path;
- stage 1 `rb_ucode_gmu_init` exited ret=0;
- stop_stage=2 stopped before `gmu_gdsc_clks`, so stage 2 is untested.

## Significance

This is the first clean stage 1/2 gate. `/dev/kgsl-3d0` exists and the
GPU open fails cleanly at the deliberate stop, with ADB alive. The
remaining GPU work is the stage 2-11 bisection and then the zap/PAS
1 MiB alignment fix; the secure-buffer and firmware-path blockers are
resolved.

## Next

1. Build **E5BW with compiled `fx3_kgsl_stop_stage=3`** (only
   msm_kgsl.ko changes from E5BU). Expected stage 2 `EXIT ret=0`,
   stage 3 `STOP`, `done_stage=2`. If stage 2 (GMU GDSC/clks) hangs, it
   is the next blocker; if it passes, step 4/5.
2. Preserve reserve5 from the 5.15 image while it is alive (or capture
   the live stage sysfs/dmesg before reboot); the stock boot overwrote
   the post-reset partition this time.
3. Keep the bootconfig `/vendor/firmware` path, the secure_buffer/KGSL
   fixes and the compiled stop stage. The audio E5BV build continues in
   parallel.

## Preserved

`run1/live.txt` (firmware path, stage params, preemption markers),
`run1/identity-post.txt`, and the E5BU package in
`review-e5bu-gpu-fw-20261203/`. No pstore; reserve5 post-reset was
stock-overwritten.
