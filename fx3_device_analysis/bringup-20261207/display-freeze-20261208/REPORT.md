# Find X3 display freeze / black screen / 花屏 capture — 2026-12-08 23:57

Device: PEDM00 `7f95dee9`, kernel `5.15.197-o-g5f6c469e916c-dirty`, boot53-class
image (display patches 0001-0004). SELinux Enforcing. All capture via root adb.

This directory preserves the evidence for:

1. the kernel log slot of the boot that hung at ~578 s (captured at the next boot), and
2. the dmesg / SurfaceFlinger / display / power state of the following boot, where
   the user saw a black screen and slight screen corruption (花屏).

The sensor/KSU work is unrelated: `/vendor/lib/modules/5.15/oplus_sensor.ko` was still
the stock 99,728-byte file in this boot (KSU overlay never applied; see below).

## Files

### `freeze-235530/`

Slot 3 of `opporeserve5` (PHOENIX2.0 `oplus_kmsg_wb`), captured by
`/data/adb/service.d/fx3-boot-snapshot.sh` at the next boot.

- `meta.txt` — `bootcount=2196 previous_slot=3 captured=20261208-235530`
- `slot.sha256` — hash of the 2 MiB raw slot (`slot.bin` is not committed)
- `frozen-segment.txt` — reconstructed timeline, uptime 75.6 s .. 578.7 s
  (the current boot's log; later timestamps 951..1317 s in the raw slot are stale
  data from an older reuse of slot 3, wall clock 12:02, not this boot)
- `frozen-tail.txt` — last 200 lines of the frozen segment
- `subsys-events.txt` — subsystem / ramdump / suspend markers from the whole slot

Key facts:

- The current-boot log starts at 75.6 s (oplus_kmsg_wb starts writing there) and
  **ends abruptly at 578.668 s** with a dense APR/glink audio burst:
  `glink_rx_data lcid=4 ... len=40 cmd=9` and
  `apr_rx_dispatch ... op=0x110e8 token=1024 payload=8 svc=4 rc=0`.
  There is no panic, no `PM: suspend entry`, no watchdog and no shutdown sequence.
- Earlier, at 467–491 s, init started `vendor.ss_ramdump` repeatedly (every ~5 s,
  each exiting 255) and `com.oplus.subsys` was active. This is a remote-subsystem
  crash/SSR signature, not a display-only event.
- The APR/glink traffic right before the stop is all successful (`rc=0`, `fifo_rc=0`);
  the system stopped logging in the middle of a message storm.

### `capture-235730/` (taken 2026-12-08 23:57:30, uptime ~133 s)

- `dmesg.txt` — full kernel ring of that boot
- `logcat-crash.txt` — crash buffer (tombstones): camera provider and fingerprint HAL
  aborts, pre-existing and not display-related
- `logcat-display-excerpt.txt` — SurfaceFlinger / display / DSI / fence / timeout lines
- `dumpsys-display.txt`, `dumpsys-sf.txt`, `dumpsys-power.txt`, `dumpsys-sensors.txt`
- `interrupts.txt`

Key facts:

- 322 `[LCD][0][INFO][oplus_panel_cmd_print:97] [S6E3HC3] dsi_cmd:
  qcom,mdss-dsi-adfr-fakeframe-command` lines in ~130 s (bursts at ~60 Hz inside
  a burst), all at INFO level; no `dsi` error / ESD / underrun line in this window.
- The custom `FX3SEL hb ...` heartbeat prints show display commits waiting in
  `sde_encoder_helper_wait_for_irq` / `_sde_encoder_phys_cmd_wait_for_wr_ptr` /
  `sde_encoder_phys_cmd_wait_for_commit_done` / `sde_kms_wait_for_commit_done`
  (e.g. `n=223 ... D0=225:crtc_commit:131 ... nD=1`). This is the wr_ptr
  instrumentation from the display thread, not an error by itself.
- Display was ON (`state ON, committedState ON`), brightness 3352, 1080x2412 @120.
- No tombstone or kernel oops for surfaceflinger/composer in the crash buffer.

### `power/`

- `battery-000633.txt` — captured 2026-12-09 00:06:33 after the OTG cable was
  unplugged: level 15 %, `status=Discharging`, `current_now=-252 mA`
  (instant `Battery current -807 mA`), `usb online=0 present=0 voltage_now=0`,
  `AC powered: false`, `USB powered: false`, charger voltage 0.
- At 23:57:30 (while OTG was attached) the same boot reported
  `mIsPowered=true, mPlugType=1, mBatteryLevel=18`; 9 minutes later the pack was
  at 15 % and discharging. The OTG link therefore supplied at most a fraction of
  the load, or VBUS dropped; it was not charging the pack net-positive.

## Interpretation

Two independent-looking problems are visible and must not be conflated:

1. **Display path (current capture).** The visible black screen + slight corruption
   happened with no DSI error in the ring; the panel was ON and being driven at
   120 Hz with continuous ADFR fake-frame commands. The display thread's own
   19 %-brightness finding may explain black-without-corruption, but the corruption
   and the wr_ptr waits still need the display thread's analysis.

2. **Whole-SoC hang / power (freeze slot + battery).** The hung boot stops logging
   mid-APR-storm with no panic or suspend; USB and WiFi both disappear. The device
   was running from a 15–18 % pack with the OTG link not charging net-positive and
   the 8T host logging charger-chip errors (`mp2650_get_vbus_voltage rc=-13`).
   A low-battery/weak-VBUS brown-out, or an OTG/charger-detection interaction, is a
   credible contributor and must be excluded before blaming the display driver.

The repeated `vendor.ss_ramdump` every 5 s before the stop also points at a remote
subsystem (ADSP/CDSP/SLPI) crash loop, which can independently hang the AP.

## Next steps

1. Charge the Find X3 from a **real wall charger** to >50 % and verify
   `AC powered: true`, `status=Charging`, positive `current_now`.
2. Reproduce **without the 8T OTG cable** (WiFi adb only). If the hang disappears,
   the OTG power/role path is implicated; if it persists, continue with the display
   and subsystem lines.
3. Display thread: analyse the ADFR fake-frame burst and the wr_ptr/commit waits in
   `capture-235730/`; check whether the corruption correlates with a specific
   commit/wr_ptr timeout.
4. Subsystem line: identify which remote processor triggers `vendor.ss_ramdump`
   (the service exits 255 before printing a name) and capture its SSR reason.
