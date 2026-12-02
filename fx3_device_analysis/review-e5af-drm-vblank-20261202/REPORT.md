# E5af: DRM vblank proof, no debugfs mount

Image `E5af-drm-vblank.img`
`9736e0cb87989d88dc46162461d3e7fc16b1c4b9ffd2f17a1bd35463aa48549c`
(79,880,192 B).  E5t kernel/modules/DTB plus a patched initramfs:

- `init` (`297d9d25…`) mknods `/card0` (226:0) in its own root, polls
  it until msm_drm registers, then `execveat`s the helper.  No
  `/proc`, chroot or switch_root dependency.
- `/fx3-drm-test` (`b201ebee…`): fixed `display_ready` (zeroes
  crtc/encoder/fb counts on the second GETRESOURCES), `setsid` plus
  SIGTERM/SIGINT/SIGHUP ignores, one 1080x2412 XRGB8888 SETCRTC, then:
  - `GETCRTC` after the mode set (`post getcrtc fb=.. mode_valid=..`).
  - 10 x (`sleep 2`; `DRM_IOCTL_WAIT_VBLANK` with a 2 s `alarm`).
    Each success logs `vblank_ok i=.. seq=..`; the sequence comes from
    the kernel's CRTC vblank counter, so increasing values prove the
    DPU/DSI pipeline is producing vblanks (real scanout).
  - `hold_end`, `commit_done`.

No debugfs mount: E5ad showed that first-stage `SwitchRoot` enumerates
**every** mount in the old root and moves it to `/system/<path>`; the
new root is EROFS, so `mkdir` fails and init aborts.  The vblank ioctl
needs no mounts.

## Expected

`display_ready=1`, `setcrtc_ok`, `post getcrtc fb=42 mode_valid=1
1080x2412`, then 10 `vblank_ok` lines with non-decreasing `seq` over
20 s, `hold_end`, `commit_done`.  Color bars visible for ~20 s; no
SMMU fault, GEM WARN, Oops or watchdog; clean stock return.

`vblank_fail` with `alarm=1` means no vblank arrived within 2 s (no
scanout).  One boot; stock #155 is the recovery path.
