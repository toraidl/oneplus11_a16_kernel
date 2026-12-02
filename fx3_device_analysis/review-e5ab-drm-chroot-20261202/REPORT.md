# E5ab: erofs-root chroot at switch_root, then DRM modeset

Image `E5ab-drm-chroot.img`
`a4630077e6de249a5df168b7f460970be229ed1f1e6b49730258f53ba3211301`
(79,880,192 B).  E5t kernel/modules/DTB plus a patched initramfs:

- `init` (`02b60291…`) keeps the diagnostic child and pins `/proc`
  before the first-stage mount move.  It probes the direct
  `openat(pfd, "1/root/dev/dri/card0")` path once for the record, then
  follows `1/root` through the pinned procfd until `fstatfs` reports
  the EROFS system root, `fchdir`/`chroot`s into it (the exact
  fx3-early-adb technique, which succeeded at 3.645 s), and only then
  polls `/dev/dri/card0` in the new root and `execveat`s the helper.
- Child diagnostics: `child_start`, `helper_open`, `proc_open`,
  `direct_probe` (errno of the E5aa path), `erofs_root`, `fchdir`,
  `chroot`, `root_wait`, `card_ready|card_timeout`, `execveat_fail`,
  `execve_fail`.
- `/fx3-drm-test` (`8fb254c2…`) polls the connector up to 20 s,
  builds a 1080x2412 XRGB8888 dumb buffer with color bars, does
  `ADDFB2`/legacy `ADDFB`, one `SETCRTC`, holds 25 s and logs
  `FX3SEL E5U`.

## Expected

`direct_probe` (negative with an errno is fine), `erofs_root` at ~3.6 s,
`fchdir a=0`, `chroot a=0`, `card_ready`, then `FX3SEL E5U
drm_test_start`, `connector id=32 ... modes=14`, `display_ready=1`,
`addfb_ok`, `setcrtc_ok`, `commit_alive_25s`; color bars visible; no
SMMU fault, GEM WARN, Oops or watchdog; clean stock return.

`erofs_timeout` or `card_timeout` is harness-negative evidence.  A
clean `setcrtc_failed` is negative display evidence.  One boot; stock
#155 is the recovery path.
