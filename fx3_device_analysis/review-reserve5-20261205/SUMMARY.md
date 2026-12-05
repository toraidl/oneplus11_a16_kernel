# oplusreserve5 snapshot, 2026-12-05 18:10Z (PEDM00)

Partition `/dev/block/sdf17` (64 MiB) read via `dd` as root on the stock 4.19
system. Image SHA-256
`c4e67e92bf5772320b8802e27e41497275f592063bdad57f423e7e01cee8b3e8`
(64 MiB, not committed; hash-pinned here).

Parser (stage4): **valid=True**, 364/364 blocks, 8934 main records,
59 durable events, 64 checkpoints, 0 torn, heartbeat valid, ring wrapped,
ckp/kmsg write errors 0.

## Which session is in the ring

Header `boot_magic=0x46583345a6ba9270`; retained main window
t=1048.6–1114.9 s. `boot_progress_final` at 114.1 s shows
`boot_completed=1`, `adbd=running`, `zygote=running`, `usb_state=adb`,
`last_audio_marker=FX3E5BV`. The shutdown at 1114.9 s is the coordinator's
17:18 reboot before the charging test. It is a clean userspace shutdown
(init stopping services, apexd unmount, vold, adbd), not a panic or watchdog.

This matches the KGSL candidate session started 16:58:56Z (uptime ~1115 s
at the 17:18 reboot), not the 123 s charging-neon2 boot.

## Charging-neon2 is not in this ring

No `5.15.197`, `bq28z610`, `888000`, `-517`, or `FX3_KGSL` records are
retained. The `smblib ... rc=-19` lines belong to the KGSL session's stock
charging path. The charging-neon2 boot (17:18:38Z, ~123 s, battery-protection
shutdown) did not create a new ring session, so reserve5 cannot answer the
gauge-probe question. The next charging image must run the FX3ST4 writer, or
the coordinator must capture early dmesg in the first 30 s.

## Key durable events

- `lockup_config` t=2.458 s: panic=0, hung_task_timeout_secs=0, soft/hard
  lockup panic off.
- `boot_progress_first` t=2.467 s: probe=ok.
- `watchdog_config` t=30.172 s: `deadline_s=900 source=default_missing_control
  control_rc=-2` (the 900 s watchdog was armed without the cancel control at
  that point; the session later survived past 900 s).
- `boot_progress_final` t=114.074 s: boot_completed=1, adbd running,
  zygote running, audio card ok.
- `last_known` t=1112.842 s: boot_completed=1, zygote=stopped, adbd=running,
  `udc1=a600000.dwc3:configured`.
- `last_known_alternate` t=1114.849 s: adbd=stopped,
  `udc1=a600000.dwc3:not_attached`, `persist=fork_10306`.
- Shutdown t=1114.890 s: init shutdown service sequence (tombstoned, vold,
  hwservicemanager, ...).

## Artifacts

- `parse/reserve5-log.txt` — 1.26 MB decoded ring text.
- `parse/reserve5-report.json` — header/ring/durable/checkpoint/heartbeat.
- `parse/reserve5-records.jsonl` — 9058 JSON rows.
- Raw image (local only): `/tmp/opencode/fx3live/oplusreserve5-now.img`,
  hash above.
