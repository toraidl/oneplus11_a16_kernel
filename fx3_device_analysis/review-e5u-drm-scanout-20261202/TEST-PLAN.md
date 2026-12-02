# E5u single reviewed boot

One temporary `fastboot boot` of the E5u image.  E5t already validated
the primary DSI connector, panel vote/bind and splash route; E5u adds
only the static `/fx3-drm-test` helper and asks for one real modeset.

## Preflight

Stock PEDM00/OP4E5D, kona, 4.19 #155, `boot_completed=1`, root,
bootloader unlocked from `/proc/cmdline`, key `d0b8bb1d…`.  Record the
stock boot ID, clear only the last 2 MiB of `oplusreserve5`, save/hash
the 64 MiB pre-image.  Arm `ALLOW_RUN` with image SHA
`eab923192f685ca81b31b27bd64f33cb04a01d0d436c5599ecdfda8cfa71756b`.

## Boot and capture

1. `timeout 60 fastboot boot E5u-drm-scanout.img`.
2. On 5.15 ADB: capture `/sys/class/drm/card0-DSI-1/status` and
   `/modes`, `ls /sys/class/drm`, dmesg, modules and identity.
3. Run `timeout 45 adb shell /fx3-drm-test`; save stdout/stderr.  It
   prints modes, buffer/FB/SETCRTC markers and sleeps 25 s.
4. Capture dmesg and the DSI status/modes again; look for SDE commit/
   flip/TE and for `msm_smmu_fault`, GEM WARN, component block, Oops.
5. Observe the panel during the 25 s window (color bars expected).
6. Reboot to stock; capture the post reserve5/tail, pstore, stock ID
   and hashes.  If ADB/stock is lost, use the approved physical stock
   recovery path.

## Pass / stop

Pass requires `setcrtc_ok`, visible color bars, no new SMMU/fault/WARN/
Oops/component block, and healthy stock return.  A clean
`setcrtc_failed` with the printed modes is negative evidence for the
next iteration.  STOP on a hard panel/link wedge, no recovery, or
missing capture; preserve the first run and do not rerun E5u.
