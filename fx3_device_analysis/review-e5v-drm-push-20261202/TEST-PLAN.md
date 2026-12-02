# E5v single reviewed boot

One temporary `fastboot boot` of E5v.  The helper is host-pushed; the
image contains only the E5t display/kernel plus a helper hash marker.

## Preflight

Stock PEDM00/OP4E5D, kona, 4.19 #155, `boot_completed=1`, root,
bootloader unlocked, key `d0b8bb1d…`.  Record stock boot ID; clear only
the reserve5 last 2 MiB; save the 64 MiB pre-image.  Arm `ALLOW_RUN`
with image SHA
`324bb17dc14abe535ae8e6254db4998b2ec07e1fd1ce17809a6da42507250ded`.

## Boot and capture

1. `timeout 60 fastboot boot E5v-drm-push.img`.
2. On 5.15 ADB capture identity, dmesg, `/sys/class/drm` and
   `card0-DSI-1` status/modes.
3. Verify the host helper SHA `e1058f…`; `adb push` it to
   `/data/local/tmp/fx3-drm-test`, `chmod 755`, then
   `timeout 45 adb shell /data/local/tmp/fx3-drm-test`.
4. Capture helper stdout/stderr, post-run dmesg and DSI status/modes;
   observe the panel for the 25 s color-bar window.
5. Reboot stock; capture post reserve5/tail, pstore and stock ID.
   If ADB/stock is lost, use the approved physical stock recovery path.

## Pass / stop

Pass: `setcrtc_ok`, visible color bars, no new SMMU/fault/WARN/Oops/
component block, healthy stock return.  A clean `setcrtc_failed` with
modes is negative evidence for the next iteration.  STOP on a hard
panel/link wedge, no recovery, or missing capture; preserve the run and
do not rerun E5v.
