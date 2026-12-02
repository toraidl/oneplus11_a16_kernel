# E5aa single reviewed boot

One temporary `fastboot boot`; the helper starts automatically from
the init root child after PID 1's `switch_root`, no adb root/push.

## Preflight

Stock PEDM00/OP4E5D, kona, 4.19 #155, `boot_completed=1`, root,
bootloader unlocked, key `d0b8bb1d…`.  Record stock boot ID; clear only
the reserve5 last 2 MiB; save/hash the 64 MiB pre-image.  Arm
`ALLOW_RUN` with image SHA
`9e0a23807c5dac53c86e304450a1143be3be17f27542ad1861cbb532ba364432`.

## Boot and capture

1. `timeout 60 fastboot boot E5aa-drm-procfd.img`.
2. Wait for 5.15 ADB; capture identity, dmesg, DRM and module state.
3. Poll every 2 s for ~40 s: `dmesg | grep -aE 'FX3SEL E5Z|FX3SEL E5U|
   setcrtc|commit_|display_ready'`, `ps -A`, `card0-DSI-1/status`.
   Observe the panel for color bars during the helper's 25 s hold.
4. Capture dmesg/status after the poll; then wait for the collector.
5. Reboot stock; capture post reserve5/tail, pstore and stock ID.
6. Parse reserve5 tail for all `FX3SEL E5Z`/`E5U` records (the 4 MiB
   ring filled at ~17 s in E5z, so early child/helper lines are the
   reliable ones).

## Pass / stop

Pass: `card_ready`, `chroot a=0`, `display_ready=1`, `setcrtc_ok`,
visible bars, no SMMU/fault/WARN/Oops, clean stock return.  A
`card_timeout`, `chroot` failure or clean `setcrtc_failed` is negative
evidence; no rerun without a new image.  STOP on a hard panel/link
wedge, no recovery, or missing capture.
