# E5y: init-root DRM modeset

Image `E5y-drm-init.img`
`028477352a8112f9c680b9711b5182ae0afe6e655ad282d18df77dbbd481373f`
(79,880,192 B).  E5t kernel/modules/DTB plus a patched initramfs:

- `init` (`cf1d0c66…`) is the exact E5c/r47m init source plus a root
  child: it opens `/fx3-drm-test` (fd kept across switch_root), waits
  for `/dev/dri/card0`, then `execveat(fd, "", ..., AT_EMPTY_PATH)`.
- `/fx3-drm-test` (`acd04a0f…`) is the static DRM helper (props EFAULT
  fixed).  It runs as uid 0 from the init context, so `SET_MASTER` and
  `SETCRTC` are permitted without `adb root`.

The helper reads the connected DSI connector's 14 modes, creates a
1080x2412 XRGB8888 dumb buffer with color bars, `ADDFB2`/legacy ADDFB,
`SETCRTC` to the preferred mode, holds 25 s and logs `FX3SEL E5U`
markers to `/dev/kmsg`.

## Expected

`FX3SEL E5U connector id=32 ... modes=14`, `addfb_ok`,
`setcrtc_before`, `setcrtc_ok`, `commit_alive_25s`, `commit_done` in
dmesg/reserve5; color bars visible during the window; no SMMU fault,
GEM WARN, component block, Oops or watchdog; clean stock return.

A `setcrtc_failed` with the marker is negative evidence.  The helper
runs before the Android composer; a later composer may take over after
the 25 s window.  One boot; stock #155 physical recovery available.
