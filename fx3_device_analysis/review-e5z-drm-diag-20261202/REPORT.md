# E5z: init-root DRM diagnostic + PID-1 root fix

Image `E5z-drm-diag.img`
`b3e91c8f9271c27ccea10ae881c3e72a0320e9b8214c3fa7f42a8339b2faffaa`
(79,880,192 B).  E5t kernel/modules/DTB plus a patched initramfs:

- `init` (`a0f0e827…`) is the E5c/r47m init source plus a root child.  The
  child opens `/fx3-drm-test` (fd kept across the Android first-stage
  `switch_root`), follows `/proc/1/root/dev/dri/card0` until PID 1's new
  root has the DRM card, `fchdir`/`chroot`s into that root, then
  `execveat(fd, "", ..., AT_EMPTY_PATH)` so the helper runs as uid 0.
- Every child step writes `FX3SEL E5Z <step> a=<v> b=<v>` to `/dev/kmsg`
  (`child_start`, `helper_open`, `card_ready|card_timeout`,
  `pid1root_open`, `fchdir`, `chroot`, `execveat_fail`, `execve_fail`,
  plus `parent_fork`).  The reserve5 logger captures any `FX3SEL` line,
  so a pre-devtmpfs message is still recoverable post-run.
- `/fx3-drm-test` (`8fb254c2…`) is the static DRM helper with the props
  EFAULT fix and a new `display_ready` poll: it retries GETRESOURCES /
  GETCONNECTOR for up to 20 s until a connected connector advertises
  modes, then creates a 1080x2412 XRGB8888 dumb buffer with color bars,
  `ADDFB2`/legacy `ADDFB`, `SETCRTC`, holds 25 s and logs `FX3SEL E5U`.

## Expected

`FX3SEL E5Z card_ready` (proves the child survived `switch_root` and the
PID-1-root follow works), `chroot` with `a=0`, then `FX3SEL E5U
drm_test_start`, `connector id=32 ... modes=14`, `display_ready=1`,
`addfb_ok`, `setcrtc_before`, `setcrtc_ok`, `commit_alive_25s`,
`commit_done`; color bars visible during the window; no SMMU fault, GEM
WARN, Oops or watchdog; clean stock return.

A `card_timeout` with `a=400` is evidence the root-follow fix did not
reach the card; a `setcrtc_failed` marker is negative display evidence.
One boot; stock 4.19 #155 is the recovery path.
