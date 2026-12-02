# E5y result: helper not executed

Run `e4f-e5y-run-20261202T042350Z`, image
`028477352a8112f9c680b9711b5182ae0afe6e655ad282d18df77dbbd481373f`,
stock pre boot_id `9458aa0b`, post boot_id `39ffd1f2`.

## What happened

5.15 ADB came up ~11 s after `fastboot boot`.  `/dev/dri/card0` and
`/sys/class/drm/card0-DSI-1` (connected) existed at that point and the
E5t module set was live (`msm_drm`, `arm_smmu`).  No `FX3SEL E5U`
record appeared in dmesg, and none in the 9,389 reserve5 records.

The patched init child was forked immediately before `exec
/init.stock`, i.e. before Android first-stage `switch_root`.  It
polled `/dev/dri/card0` against its own (initramfs) root.  Android
first-stage init moves the `/dev` mount into the system root and
`switch_root`s PID 1, so the child's `/dev/dri/card0` never appeared;
after 400 x 100 ms it returned silently.  The helper and its modeset
were never reached.

No SMMU fault, GEM WARN, component block or Oops; the phone returned
to stock #155 (`boot_id 39ffd1f2`).  This is a harness/root-transition
failure, not a kernel regression.

## Evidence

- `live-drm.txt`: card0, renderD128, sde-crtc-0..5, DSI-1 connected.
- `live-dsi-window.txt`: `adb: device '7f95dee9' not found` (adbd
  briefly restarted during the collector window; recovered).
- `live-dmesg*.txt`, `opusreserve5-post.img.parsed/`: no `E5U` or
  `setcrtc` line.
- `oplusreserve5-post.img` sha256
  `3da91283270ed802d59c3c70ab46b4f3c15c079da8a33507439c0dc8839ae2ea`.

## Disposition

E5y is negative evidence for the pre-switch_root absolute-path design.
The fix is to resolve through PID 1's root (`/proc/1/root`) and chroot
before exec; E5z tests that.
