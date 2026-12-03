# E5D0 run 3: restarted bootanim lives <3 s, faultcount 2→3, exits 0 — no tombstone

Image `e9207919…` unchanged (ALLOW_RUN-3, attempt-e9207919/run.txt).
Booted once from stock #155 (`f7b3c20b…`); candidate
(`e2202a8f…`) alive past 118 s with ADB. `adb reboot` to stock
#155 (`2545eb30…`) afterwards. No partition written.

Booting-OKAY host 06:56:57 UTC. Poll 20–40 s device uptime @~0.9 s
period (adb latency; 24 samples).

## Lifecycle (poll + restart)

- 20–39.5 s: `ba=none` throughout, `init.svc.bootanim=stopped`;
  `system_server` absent until 26.0 s (pid 2057); zygote64=732.
  Pipe already idle (`commits=25 kickoffs=1`, bl_req flips
  400↔4095 with ESD reads — ESD pump alive, no producer).
- `faultcount=2` in ALL 24 pre-restart samples (baseline ≥2 from
  the original 13.86 s bootanim life — its death unobserved).
- 55.9 s: `setprop ctl.start bootanim` rc=0 → pid 4058 `running`.
  By 58.6 s: `ba=none`, `stopped`, `exit=0`. Lived <3 s.
- At death: `faultcount 2→3`, `commits 25→28`, `kickoffs 1→4`
  (it presented ~3 commits), screencaps at +5/+12 s identical
  black (`e1496ee9…`). Final (88 s): faultcount=3, commits=28,
  kickoffs=4, fb=234 — frozen again. No BootAnimation layer ever.
- `ro.boottime.bootanim=13.86 s` (original instance started);
  `sys.init.updatable_crashing=1` (qti-modem-daemon-0 at capture).

## Crash buffer (165 KB): no bootanim tombstone

Zero `bootanim` mentions. Tombstones are: 2× early `init`
SIGABRT (device-clock 02:48, second-stage), 6× camera provider
`android.hardware.camera.provider@2.4-service_64` SIGABRT
(14:57:13–40, i.e. ~13–40 s uptime — vendor camera HAL crash
loop), 1× `oplus_sensor_fb`. Framework is crash-restarting around
the media/camera HALs; system_server only appears at 26 s.
bootanim (both instances) died with exit=0 and no debuggerd
record — clean exit, not a crash.

## Opus table scoring

- Row 1 (GPU/KGSL path): PARTIAL. `faultcount>0` recorded via
  sysfs (2→3 during the restart window, commits+3/kickoffs+3 at
  the same time), but NO tied backtrace, no Adreno/GSL frames, no
  SMMU/KGSL fault in the surviving dmesg (final 135 KB wrapped,
  zero kgsl/fault lines). The increment could belong to another
  context (SF holds 3). Not enough to trigger conditional E5D3.
- Rows 2–4 (clean exit / framework restart / never started):
  original instance (13.86 s, pre-poll) unclassifiable — died
  before first ADB with no record. Restarted instance: clean
  exit-0 after 3 commits, no crash — favors userland logic or a
  deliberate quit (missing content path?) over a crash. Camera
  HAL crash loop + late system_server + updatable_crashing favor
  framework instability as the environment, not the cause.
- Row 5 (restarted renders): FALSE — screencaps black.
- Row 6 (renders but panel black): FALSE.

## Deviations

- Host streams (`logcat -w`, `dmesg -w` via nohup &) captured
  0 bytes: background children die with the tool call. Crash
  buffer + 0.5 s poll + restart-poll covered the lifecycle
  instead; early-window (13–20 s) logcat remains a gap.
- `pkill -f "adb -s …"` matched the invoking shell and killed it
  (exit 143); recovered with pattern-free invocations. No device
  impact; reboot-to-stock completed normally after.
- Poll period ~0.9 s (adb latency), not 0.5 s; 20 s start (first
  ADB), not 7 s — the 13–20 s window (original bootanim death)
  is unobserved and remains the key gap.

## Preserved

`run3/identity-pre.txt`, `run3/host-times.txt`,
`run3/fastboot-boot.txt`, `run3/identity-candidate.txt`,
`run3/poll.txt` (24 samples), `run3/restart.txt`,
`run3/restart-poll.txt`, `run3/screen-restart-5s.png`,
`run3/screen-restart-12s.png`, `run3/logcat-crash.txt` (165 KB),
`run3/getprop.txt`, `run3/final-state.txt`,
`run3/sf-list-final.txt`, `run3/dmesg-final.txt` (135 KB, wrapped),
`run3/logcat-stream.txt` + `dmesg-stream.txt` (0 B, failed),
`run3/identity-after.txt` (stock).
