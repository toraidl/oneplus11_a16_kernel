# E5ak: primary-plane scan/relax + master release on probe_stop

E5aj stopped at `probe_stop step=primary errno=16` (EBUSY) before the
guard or any commit: the splash primary plane has a non-zero FB, or a
second primary plane exists.  E5ak fixes only that harness layer; the
A-only/current-mode/guard test is unchanged.

## Changes vs E5aj

1. `find_primary` logs every compatible primary plane
   (`plane_scan id/fb/crtc/possible`) and accepts a plane already on the
   target CRTC even when its `fb_id` is the splash FB.  Planes on
   another CRTC are skipped.  The first on-CRTC primary is chosen.
2. The `atomic_route` check no longer rejects a non-zero plane FB; it
   only rejects a plane attached to a different CRTC.
3. On any `run_kms` failure (probe_stop / post-commit mismatch), the
   worker performs `DRM_IOCTL_DROP_MASTER`, closes the card fd, logs
   `worker_exit_fail`, and exits.  It no longer idles holding master
   for 50 s, which blocked the Android display stack and the reboot
   path after E5aj.

The private debugfs panic guard is unchanged: `unshare(CLONE_NEWNS)`,
mount debugfs at `/fx3dbg`, verify `dri/0/name` contains `msm_drm`,
write `dri/0/debug/enable=0` and `panic=0` with readback.  No commit
without a verified guard.

## Image

`E5ak-primary-fix.img`
`5c4b403216065148bb67ff9c6859be7fd34586a3a82a8abcf2a5fba499c97f8c`
(79,896,576 B).  E5t kernel/DTB, E5aj ramdisk baseline; only `init` and
`fx3-drm-test` replaced.

| Member | SHA-256 |
| --- | --- |
| `fx3-drm-test` | `9582165d2f3f3274fd9aaaffeec4cfc806d98d196e1fccc66af3e18dee5ec3ee` |
| `init` | `90d0087e369220b3c481333af19df6366168912228c8a9859036fbf7594aaf28` |
| ramdisk | `d52d70a666a8d399c076b40f94c16d4c3fe7e22e1793c917c2d599935a670afd` |

## Expected

`plane_scan` lines; `initial_crtc`/`initial_mode` (currently
`1080x2412x120cmd`); `guard_debugfs`/`guard_result debugfs=1`;
`plane_splash_fb` if the splash FB is present; `buffer frame=A`;
`test_only_result rc=0`; `commit_result rc=0`;
`post_commit_crtc match=1`; `worker_idle holding_card=1`.

The initial mode is already 1080x2412, exactly the E5ag target, so this
run does not test a mode switch.  If A still underflows, the next
investigation is DSC/PPS, DSI clock/PHY and the kickoff path.

## Failure

- `probe_stop step=... errno=...`: worker drops master and exits; the
  system should stay/return healthy; no A frame.
- `guard_stop no_commit=1`: no commit; report the guard errno.
- Any `reg-dump`/`debug-bus`/`Kernel panic`/`kickoff timed out`: stop
  and force-reset.
- A hard hang: the bounded host stops; the operator force-resets.
