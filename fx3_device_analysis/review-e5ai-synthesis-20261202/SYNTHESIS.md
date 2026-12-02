# E5ai synthesis: Opus 5.5 vs Sol 6.2

Both analyses used the same evidence: the clean E5ag run, the repeat run
that hard-hung at ~6.8 s, the fastboot top-band photo, Neon's A/B report,
and the E5af/E5ag logs. They ran independently, in separate threads and
output directories.

## Agreement

1. **Terminal path of the repeat run.** The B commit hit
   `_sde_encoder_phys_cmd_handle_wr_ptr_timeout` at 6.363 s and
   `_sde_encoder_phys_cmd_handle_framedone_timeout` at 6.708 s
   (`sde_encoder_phys_cmd.c:680+`), then started
   `SDE_DBG_DUMP(SDE_DBG_BUILT_IN_ALL)`. The log shows
   `reg-dump logging time ... duration_us:26605` at 6.736 s, then the
   capture stops. The driver's `sde_dbg_dump()` is synchronous and, with
   no recovery listener, the handler reaches `SDE_DBG_DUMP(0x0,
   "panic")`; `_sde_dump_array()` calls `panic(name)` when
   `do_panic && panic_on_err` (`sde_dbg.c:1370`). The boot log records
   `evtlog_status: enable:11, panic:1, dump:2`.
2. **The first-frame DSI path is already broken before B.** A has two
   FIFO underflows in the clean run and seven in the repeat, before
   `setcrtc_result` returns. The B/RCG event is a trigger/exposure, not
   the origin of the A underflow.
3. **Preserve the active GETCRTC mode.** Both reject a hard-coded
   1440x3216@120. The next helper must read GETCRTC before SETCRTC and
   use that exact mode for the buffer and commit; the splash timing was
   never logged, so the mode change hypothesis is unproven.
4. **Display-only next image.** GPU/allocator (KGSL, composer3,
   allocator, "output buffer not gpu writeable") stays a separate
   experiment. SurfaceFlinger's abort is at 13.7 s, after the display
   window, and a working HWC would change commit/idle/ESD timing.
5. **No kernel/DTB patch in the first iteration.** The
   `CLK_DONT_HOLD_STATE` dispcc patch is a candidate for a later image
   only if the test proves the PLL is still prepared during idle and
   `state_synced=0`.
6. **Bounded host, physical force-reset.** No unbounded `adb shell`.
   The phone has no watchdog; the operator must force-reset on a hang.

## Differences

| Topic | Opus 5.5 | Sol 6.2 | Assessment |
| --- | --- | --- | --- |
| Hang cause | Frame-done timeout -> SDE dump -> `panic()`; `panic_on_err=1`; panic or a debug-bus MMIO stall after the dump | Same timeout/dump; logs cannot distinguish MMIO stall, lock, or an uncaptured panic | Opus is stronger: the source path calls `panic()` after the dump; the dump itself may stall before the panic line. Either way the guard removes both. |
| Clock fault | The CCF holds the DSI0 link clocks at idle (`sync_state`); B's revote finds the PLL prepared, `dsi_link_hs_clk_start` fails the pclk0 RCG update | Same WARN in the B commit worker; root cause not established from logs | Agree on the observation; the CCF hold is a testable hypothesis. |
| B flip | Keep B1 (inside idle) and B2 (after idle) to discriminate the clock hypothesis | Omit B entirely; one plane-only atomic commit at the current mode | Sol is safer for the first boot; Opus gives more information but needs the panic guard and accepts a second risky commit. |
| Guard | Write `dri/0/debug/enable=0` and `panic=0` with readback; private/detached debugfs mount; fallback HW-recovery event; no commit if the guard fails | No debugfs writes | The source confirms both knobs exist (`sde_dbg.c:2591-2593`); `enable=0` makes `sde_dbg_dump()` return before the dump/panic. The guard is valid but needs approval and a namespace-safe mount. |
| Mount safety | Detached mount (`mount`, open dir fd, `umount2(MNT_DETACH)`, rmdir) | No mount | The detached mount avoids the E5ad persistent-mount abort, but there is a microsecond window where `SwitchRoot` could still enumerate `/fx3dbg`. Add `unshare(CLONE_NEWNS)` before the mount, or mount only after switch_root. |
| Test window | A at splash mode + B1 + B2, 45 s fd, 90 s hang budget | A only at splash mode, 34 s host deadline, 120 s stock wait | Merge: A-only first, guard enabled; B1/B2 in a later image once A is clean. |

## Source verification

- `sde_encoder_phys_cmd.c` timeout handler: `SDE_DBG_DUMP(SDE_DBG_BUILT_IN_ALL)`, then if no `recovery_events`, `SDE_DBG_DUMP(0x0, "panic")`.
- `sde_dbg.c:1487`: `sde_dbg_dump()` returns immediately if the evtlog enable mask lacks `SDE_EVTLOG_ALWAYS`. `enable=0` therefore skips both the register dump and the panic call.
- `sde_dbg.c:2591-2593`: debugfs `enable` and `panic` are writable u32 knobs; `panic` maps to `panic_on_err`.
- `sde_dbg.c:1370`: `_sde_dump_array()` calls `panic(name)` only when `do_panic && panic_on_err && !in_dump`.
- `clk-provider.h:35`: `CLK_DONT_HOLD_STATE` exists in this tree; the dispcc patch is buildable in principle.
- E5ad lesson: any mount left in the shared namespace before `SwitchRoot` aborts init. A detached mount is not a namespace isolation; `unshare(CLONE_NEWNS)` is the safe fix.

## Recommended next image (E5aj)

**Scope: display-only, A only, current GETCRTC mode, panic guard, bounded host.**

1. Init child: same as E5ag (mknod `/card0`, pin kmsg/proc/card fds, exec helper).
2. Helper:
   - `unshare(CLONE_NEWNS)` before any debugfs mount; if it fails, do not mount.
   - Mount debugfs at a private path (or use an existing `/sys/kernel/debug` if visible), open the dir fd, verify `dri/0/name` contains `msm_drm`.
   - Write `dri/0/debug/enable=0` and `dri/0/debug/panic=0`, read both back; if either fails, register the MSM HW-recovery event; if that fails too, **do not commit** and log `guard_stop no_commit=1`.
   - GETCRTC before SETCRTC; require `fb=0`, `mode_valid=1`, a non-zero mode, and the mode advertised by the connector. Use that exact mode for the A buffer and the commit. No fallback mode in the same boot.
   - Build one full-screen linear XRGB8888 dumb buffer with vertical bars; atomic `TEST_ONLY` (no ALLOW_MODESET), re-read GETCRTC, then one plane-only `ATOMIC` commit at the same mode. No B flip, no blocking vblank.
   - Keep the DRM fd open through ~45 s; close at 50 s; parent heartbeat and worker status throughout.
   - Log: `initial_crtc`, `initial_mode`, `mode_compare`, `guard_debugfs`, `atomic_route`, `test_only_result`, `commit_result`, `post_commit_crtc`, `worker_idle`.
3. Host runner: adapt Sol's bounded template (34 s outer deadline, every adb call under `timeout`, 120 s stock wait, physical force-reset). Do not reuse the E5ag runner's unbounded `cap`.
4. Stop conditions: guard failure (no commit), any `reg-dump logging`/`debug-bus logging`/`Kernel panic`, hard hang, missing stock return.
5. Pass: A bars visible, no underflow/RCG/timeout/ESD fault through ~12 s, clean stock return. That proves the current-mode A path; it does not prove B/idle-exit or UI.

## Deferred

- **E5ak**: if E5aj shows the PLL still prepared at idle and `state_synced=0`, build the `CLK_DONT_HOLD_STATE` dispcc patch and test B1/B2.
- **GPU**: separate image with the Luna overlay (GCC/GPUCC, TBU widths, QFPROM, pwrlevel/bus), after the display A path is clean.
- **B1/B2**: only after the A path is clean and the guard is proven.

## Decision needed

- Approve the two debugfs writes (`enable=0`, `panic=0`) as the deliberate hang guard, with readback and no-commit-on-failure.
- Approve `unshare(CLONE_NEWNS)` + private/debugfs mount in the helper (replaces the detached-mount race).
- Confirm the operator can force-reset the phone (power 10-15 s) and that stock #155 recovery is available.
- Choose the merge: A-only + guard (recommended), or Sol's A-only without guard.
