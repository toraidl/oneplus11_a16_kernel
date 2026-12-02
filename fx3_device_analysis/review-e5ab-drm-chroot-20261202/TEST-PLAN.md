# E5ab single reviewed boot

One temporary `fastboot boot`; the helper starts automatically after
PID 1's switch_root, no adb root/push.

## Preflight

Stock PEDM00/OP4E5D, kona, 4.19 #155, `boot_completed=1`, root,
bootloader unlocked, key `d0b8bb1d…`.  Record stock boot ID; clear only
the reserve5 last 2 MiB; save/hash the 64 MiB pre-image.  Arm
`ALLOW_RUN` with image SHA
`a4630077e6de249a5df168b7f460970be229ed1f1e6b49730258f53ba3211301`.

## Boot and capture

1. `timeout 60 fastboot boot E5ab-drm-chroot.img`.
2. Wait for 5.15 ADB; capture identity, dmesg, DRM and module state.
3. Poll every 2 s for ~40 s: `dmesg | grep -aE 'FX3SEL E5Z|FX3SEL E5U|
   setcrtc|commit_|display_ready'`, `ps -A | grep -E ' init$|fx3'`,
   `card0-DSI-1/status`.  Observe the panel for bars.
4. Capture dmesg/status after the poll; then wait for the collector.
5. Reboot stock; capture post reserve5/tail, pstore and stock ID.
6. Parse reserve5 tail for all `FX3SEL E5Z`/`E5U` records (the 4 MiB
   ring filled at ~14.5 s in E5aa, so the early child/helper lines are
   authoritative).

## Pass / stop

Pass: `erofs_root`, `chroot a=0`, `card_ready`, `display_ready=1`,
`setcrtc_ok`, visible bars, no SMMU/fault/WARN/Oops, clean stock
return.  `erofs_timeout`, `card_timeout` or a clean `setcrtc_failed`
is negative evidence; no rerun without a new image.  STOP on a hard
panel/link wedge, no recovery, or missing capture.
