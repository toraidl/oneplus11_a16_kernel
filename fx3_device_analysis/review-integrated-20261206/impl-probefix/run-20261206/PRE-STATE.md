# probefix run — pre-state, 2026-12-06 ~10:20 CST

Outcome: **not started**. The Find X3 is not reachable for the single reviewed
`fastboot boot`; no image was booted and no device write happened.

## Staged input (verified on the bridge)

```
8T:/data/local/tmp/boot-integrated-8-probefix.img
  d96486e7c2305166e6d537dcc2241cc24ee1431668f5a6b10fc18266d9fc0f58  99,819,520 B
```

Pushed over the 8T bridge (KB2000, 192.168.144.228:5555, 15.8 MB/s); the
hash read back on the 8T matches the offline artifact, so the boot target is
ready the moment the phone is reachable.

## Blocker observed

The phone's USB device side never enumerates on the 8T's port 1.

- One brief enumeration was seen: `22d9:2767 Find X3 early ADB`, `adb` state
  `offline` (serial `7f95dee9`), then `adb reconnect offline` removed it.
- The 8T xHCI log then repeats for every attempt (device numbers 24 -> 83):

```
usb 1-1: new high-speed USB device number 83 using xhci-hcd
usb 1-1: Device not responding to setup address.
usb 1-1: device descriptor read/64, error -71
usb 1-1: device not accepting address 25, error -71
usb usb1-port1: attempt power cycle
```

- Direct wireless adb `192.168.144.247:5555` -> `No route to host`.
- Workstation USB (`lsusb`) shows no OPPO/Qualcomm device; `fastboot devices`
  is empty.
- `$B/adb devices` on the 8T lists only `emulator-5554` (the 8T itself); no
  `7f95dee9`.
- `$B/fastboot devices` on the 8T: empty.

Interpretation: the cable is still connected (the 8T keeps creating a 1-1
device), but the phone's USB controller stops at SETUP and the port
power-cycles. That is a hung/resetting device, not a bootloader waiting for
fastboot, so neither adb nor fastboot can reach it.

## Required physical step

Force the phone off (hold power ~15 s, or power + volume-up if it keeps
restarting), then power it on normally and let it settle on stock #155. Keep it
on the same cable to the KB2000 bridge.

Next actions once `adb -s 192.168.144.228:5555 shell '$B/adb devices'` shows
`7f95dee9`: `adb reboot bootloader`, `fastboot -s 7f95dee9 boot
/data/local/tmp/boot-integrated-8-probefix.img` (never `flash`), then the §6
capture of `review-neon-20261206/ANALYSIS.md`.
