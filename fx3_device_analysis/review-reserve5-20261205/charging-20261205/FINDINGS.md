# oplusreserve5 + charging-neon2 second runtime (2026-12-05 21:55-22:01)

## reserve5 ring

The last ring session is the **WiFi image**, not charging-neon2:

- boot_magic 0x465833454d0072f3 (different from the earlier KGSL session 0x46583345a6ba9270).
- boot_progress_final at 118.556 s: boot_completed=1, adbd running, usb_state=adb.
- `<SHUTDOWN_SPEED>` `Got shutdown_command 'reboot,bootloader'` at 788.2 s; apexd unmount at 799 s; the ring then ends.
- No bq28z610/bq27541/4-0055/888000/smblib capacity records in this session's retained ring.

charging-neon2 booted at ~21:55 and was shut down by the battery-protection path at
~122 s, before the stage4 writer created/flushed a new ring session. The reserve5
ring therefore cannot answer the gauge-probe question for this boot.

## charging kmsg

`charging-kmsg-2.txt` (17,042,176 bytes, SHA in ../review-charging-.../runtime-20261205-neon2-second/kmsg-summary.txt):

- `smblib_get_prop_batt_capacity: Couldn't get capacity prop rc=-517` from 20.177 s
  through 119.932 s (EPROBE_DEFER).
- `smblib_get_batt_current_now` also fails (`rc=-19`/`-517`).
- Zero bq28z610/bq27541/4-0055/888000 lines: the external gauge never probes/binds.
- No bms power_supply; battery capacity missing; the framework battery-protection
  shutdown follows at ~122 s.

This confirms the earlier neon2 finding: the i2c@888000 dmas removal made the bus
and 4-0055 client appear, but the gauge driver still does not bind, so SMB5 keeps
deferring and the phone shuts down.

## Next (charging-neon3)

1. Fix the gauge 4-0055 probe/bind (driver match/probe path, i2c@888000 bus,
   waiting_for_supplier/fw_devlink, bms registration).
2. Merge the KGSL fix (msm_kgsl.ko) into the charging image as the user requires;
   validate the module ABI against the charging kernel and rebuild if needed.
3. Test early (30-60 s): 4-0055 driver bound, bms supply present, SMB5
   capacity/current valid, no -517, battery capacity matches stock.
