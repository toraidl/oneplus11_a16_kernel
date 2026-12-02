# E5ad: fixed display_ready, setsid, DPU vblank/framecount proof

Image `E5ad-drm-framecount.img`
`fa105293377888be27ec15236fc76a00c4ecaa84a051ba406dba9213674872cd`
(79,880,192 B).  E5t kernel/modules/DTB plus a patched initramfs:

- `init` (`297d9d25…`, same as E5ac) mknods `/card0` (226:0) in its
  own initramfs root, polls it until msm_drm registers, then
  `execveat`s the helper.  No `/proc`, chroot or switch_root
  dependency.
- `/fx3-drm-test` (`3866c14a…`):
  - `display_ready` now zeroes `count_crtcs`, `count_encoders` and
    `count_fbs` before its second GETRESOURCES.  E5ac left them
    non-zero with NULL pointers, so every attempt failed with EFAULT
    and wasted 20 s.
  - `setsid()` plus SIGTERM/SIGINT/SIGHUP ignore, to survive a
    process-group kill like the one that ended E5ac at ~40 s.
  - mounts debugfs at `/debug` and reads
    `/debug/dri/0/crtc126/status` after SETCRTC and every 4 s during a
    20 s hold; logs the `vblank fps:... count:... total_framecount:...`
    line and the framecount.
  - tries `/dev/dri/card0` then `/card0`, creates a 1080x2412
    XRGB8888 dumb buffer with color bars, ADDFB, one SETCRTC, holds
    20 s, logs `hold_begin_20s`, five `dbg_hold` vblank lines,
    `hold_end`, `commit_done`.

## Expected

`debugfs_mount_ok`, `display_ready=1` within a few seconds,
`setcrtc_ok`, `dbg_after_setcrtc` (may be zero), then `dbg_hold` lines
with increasing `count`/`total_framecount` and a non-zero fps, five
times, `hold_end`, `commit_done`.  Visible color bars for ~20 s; no
SMMU fault, GEM WARN, Oops or watchdog; clean stock return.

A `debugfs_mount_failed` or `no_vblank` is harness-negative evidence.
`display_ready=0` with a longer wait means the connector really was
not ready.  One boot; stock #155 is the recovery path.
