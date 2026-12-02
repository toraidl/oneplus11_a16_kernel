# E5aj: A-only current-mode atomic + debugfs panic guard

Merged from the two independent analyses:

- **Sol 6.2**: preserve the active GETCRTC/splash mode, use the DRM
  atomic UAPI, `TEST_ONLY` then one plane-only commit, no B flip, no
  blocking vblank, bounded host.
- **Opus 5.5**: the repeat run's terminal path is the frame-done timeout
  at 6.708 s -> synchronous SDE register dump -> `SDE_DBG_DUMP(0x0,
  "panic")`; `panic_on_err=1`. Disable the dump/panic via the SDE
  debugfs knobs before any commit.

The guard is deliberately strict: **no commit without a verified
debugfs guard**.  The MSM HW-recovery event is registered only as
diagnostic information; it avoids `panic()` but not the dump itself, so
it does not authorize a commit.

## Image

`E5aj-guard-current.img`
`5969b15a666d80648116425f099639d3fa14af5acd1117e8d8fc96a6545940b5`
(79,896,576 B).  E5t kernel `Image-r47m`, DTB `8a3ff3f6`, E5ag ramdisk
baseline; only `init` and `fx3-drm-test` replaced.

| Member | SHA-256 |
| --- | --- |
| `fx3-drm-test` | `214ac3027d3bd64a8c6baa67f566be4cc845186fbed43526e363d9f5fae336a3` |
| `init` | `90d0087e369220b3c481333af19df6366168912228c8a9859036fbf7594aaf28` |
| ramdisk | `dff51d7c496845da63cc08de01a1b9e5bc10eb0f3a80a68c4f716f2784ddce5e` |

## Guard sequence

1. Worker calls `unshare(CLONE_NEWNS)`; if it fails, no mount and no
   commit.
2. Mount debugfs at `/fx3dbg` in the private namespace (no shared-root
   mount, so `SwitchRoot` cannot enumerate it; E5ad's abort cannot
   recur).
3. Read `dri/0/name`, require `msm_drm`.
4. Write `dri/0/debug/enable=0` and `dri/0/debug/panic=0`, read both
   back.
5. If any step fails: log `guard_stop no_commit=1`, optionally register
   the MSM recovery event, return without a commit.

`enable=0` makes `sde_dbg_dump()` return at its first check
(`sde_dbg.c:1487`), so the register dump and the `"panic"` call are
both skipped.  `panic=0` disables `panic_on_err` as a second switch
(`sde_dbg.c:2593`, `sde_dbg.c:1370`).

## A-only KMS sequence

1. SET_MASTER; `DRM_CLIENT_CAP_ATOMIC`.
2. Discover the cached DSI-1 connector and active encoder route;
   GETCRTC and require `fb=0`, `mode_valid=1`, zero x/y and a non-zero
   mode; require that mode to be advertised by the connector.
3. Read connector `CRTC_ID`, CRTC `ACTIVE`/`MODE_ID`, and the unique
   primary plane; require no existing FB and a free/matching plane
   route.
4. Build one full-screen linear XRGB8888 dumb buffer at the initial
   mode with vertical bars.
5. `ATOMIC(TEST_ONLY)` without `ALLOW_MODESET`; re-read GETCRTC and
   require unchanged timing, zero FB and zero offsets.
6. One plane-only `ATOMIC` commit with flags 0; post-commit GETCRTC
   must match the FB and mode.
7. Hold the DRM FD until 50 s; worker/watch heartbeat; close at 50 s.

No B flip, no blocking vblank, no legacy SETCRTC.

## Expected markers

`FX3SEL E5AI_INIT card_ready/helper_fds`; `FX3SEL E5AI task_start`;
`initial_crtc`, `initial_mode`, `mode_compare`, `guard_debugfs`,
`guard_result debugfs=1`, `atomic_route`, `buffer frame=A`,
`test_only_result rc=0`, `commit_begin`, `commit_result rc=0`,
`post_commit_crtc match=1`, `worker_idle holding_card=1`.

A visible frame is the optical endpoint: vertical bars, red at the
left, black at the right, expected at ~3.5 s after boot and held until
something else takes the display.

## Stop

- `guard_stop no_commit=1`: no commit; report the exact errno and stop.
- Any `reg-dump logging`, `debug-bus logging`, `Kernel panic`,
  `kickoff timed out`: stop; the guard failed.
- Two consecutive ADB shell timeouts or no 5.15 ADB within 90 s:
  stop and force-reset.
- No stock return within the bounded wait: force-reset; preserve
  evidence.
