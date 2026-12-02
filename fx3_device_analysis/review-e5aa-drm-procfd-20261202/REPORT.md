# E5aa: pinned /proc fd, PID-1 root follow, init-root DRM modeset

Image `E5aa-drm-procfd.img`
`9e0a23807c5dac53c86e304450a1143be3be17f27542ad1861cbb532ba364432`
(79,880,192 B).  E5t kernel/modules/DTB plus a patched initramfs:

- `init` (`76580c6d…`) keeps the E5z diagnostic child and fixes the
  root transition: at child start it opens `/proc` with `O_DIRECTORY`
  and keeps that fd.  Android first-stage init moves the `/proc` and
  `/dev` mounts into the system root and `switch_root`s PID 1, but the
  pinned procfd stays valid.  The child polls
  `openat(pfd, "1/root/dev/dri/card0")`, then opens `1/root` relative
  to the same fd, `fchdir`/`chroot`s into PID 1's root, and
  `execveat`s `/fx3-drm-test` (fd opened in the initramfs root before
  the move).
- Child diagnostics remain `FX3SEL E5Z <step> a=<v> b=<v>`
  (`child_start`, `helper_open`, `proc_open`, `card_ready|card_timeout`,
  `pid1root_open`, `fchdir`, `chroot`, `execveat_fail`, `execve_fail`).
- `/fx3-drm-test` (`8fb254c2…`) polls the connector for up to 20 s,
  creates a 1080x2412 XRGB8888 dumb buffer with color bars, does
  `ADDFB2`/legacy `ADDFB`, one `SETCRTC`, holds 25 s and logs
  `FX3SEL E5U`.

## Expected

`proc_open` with a non-negative fd, `card_ready`, `pid1root_open`,
`fchdir a=0`, `chroot a=0`, then `FX3SEL E5U drm_test_start`,
`connector id=32 ... modes=14`, `display_ready=1`, `addfb_ok`,
`setcrtc_before`, `setcrtc_ok`, `commit_alive_25s`, `commit_done`;
color bars visible; no SMMU fault, GEM WARN, Oops or watchdog; clean
stock return.

A `card_timeout` with `a=400` means the fd-relative lookup still did
not reach PID 1's card.  A clean `setcrtc_failed` is negative display
evidence.  One boot; stock #155 is the recovery path.
