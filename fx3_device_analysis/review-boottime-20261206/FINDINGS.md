# Boot-time / first-UI responsiveness — known evidence (2026-12-06)

## Status

The phone is currently offline from the 8T USB bridge (8T at 30%), so no fresh
boot capture was possible. The evidence below is the best known material and
is sufficient to start localization. Read-only device access is allowed once
the phone returns; do not block on it.

## Prior analysis (camera-neon3 boot, 2026-12-05)

`BOOT-TIME-20261205.md` (full table there):
- boot_completed=1 at ~114.2 s; adb reachable ~12-13 s.
- system_server/PMS ready 39.756 s -> AMS ready 82.669 s: 42.9 s gap (largest).
- AMS ready -> screen enable ~29.4 s; SDE crtc_commit / sde_encoder_helper_wait_for_irq samples through 21-110 s.
- Launcher process/activity starts 90-98 s; SurfaceFlinger stops boot animation 113.4 s.
- Screen was off ~140 s after boot_completed before Launcher resumed/drew (~264-269 s); separate screen-off interval, not boot work.
- Late module loader ~4 s; camera stage non-gating (ends 126.4 s).
- No same-condition stock 4.19 trace was available, so the regression delta is unquantified.

## Newer/fresh material

- `LIVE-06568873.txt`: Sol's read-only capture on the audio boot (boot_id
  06568873-cab4-4a2f-bbb9-2c9637c8505a); includes runtime state, not a full
  boot timeline. Heartbeat v3 on that boot started at uptime 20.15 s.
- `cam3-boot.txt`: FX3 boot markers for the camera boot (296 lines).
- `cam3-events.txt`: `logcat -b events` for the same boot (5782 lines).
- `boot-markers-cumulative.txt`: fx3log/boot.txt across boots (through the
  WiFi/audio sessions), useful for same-boot_id soft restarts and module load.
- Full first-135 s kmsg for the camera boot remains at
  `/tmp/opencode/fx3live/cam3-kmsg-first135.txt` (10.2 MB, not copied here).

## Questions for Sol

1. Build the end-to-end timeline: kernel -> userspace -> boot_completed ->
   Launcher first frame / first input response, using the evidence above.
2. Localize the 42.9 s system_server PMS->AMS gap: which phase/service, and
   what exact additional log/trace (Perfetto boot trace, system_server
   sections) is needed to pin it.
3. Localize the 29.4 s AMS->screen enable: SDE/DSI commit/IRQ waits vs panel
   init vs backlight; specify the exact tracepoints/registers.
4. Explain "first UI response slow": launcher draw, input dispatch, CPU
   frequency/scheduler, storage I/O, dex2oat/ART, logd, SurfaceFlinger jank.
   State which current logs prove vs which need a fresh boot capture.
5. Rank fixes by expected win vs risk, and give exact changes/commands plus a
   single-boot measurement plan that separates kernel, system_server, display
   and launcher contributions. Include a stock 4.19 same-condition control if
   needed.

## Hash pins (known files)

- cam3-boot.txt, cam3-events.txt, BOOT-TIME-20261205.md, LIVE-06568873.txt,
  boot-markers-cumulative.txt: see SHA256SUMS.
