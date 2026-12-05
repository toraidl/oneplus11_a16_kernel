# Find X3 5.15 "sleep death" — continuous observation guide

Date: 2026-12-06. Applies to every 5.15 candidate (all share the KSU
kernel Image `6f1c834c`, the late-module cohort and the FX3 capture loader,
so a shared-base cause is more likely than per-package bugs).

## 1. First: classify. Five different failures look like "睡死"

| Type | Signature | boot_id | adb | How to confirm |
|---|---|---|---|---|
| A. Framework asleep (not dead) | `mWakefulness=Asleep`, Display OFF, processes alive | same | alive | `input keyevent KEYCODE_WAKEUP` wakes it; input devices present |
| B. Kernel suspend hang | entered suspend, never resumed (or resume hangs) | same | dead during episode | `suspend_stats.success` jumps only on real resume; last kmsg line is `PM: suspend entry` with no exit |
| C. Kernel hang / panic / watchdog | heartbeat+reserve5 stop mid-session, no shutdown record | changes | dead | stock `bootreason` watchdog/panic; reserve5 ring ends without `shutdown_command`; pstore may be empty after PS_HOLD hard reset (DDR lost — empty pstore proves nothing) |
| D. Framework soft reboot (HANS) | zygote/system_server restart, screen black 30–60 s | **same** | alive again quickly | `persist.sys.system.abnormalboot` says `zygote reboot`; `init.svc.hans=restarting`; uptime continuous |
| E. Awake but blank (display stuck) | `mWakefulness=Awake`, brightness value present, panel dark | same | alive | FX3SEL heartbeat repeatedly in `crtc_commit` / `sde_encoder_helper_wait_for_irq`; touch events may still arrive |

Already seen on this port: A (screen timeout + keyguard focus after
`screen_timeout` events), D (HANS `genl_get_family_id failed` →
`OplusHansManager` NPE → zygote reboot, 2026-12-05 23:05), E (SDE commit
waits through ~21–110 s in the boot-time analysis), and touch "death"
that was really the late-module loader not running (stale fx3log pid +
unloaded `oplus_bsp_tp_*` deps; `/dev/input/event3` absent until loaded).

## 2. Continuous observation (deploy on the next 5.15 boot)

Three independent clocks, so any single failure still leaves evidence:

1. **On-device heartbeat** (`fx3-heartbeat.sh`, 10 s cadence → 
   `/data/local/tmp/fx3log/heartbeat.log`): wall time, uptime, boot_id,
   wakefulness, display state, backlight, touchpanel presence, hans state,
   battery capacity, `suspend_stats` success/fail, wakeup_count, focus.
   Lives on /data: survives soft reboots, readable from stock afterwards.
2. **Host/8T poller** (`poller-host.sh`, 10 s cadence): records
   ALIVE/DEAD + boot_id/uptime/wakefulness from outside. The death window
   is bracketed by [last ALIVE, first DEAD]; boot_id change on return
   separates B (same id) from C (new id).
3. **Kernel channels already present**: FX3SEL heartbeat stacks in kmsg
   (repeating same stack = stuck thread, cf. E), reserve5 ring
   (boot_magic + last heartbeat seq + optional `shutdown_command`),
   ramoops console (`/sys/fs/pstore`, warm-reset only), and the
   persistent `/data/local/tmp/fx3log/kmsg.txt`.

Test protocol per boot: leave the phone untouched ≥10 min, let the
poller run, then (a) physical power-key wake test, (b) adb wakeup test,
and record both timestamps. If it "dies" while the poller shows ALIVE
with `wake=Asleep`, it is type A. If ALIVE stops and boot_id changes, C.
If ALIVE stops and boot_id stays, B. If boot_id stays and uptime never
gaps but zygote pids change, D.

## 3. After entering stock: yes, detectable — but collect BEFORE next 5.15 boot

Run `stock-postmortem.sh` in stock #155 first thing. It collects:

- `ro.boot.bootreason` (bootloader / reboot / watchdog / panic …) and the
  abnormal-reboot props (`persist.sys.system.abnormalboot`,
  `...abnormalreboot_type`, `...total_abnormalreboot_count`) — these
  already proved the HANS zygote-reboot case.
- `/sys/pmic_info/pon_reason` if exposed by the stock kernel (PMIC PON
  reason survives in hardware registers; PS_HOLD hard-reset lines such as
  `PM: HARD RESET by PS_HOLD` appear in stock dmesg).
- `/sys/fs/pstore` tar + `/data/debugging/last_kmsg.txt` (stock init copies
  `console-ramoops-0` there at post-fs-data; warm reboot only — a hard
  reset loses DDR, so absence is not evidence of "no panic").
- The 5.15 FX3 logs from /data: `heartbeat.log`, `boot.txt`, `modload.log`,
  `kmsg.txt` tail — these persist across boots and are the primary record.
- dropbox/tombstone listings (framework crashes, incl. system_server).

Then, coordinator-side: `dd` oplusreserve5, parse with
`parse_reserve5_stage4.py`, and check the last session: `boot_magic`
(correlates the exact 5.15 boot), final heartbeat seq/time, and whether a
`shutdown_command` exists. Ring ending silently = abrupt death (B/C);
ring ending with `reboot,bootloader` = intentional reboot, not death.

## 4. Recommended order

1. Boot the HANS candidate first (`1cbd734f`) — removing type-D soft
   reboots makes every later sleep observation unambiguous.
2. Deploy `fx3-heartbeat.sh` + start `poller-host.sh`, run the 10 min
   untouched test, classify A/B/C/D/E from §1.
3. Only then boot charging/camera/audio/vibration/WiFi candidates, each
   with heartbeat already running, so "sleep death" reports carry data.
