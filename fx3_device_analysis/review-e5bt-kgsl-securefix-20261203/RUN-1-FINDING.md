# E5BT run 1: secure-page fix works; a650_sqe.fw missing

Image `828bd2d8011e3cb97cdb1ed148ff8683c29e5833a3a95a7489485c67e2affb0d`.
Booted once from stock #155; ADB stayed alive, `/dev/kgsl-3d0`
appeared, and the phone returned to stock (`293cc0e7...`) normally. No
partition was written.

## Secure-page fix succeeded

reserve5 (510 valid blocks) shows:

```
FX3_KGSL: first_boot ENTER attempt=1 stop_stage=2 wdt_sec=0
FX3_KGSL: stage 1 ENTER rb_ucode_gmu_init
FX3_KGSL: preemption_init ret=0
kgsl-3d 3d00000.qcom,kgsl-3d0: Direct firmware load for a650_sqe.fw failed with error -2
kgsl kgsl-3d0: request_firmware(a650_sqe.fw) failed: -2
FX3_KGSL: stage 1 EXIT rb_ucode_gmu_init ret=-2
FX3_KGSL: first_boot FAILED ret=-2 last_stage=1 done_stage=0
```

The previous NULL dereference in `kgsl_alloc_secure_pages` is gone; the
secure preemption record allocation completes (`preemption_init ret=0`).
Stage 1 now returns a clean `-ENOENT` instead of wedging. `/dev/kgsl-3d0`
exists and ADB survives; the GPU open fails and SurfaceFlinger retries.

## Next blocker: a650_sqe.fw not found

The 5.15 `request_firmware(a650_sqe.fw)` fails with `-2` even though the
boot cmdline has `firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image`
and `/vendor/firmware_mnt` mounted at 6.59 s. The stock 4.19 GPU path
loads this firmware (the stock log shows the sysfs fallback for
`a650_zap.mdt`). The 5.15 image needs the file in its search path, or
the path/list handling corrected. The same likely applies to
`a650_gmu.bin` and `a650_zap.mdt`.

## Next

- Codex Sol 6.2: inspect the stock `/vendor/firmware` and
  `/vendor/firmware_mnt/image` layout for `a650_sqe.fw`, `a650_gmu.bin`
  and `a650_zap.mdt`; verify the 5.15 `firmware_class.path` parsing and
  the request_firmware search order. Build E5BU from E5BT with the
  missing firmware added to the initramfs (or the path corrected); keep
  the secure-page fix and compiled stop_stage=2.
- Expected after the fix: stage 1 EXIT ret=0, stage 2 STOP,
  done_stage=1. Then step 3/4/5.
- reserve5 remains the evidence path; no pstore, no sysfs/root write.

## Preserved

`run1/oplusreserve5.img` (64 MiB), `run1/parsed/reserve5-log.txt`,
`run1/live-dmesg.txt`, `run1/identity-post.txt`. The E5BT image/package
is in `review-e5bt-kgsl-securefix-20261203/`.
