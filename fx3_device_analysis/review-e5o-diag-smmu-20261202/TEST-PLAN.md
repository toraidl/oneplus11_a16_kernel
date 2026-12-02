# E5o single reviewed diagnostic boot

One temporary `fastboot boot` of the E5o image.  The breadcrumbs are
read-only `dev_info`; no behavior change.  Stock 4.19 #155 remains the
recovery endpoint.

## Preflight

- Stock PEDM00/OP4E5D, kona, `4.19.325-perf+ #155`,
  `sys.boot_completed=1`, root, bootloader `unlocked` from
  `/proc/cmdline`, key hash `d0b8bb1d…`.
- Record stock boot ID; resolve `oplusreserve5` = `sdf17`, size
  67,108,864 B; clear only the last 2 MiB; save/hash the 64 MiB
  pre-image; restore enforcing.
- Arm `ALLOW_RUN` with image SHA
  `c31ad1ad1df2fc4e4e43f2a31c49483bd98adfc257421f687bfbc8d1079149d5`.

## Boot

```sh
timeout 60 fastboot -s "$FS" boot E5o-diag-smmu.img
```

Watch for up to 120 s.  If no 5.15 ADB appears but stock 4.19 returns
with a new boot ID, treat it as watchdog recovery and capture the post
tail automatically.  If neither appears, stop and recover physically.

## Evidence to capture

- All `E5N-SDE` and `E5N-SMMU` markers in order, plus the existing
  `sde rsc`, `skip connector`, MDP/DRM and aspace markers.
- `/dev/dri`, `/sys/class/drm`, the two smmu child devices, modules,
  deferred devices and boot ID if ADB is available.
- Full post `oplusreserve5`, tail hash, parser output, pstore.

## Pass / stop

This is a diagnostic run; the useful result is the **last breadcrumb**.
A clean full sequence with `populate_exit ret=0`, `skip connector`, MDP
bind and `card0` with zero connectors is a pass.  Any truncation at a
marker is the finding for the next patch.  STOP on identity mismatch,
ambiguous transfer, no recovery within the window, kernel BUG or a
translation/KMS error.  Do not rebind or re-run.
