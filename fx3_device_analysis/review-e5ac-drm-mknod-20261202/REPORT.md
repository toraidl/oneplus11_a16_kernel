# E5ac: mknod the DRM card in the initramfs root, no chroot

Image `E5ac-drm-mknod.img`
`646e33836173bfb76ca7c5117198d62e3cafc92e2dc1ec90d573014c126d3b71`
(79,880,192 B).  E5t kernel/modules/DTB plus a patched initramfs:

- `init` (`297d9d25…`) keeps the diagnostic child but drops the
  `/proc`/PID-1-root follow entirely.  The child `mkdirat("/dev")` and
  `mknodat("/card0", S_IFCHR|0600, makedev(226,0))` in its own
  initramfs root, then polls `open("/card0")` until the DRM device
  registers, and `execveat`s the helper.  A device node is global and
  is unaffected by the first-stage `switch_root`; the child's rootfs
  stays alive for the helper.
- Diagnostics: `mknod_card0`, `mkdir_dev_fail`, `card_probe` at
  i=0/10/50/100, `card_ready|card_timeout`, `execveat_fail`,
  `execve_fail`.
- `/fx3-drm-test` (`0a1f7bd0…`) tries `/dev/dri/card0` then `/card0`,
  logs `open_try`/`open_ok`, polls the connector up to 20 s, builds a
  1080x2412 XRGB8888 dumb buffer with color bars, one `SETCRTC`, holds
  25 s and logs `FX3SEL E5U`.

## Expected

`mknod_card0 a=0`, `card_probe i=0` with a negative errno (ENXIO/
ENODEV before msm_drm registers), `card_ready`, then
`FX3SEL E5U open_ok path=/dev/dri/card0` (or `/card0`), `connector
id=32 ... modes=14`, `display_ready=1`, `addfb_ok`, `setcrtc_ok`,
`commit_alive_25s`; color bars visible; no SMMU fault, GEM WARN,
Oops or watchdog; clean stock return.

`mknod_card0` failure or `card_timeout` is harness-negative evidence.
A clean `setcrtc_failed` is negative display evidence.  One boot;
stock #155 is the recovery path.
