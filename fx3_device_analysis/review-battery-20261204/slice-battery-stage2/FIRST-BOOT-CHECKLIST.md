# FIRST-BOOT-CHECKLIST stage2 (battery ownership)

Image: `boot.img` SHA-256 `c22bfd9747b4d78d17b00e6841b8f95cb9a938e89554244dd2693eab57c90713`
Delta vs stage1 (`2cd5d845…`): ramdisk-only, ONE line removed from
`lib/modules/5.15/modules.load` — `qpnp-smb5-main.ko` is no longer
loaded so `fx3_battery_bringup.ko` (still last in load order) owns the
`battery` power_supply name. Image/DTB/bootconfig/all other modules
byte-identical (verify PASS).

Why: on stage1 the shim never loaded (absent from live `lsmod`,
125/126 modules present) — `qpnp-smb5-main.ko` registers `battery`
first and the shim's duplicate `power_supply_register("battery")`
fails. Live evidence on stage1 boot: `capacity` reads `No data
available`, `battery_status [3,2,1,0,Li-ion]` (level 0), yet the box
survived 480 s+ only because BatteryService had not started yet;
all three previous deaths (21:05 / 21:12 / 21:39) are confirmed
`BatteryService.startShutdownActivity` in shutdown-checkpoints.

Expected on stage2 boot:
- `/sys/class/power_supply/battery/capacity` = `80`,
  `status` = `Discharging`, owner is the shim (no smb5 `battery`).
- `dumpsys battery` shows level 80 once BatteryService starts;
  NO `startShutdownActivity`, NO new shutdown-checkpoint.
- Charger supplies (`usb`/`dc`/`main` from smb5) will be ABSENT on
  this observation boot — phone runs off the physical battery.
  USB adb is unaffected (dwc3 path independent of smb5).
- `sys.boot_completed` = `1` becomes reachable; audio triggers
  must be PRE-PLANTED on stock before `fastboot boot` (live planting
  does not work — the helper is one-shot at boot):
  `start\n` (6 B) + `populate\n` (9 B) + `release\n` (8 B) in
  `/data/local/tmp/fx3_{adsp_start,populate_start,bolero_release}`.

Recipe:
1. On stock 4.19: plant the three triggers, verify sizes 6/9/8.
2. `fastboot boot` stage2 image via the 8T OTG chain.
3. Host-side stream: `dmesg` + `logcat -b all -d` every ~2 s,
   plus `capacity`/`status`/`boot_completed` sampling, until the
   device disappears or `boot_completed=1`.
4. Success = `boot_completed=1` on 5.15 with capacity 80 and no
   `BatteryService` shutdown request.
