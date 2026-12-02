# E5ad single reviewed boot

One temporary `fastboot boot`; the helper starts automatically from
the init root child, no adb root/push.

## Preflight

Stock PEDM00/OP4E5D, kona, 4.19 #155, `boot_completed=1`, root,
bootloader unlocked, key `d0b8bb1d…`.  Record stock boot ID; clear only
the reserve5 last 2 MiB; save/hash the 64 MiB pre-image.  Arm
`ALLOW_RUN` with image SHA
`fa105293377888be27ec15236fc76a00c4ecaa84a051ba406dba9213674872cd`.

## Boot and capture

1. `timeout 60 fastboot boot E5ad-drm-framecount.img`.
2. Wait for 5.15 ADB; capture identity, dmesg, DRM and module state.
3. Poll every 2 s for ~50 s: `FX3SEL E5U|E5Z`, `setcrtc`, `commit_`,
   `hold_`, `dbg_`, `traps:`, `untracked`, `SIGKILL`, plus a 15-line
   dmesg tail, a `ps` with pgid, and `card0-DSI-1/status`.  Observe
   the panel for bars throughout.
4. Capture dmesg/status after the poll; then wait for the collector.
5. Reboot stock; capture post reserve5/tail, pstore and stock ID.
6. Parse reserve5 tail for all `FX3SEL E5Z`/`E5U` records (the 4 MiB
   ring fills early; live dmesg carries the later helper lines).

## Pass / stop

Pass: `display_ready=1`, `setcrtc_ok`, five `dbg_hold` lines with
increasing vblank count/framecount and non-zero fps, `hold_end`,
`commit_done`, visible bars, no SMMU/fault/WARN/Oops, clean stock
return.  A missing vblank line with `setcrtc_ok` is partial evidence
(commit accepted, scanout unproven).  STOP on a hard panel/link wedge,
no recovery, or missing capture.
