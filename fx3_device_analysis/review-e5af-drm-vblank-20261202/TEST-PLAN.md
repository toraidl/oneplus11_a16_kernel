# E5af single reviewed boot

One temporary `fastboot boot`; the helper starts automatically from
the init root child, no adb root/push.

## Preflight

Stock PEDM00/OP4E5D, kona, 4.19 #155, `boot_completed=1`, root,
bootloader unlocked, key `d0b8bb1d…`.  Record stock boot ID; clear only
the reserve5 last 2 MiB; save/hash the 64 MiB pre-image.  Arm
`ALLOW_RUN` with image SHA
`9736e0cb87989d88dc46162461d3e7fc16b1c4b9ffd2f17a1bd35463aa48549c`.

## Boot and capture

1. `timeout 60 fastboot boot E5af-drm-vblank.img`.
2. Wait for 5.15 ADB; capture identity, dmesg, DRM and module state.
3. Poll every 2 s for ~50 s: `FX3SEL E5U|E5Z`, `setcrtc`,
   `post getcrtc`, `vblank_`, `hold_`, `commit_`, `traps:`,
   `untracked`, `SIGKILL`, plus a 15-line dmesg tail, `ps` with pgid
   and `card0-DSI-1/status`.  Observe the panel for bars throughout.
4. Capture dmesg/status after the poll; then wait for the collector.
5. Reboot stock; capture post reserve5/tail, pstore and stock ID.
6. Parse reserve5 tail for all `FX3SEL E5Z`/`E5U` records (the 4 MiB
   ring fills early; live dmesg carries the later helper lines).

## Pass / stop

Pass: `display_ready=1`, `setcrtc_ok`, `post getcrtc` with fb=42 and
mode_valid=1, 10 `vblank_ok` lines with advancing sequence, visible
bars, no SMMU/fault/WARN/Oops, clean stock return.  `vblank_fail`
with `alarm=1` is negative scanout evidence.  STOP on a hard
panel/link wedge, no recovery, or missing capture.
