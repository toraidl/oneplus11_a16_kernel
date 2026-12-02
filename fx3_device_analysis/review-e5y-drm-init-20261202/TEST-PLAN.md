# E5y single reviewed boot

One temporary `fastboot boot`; the helper is executed automatically by
the patched init root child, no adb root/push.

## Preflight

Stock PEDM00/OP4E5D, kona, 4.19 #155, `boot_completed=1`, root,
bootloader unlocked, key `d0b8bb1d…`.  Record stock boot ID; clear only
the reserve5 last 2 MiB; save/hash the 64 MiB pre-image.  Arm
`ALLOW_RUN` with image SHA
`028477352a8112f9c680b9711b5182ae0afe6e655ad282d18df77dbbd481373f`.

## Boot and capture

1. `timeout 60 fastboot boot E5y-drm-init.img`.
2. On 5.15 ADB capture identity, dmesg, `/sys/class/drm`,
   `card0-DSI-1` status/modes.
3. Wait ~8–10 s and capture dmesg/status again; the helper should be in
   its 25 s `commit_alive` window.  Observe the panel for color bars.
4. After the collector, capture final dmesg/status and check for
   `setcrtc_ok`/`commit_done`, TE/commit activity, and any `msm_smmu_
   fault`, GEM WARN, component block, Oops or watchdog.
5. Reboot stock; capture post reserve5/tail, pstore and stock ID.

## Pass / stop

Pass: `setcrtc_ok`, visible bars, no new SMMU/fault/WARN/Oops/component
block, clean stock return.  A clean `setcrtc_failed` is negative
evidence.  STOP on a hard panel/link wedge, no recovery, or missing
capture; do not rerun E5y.
