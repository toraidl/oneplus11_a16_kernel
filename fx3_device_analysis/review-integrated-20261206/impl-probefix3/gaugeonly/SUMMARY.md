# gauge-only image + USB replug hang — 2026-12-06

## Result summary

Two independent facts, both confirmed on the device:

1. **The battery problem is the gauge module.** `boot-integrated-11-gaugeonly.img`
   (`5-dtfix` with exactly one CPIO member replaced: `lib/modules/5.15/fx3-bq28z610-bms.ko`
   `7d0f432e` -> `ca0df7a2`) booted with `cap=94`, `boot_completed=1`, `bootanim=stopped`,
   `system_server` up at uptime 147 s. Before the swap the same base reported
   `battery/capacity: No data available` and `smblib_get_prop_batt_capacity ... rc=-517`,
   and the framework shut the phone down at ~105 s (shutdown animation).
   Image SHA-256 `089a6742090ad2c3d6743c1161d58d57e1b11d5f301b9410b8c15543fbb47600`,
   99,819,520 B; kernel and DTB byte-identical to `5-dtfix`.

2. **The freeze is the USB replug path, not the image.** With the cable pulled at the boot
   animation and left unplugged, the phone stayed fully usable. Replugging it freezes it.
   The `oplusreserve5` tail log from the freeze ends exactly on the connect sequence:

```
usbpd0: Type-C Sink connected
pm8150b_charger: smblib_get_batt_current_now: Couldn't get current_now prop rc=-19
android_work: sent uevent USB_STATE=DISCONNECTED
msm-usb-hsphy 88e3000.hsphy: Avail curr from USB = 0
android_work: did not send uevent (0 0 0000000000000000)
msm-dwc3 a600000.ssusb: DWC3 in low power mode      <-- last record, then no more
```

That also explains the whole day: the 8T host port has been cycling
(`usb 1-1: device descriptor read/64, error -71`, `attempt power cycle`) since ~10:20, so
every re-enumeration delivered a "replug" event to the 5.15 kernel. The same images that
survived 29 min at 08:36 froze in 60-200 s today because the host link, not the image,
changed.

## Evidence files

| file | content |
|---|---|
| `run-gaugeonly.txt` | boot timeline, `cap=94` at 26 s, `boot_completed=1` at 147 s |
| `unplug-test.txt`, `unplug-only.txt` | the replug and no-replug attempts |
| `reserve5-tail.bin` | raw 2 MiB `oplusreserve5` tail (local only, `*.bin` ignored) |
| `parsed/reserve5-log.txt` | decoded tail log; last records are the USB connect sequence |
| `parsed/reserve5-parse-report.json` | parser report (8661 records; header block_count mismatch) |

`/sys/fs/pstore/` is empty on PEDM00 after any reset (no ramoops region), so the reserve5
tail log plus the ramdisk `capture.sh` kmsg file are the only post-mortem channels.
