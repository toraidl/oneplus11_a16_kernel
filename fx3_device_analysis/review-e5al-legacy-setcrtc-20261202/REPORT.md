# E5al: legacy SETCRTC at the current mode, validated guard

E5ak validated the private debugfs panic guard but the vendor SDE
rejected the plane-only `ATOMIC(TEST_ONLY)` request with EINVAL.  E5al
keeps the guard and uses the proven legacy `DRM_IOCTL_MODE_SETCRTC` at
the active `1080x2412x120cmd` mode, with one vertical-bar A FB.  No B,
no atomic plane-only request.

## Image

`E5al-legacy-setcrtc.img`
`5c98f545f1775d0a38285d65eb8398a7ffe57eb06bd8c97955f8be478c042657`
(79,896,576 B).  E5t kernel/DTB, E5ak ramdisk baseline; only `init` and
`fx3-drm-test` replaced.

| Member | SHA-256 |
| --- | --- |
| `fx3-drm-test` | `de4ee99200517ee10724c42a68865a3f102cd782fc5e1106887994f97313c4c4` |
| `init` | `90d0087e369220b3c481333af19df6366168912228c8a9859036fbf7594aaf28` |
| ramdisk | `b38a73039b3260a98f777acf984c798aefbeeed70ffc21f6911cd4c5958daf9b` |

## Sequence

1. SET_MASTER; read the active connector/CRTC; GETCRTC and require
   `fb=0`, `mode_valid=1`, the connector-advertised mode
   (`1080x2412x120cmd`).  Log `plane_scan` for context.
2. `unshare(CLONE_NEWNS)`; private debugfs mount; verify `dri/0/name`
   contains `msm_drm`; write `enable=0` and `panic=0` with readback.
   No commit without `guard_result debugfs=1`.
3. Build the A FB at the current mode with vertical bars.
4. Legacy `DRM_IOCTL_MODE_SETCRTC` with one connector, the current mode
   and A; GETCRTC and require the FB/mode match.
5. At 12 s, `DROP_MASTER` but keep the FB fd open until 50 s; the
   Android display stack and a bounded reboot are no longer blocked.
6. On any failure before the commit, `DROP_MASTER` and close
   immediately; the watch reaps the worker.

## Expected

`plane_scan`, `guard_debugfs ok=1`, `guard_result debugfs=1`,
`buffer frame=A`, `setcrtc_begin`, `setcrtc_result frame=A rc=0`,
`post_commit_crtc match=1`, `master_release_begin/end`,
`worker_idle holding_card=1`.

A is vertical bars, red left, black right, expected at ~3.5 s and held
until the 12 s master release.  The DSI FIFO underflow may recur before
`setcrtc_result`; the guard only suppresses the SDE register dump and
panic, not the underflow.  If `kickoff timed out` appears, the guard
should skip the dump/panic; the A may freeze.

## Stop

- `guard_stop no_commit=1`: no commit; report the guard errno.
- Any `reg-dump logging`, `debug-bus logging`, `Kernel panic`: guard
  failed; stop and force-reset.
- `kickoff timed out`: stop; the guard should have prevented the dump,
  but the display path is still faulty.
- Two ADB shell timeouts or no stock return: stop; force-reset.
