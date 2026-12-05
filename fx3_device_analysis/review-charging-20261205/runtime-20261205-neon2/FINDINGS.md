# Charging-neon2 runtime, 2026-12-05 17:18-17:20Z (PEDM00, 5.15.197)

Candidate `e5994fd275f72b0094b10606a0a2bd4aa35f22d2b5772926c198d3955d56bcf5`,
booted by temporary `fastboot boot` at 17:18:38Z.

## What neon2 fixed

- `/soc/i2c@888000`: `status=okay`, **no `dmas`/`dma-names`** in the live tree.
- The geni adapter registered (`i2c-4`), and the gauge client appeared as
  `4-0055` with
  `of_node -> .../soc/i2c@888000/bq27541-battery@55`,
  `modalias=of:Nbq27541-batteryT(null)Coplus,bq27541-battery`.
- `fx3_bq28z610_bms` loaded; its driver registered under
  `/sys/bus/i2c/drivers/fx3-bq28z610-bms`; the module alias table contains
  `of:N*T*Coplus,bq27541-battery` (matches the client).

## What still fails

- `4-0055` has **no `driver` symlink**: the i2c client never bound.
- No `bms` power_supply; `/sys/class/power_supply/` has only
  `battery dc pc_port usb`.
- `battery/capacity|voltage_now|current_now|temp` all return
  `No data available`.
- SMB5 repeatedly logs `capacity`/`current_now` `rc=-517` (EPROBE_DEFER).
- 5.15 charger state: `battery/status=Discharging`, `usb/online=0`.
- The live dmesg window captured after boot does not contain the gauge probe
  time or a probe error, so whether the probe ran and failed (e.g. i2c
  transfer error) or never ran (fw_devlink supplier / driver timing) is still
  open. The next boot must capture early dmesg (first 30 s).

## Shutdown

At ~123 s the phone shut down. The next stock boot reports
`ro.boot.bootreason=shutdown,battery`, but the stock gauge read 94% and
`usb/online=1`. The 5.15 side had no capacity and saw no charger, so the
shutdown is consistent with Android battery protection acting on
capacity=0/Discharging, not with a low battery and not with the KGSL stall.

## Recovery incident (data safety)

The unclean shutdown left stock Android in an FBE failure; recovery's misc
command became

```
boot-recovery --prompt_and_wipe_data --reason=enablefilecrypto_failed
```

No wipe was performed. Fastbootd was reached once; its
`fastboot reboot bootloader` changed the BCB to `bootonce-bootloader`, after
which the phone disappeared from the 8T USB (no CC partner, no adb/fastboot
enumeration). Remote Type-C data/power-role swaps were rejected with
`usbpd0: data_role swap not allowed: PD not in Ready state`. The phone needs
a physical power/charger action before any further work.

## Next candidate requirements (charging-neon3)

1. Capture early dmesg: `gauge identity read failed`, `bms power_supply
   registration failed`, `waiting_for_supplier`, 888000 i2c errors.
2. Explain the unbound 4-0055 despite the matching alias (probe early return,
   deferred supplier, or registration ordering).
3. Verify real telemetry reaches SMB5 (capacity/current/voltage match stock
   ~94%/4.2 V) and that SMB5 sees the charger (`usb online=1`) so the phone
   does not battery-shutdown during the test.
