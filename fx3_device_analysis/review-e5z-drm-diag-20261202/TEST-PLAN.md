# E5z single reviewed boot

One temporary `fastboot boot`; the helper is executed automatically by
the patched init root child after PID 1's `switch_root`, no adb
root/push.

## Preflight

Stock PEDM00/OP4E5D, kona, 4.19 #155, `boot_completed=1`, root,
bootloader unlocked, key `d0b8bb1d…`.  Record stock boot ID; clear only
the reserve5 last 2 MiB; save/hash the 64 MiB pre-image.  Arm
`ALLOW_RUN` with image SHA
`b3e91c8f9271c27ccea10ae881c3e72a0320e9b8214c3fa7f42a8339b2faffaa`.

## Boot and capture

1. `timeout 60 fastboot boot E5z-drm-diag.img`.
2. Wait for 5.15 ADB (the helper starts at the DRM card registration,
   before adbd may be up; the reserve5 ring is authoritative).
3. Poll every 2 s for up to ~36 s: `dmesg | grep -aE 'FX3SEL E5Z|FX3SEL
   E5U|setcrtc|commit_|display_ready'`, `ps -A`, `card0-DSI-1/status`.
4. Capture dmesg/status after the poll; observe the panel for bars.
5. Reboot stock; capture post reserve5/tail, pstore and stock ID.
6. Parse reserve5 tail for all `FX3SEL E5Z`/`E5U` records.

## Pass / stop

Pass: `card_ready`, `chroot a=0`, `display_ready=1`, `setcrtc_ok`,
visible bars, no SMMU/fault/WARN/Oops, clean stock return.  A
`card_timeout` or a clean `setcrtc_failed` is negative evidence; do not
rerun E5z without a new image.  STOP on a hard panel/link wedge, no
recovery, or missing capture.
