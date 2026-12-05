# charging-neon3 runtime, 2026-12-06 (PEDM00, kernel c64f82f9)

Boot: temporary `fastboot boot` of charging-neon3 (SHA f073cf0c...),
kernel 5.15.197-o-g5f6c469e916c-dirty, boot_id 46504a6c-a1a6-4339-93df-0b4c8d535609.
NOTE: this candidate is the pre-KSU-rebuild build (kernel c64f82f9, no KSU,
so /system/bin/su is absent; bridge adb is shell user). The gauge module is
the neon3 rebuild fx3-bq28z610-bms.ko fac2dadc....

## Result: gauge probe is never called

- Phone stayed up past 488 s in this boot (no ~122 s battery-protection
  shutdown this time); sys.boot_completed=1.
- Android shows a charging icon (USB online) but battery = 0%:
  `/sys/class/power_supply/battery/capacity|voltage_now|current_now|temp`
  all return ENODATA ("No data available"), status=Charging, present=1.
- No `bms` power supply. Supplies: battery, dc, pc_port, usb.
- SMB5 (current-boot segment): capacity rc=-517 x291 (19.4-241.9 s+),
  current_now rc=-517 x286. First at 19.44 s.
- lsmod: qpnp_smb5_main and fx3_bq28z610_bms both loaded, refcount 0.

## Device/driver state (the puzzle)

- Device: /sys/bus/i2c/devices/3-0055 (bus 3 in this DTB; neon2 was 4-0055)
  name=bq27541-battery, modalias
  `of:Nbq27541-batteryT(null)Coplus,bq27541-battery`, compat
  `oplus,bq27541-battery`, OF_FULLNAME=/soc/i2c@888000/bq27541-battery@55,
  waiting_for_supplier=0, no driver symlink, no devices_deferred entry,
  no driver_override file.
- Driver: /sys/bus/i2c/drivers/fx3-bq28z610-bms exists (bind/unbind/module),
  so i2c_register_driver succeeded at some point.
- ZERO probe evidence in the current-boot kmsg segment: no
  `fx3 read-only gauge probe start`, no `3-0055:` lines, no
  `fx3-bq28z610-bms:` lines, no qup2-se2 / gauge-online lines.
- Offline check of the built module: aliases include
  `of:N*T*Coplus,bq27541-battery` and `i2c:bq27541-battery`; source
  fx3_bms_probe() starts with the dev_info line, of_match_table and
  id_table are both populated, module_i2c_driver is used.

So: device present + driver registered + exact match strings on both
sides + no supplier blocking, yet driver-core never calls probe. Manual
bind could not be tested: this non-KSU kernel has no /system/bin/su and
bridge adb is shell-only (sysfs bind needs root).

## Questions for the owner

1. Why does matching never fire? Check the built .ko: .probe pointer under
   LTO/CFI, i2c_register_driver return value handling in module init,
   duplicate registration, and whether the driver was registered before
   the i2c adapter/client existed with async-probe semantics.
2. Add a module-init log line (driver registration result) and an
   id-table/OF-match dump in the next build so one boot settles it.
3. The pending KSU-base rebuild (31bff422 base) should carry the same
   gauge fix; keep the read-only contract (no fake capacity).
4. Note the bus number changed 4-0055 (neon2 DTB) -> 3-0055 (neon3 DTB);
   runtime checks must not hardcode the bus number.
