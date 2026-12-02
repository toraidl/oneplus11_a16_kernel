# E5ac result: first successful SETCRTC / atomic commit

Run `e4f-e5ac-run-20261202T045701Z`, image
`646e33836173bfb76ca7c5117198d62e3cafc92e2dc1ec90d573014c126d3b71`,
stock pre boot_id `cbc92b35`, post boot_id `c5355e72`.

## Pipeline

The init child's `mknodat("/card0", 226:0)` in its own root works
(`mknod_card0 a=0`), `card_probe a=0 b=-19` (ENODEV before the driver
registers), `card_ready a=17 b=5` at 3.25 s.  The helper's
`/dev/dri/card0` lookup is ENOENT in the old root (`open_try errno=2`)
but `/card0` opens (`open_ok path=/card0`), and `SET_MASTER` succeeds
(`set_master_ok`).

`display_ready` spent its full 20 s at 0, then the scan found
`connector id=32 type=16 type_id=1 status=1 modes=14 encoder=31`,
`encoder crtc=126 possible=0x3f`, created a 1080x2412 XRGB8888 dumb
buffer (pitch 4352, 10,498,048 B), `ADDFB2`/legacy `ADDFB fb=42`, and
issued:

```
setcrtc_before conn=32 crtc=126 fb=42 1080x2412@120
... msm_atomic_commit [msm_drm]
    drm_atomic_commit
    drm_atomic_helper_set_config
    drm_mode_setcrtc
setcrtc_ok conn=32 crtc=126 fb=42
commit_alive_25s
```

This is the first accepted `SETCRTC` and DPU atomic commit on the
primary DSI path in this project.

## Caveats

- `display_ready=0 waited_ms=20000` is a helper bug, not display
  state: `display_ready` left `count_crtcs/count_encoders/count_fbs`
  non-zero with NULL pointers on its second GETRESOURCES, so the
  kernel copy failed with EFAULT every attempt.  The later scan (same
  ioctls with zeroed "don't care" counts) works.
- The helper process disappears between poll 9 (~39 s) and poll 10
  (~41 s), before its 25 s hold would end, with no `commit_done` and
  no crash line in the captured window.  The kill source is unknown;
  `setsid` + signal ignores are added in E5ad.
- No camera/photo proof of the bars; visible output is not yet
  confirmed.  `card0-DSI-1` stayed connected, no SMMU fault, GEM WARN,
  component block or Oops, and the phone returned to stock #155
  cleanly.

## Disposition

E5ac is positive evidence for the DRM modeset path.  E5ad fixes the
display_ready EFAULT, reads `crtc126/status` vblank/framecount from
debugfs to prove scanout, holds 20 s, and adds `setsid`/signal ignores.
