# AW8697 fix — runtime checklist (authorized device run)

Candidate:
`boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-aw8697-fix.img`
(`d1edde6e8bc590bf492b14bc9c1cf1a5483773220d7352c6a3c689accdbd3688`,
`99246080` bytes).

This checklist is for the coordinator/owner with device authorization. It was
**not** executed by the offline build agent. Boot-only: do not flash, do not
change slots, vbmeta, verity or userdata.

## 0. Preconditions

- Device is on the stock #155 baseline and can return to it.
- `fastboot boot` path for this candidate is approved.
- Keep the previous boot image available for rollback.
- Have `adb` and `dmesg` access.

## 1. Boot the candidate (boot-only)

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-aw8697-20261205/fix-20261205/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-aw8697-fix.img
adb wait-for-device
```

Do not continue if the device does not reach Android or if touch/KSU/UI
regresses; capture `dmesg` and stop. Do not flash the image.

## 2. Module-load evidence

```sh
adb shell 'dmesg | grep -iE "aw8697|awinic|haptic_feedback|shmem_aops|Unknown symbol"'
adb shell 'lsmod | grep -E "aw8697|haptic_feedback"'
adb shell 'cat /proc/modules | grep -E "aw8697|haptic_feedback"'
```

Expected:

- `haptic_feedback` is loaded before `aw8697`;
- `aw8697` is loaded, with no `Unknown symbol shmem_aops` and no
  `Unknown symbol` error at all;
- the `aw8697` probe path logs its probe entry and chip/device-id detection.

Failure signature to record if present:

```text
aw8697: Unknown symbol ... (err -2)
aw8697: loading out-of-tree module taints kernel
```

## 3. Device nodes and sysfs

```sh
adb shell 'ls -l /dev/awinic_haptic'
adb shell 'ls -l /sys/class/leds/vibrator'
adb shell 'cat /sys/class/leds/vibrator/device_id'
adb shell 'cat /sys/class/leds/vibrator/state'
adb shell 'cat /sys/class/leds/vibrator/f0'
adb shell 'ls /sys/class/leds/vibrator'
```

Expected:

- `/dev/awinic_haptic` exists (misc device, dynamic minor);
- `/sys/class/leds/vibrator` exists as an LED class device;
- `device_id` reads `833` (`0x341`, the DT `qcom,device_id`);
- the attribute set includes `activate`, `duration`, `state`,
  `activate_mode`, `rtp`, `f0`, `cali`, `index`, `gain`, `vmax`, `seq`,
  `loop`, and the other AW8697 test attributes;
- `state` changes from `0` during a vibration and returns to `0`.

If `/dev/awinic_haptic` or `/sys/class/leds/vibrator` is missing, capture the
full `dmesg` (especially `aw8697_i2c_probe`, GPIO, pinctrl and firmware lines)
and stop before the physical tests.

## 4. Physical vibration — primary (Android vibrator HAL)

This exercises the same userspace path as the stock device and does not depend
on the generic `Nms_RTP.bin` files:

```sh
adb shell 'cmd vibrator_manager get_info'
adb shell 'cmd vibrator_manager synced 250'
```

Expected: **one physical vibration of about 200–300 ms** (the exact amplitude
and duration are HAL/framework policy). Record whether it is felt and what
`dmesg` logs during the call:

```sh
adb shell 'dmesg | tail -n 80'
adb shell 'logcat -d -s VibratorManagerService VibratorHal*'
```

If the `vibrator_manager` command is absent on this build, use the vendor
vibrator service path that the stock device uses (the HAL normally opens
`/dev/awinic_haptic`) and record the exact command.

## 5. Physical vibration — driver sysfs fallback

Use only as the direct driver-level check. This path requests
`240ms_RTP.bin` through `request_firmware()`, so first confirm the file is
present in the firmware search path:

```sh
adb shell 'ls -l /vendor/firmware/240ms_RTP.bin /odm/firmware/240ms_RTP.bin 2>&1'
adb shell 'dmesg | grep -iE "RTP.bin|failed to read|request_firmware"'
```

Then:

```sh
adb shell 'echo 240 > /sys/class/leds/vibrator/duration'
adb shell 'echo 1 > /sys/class/leds/vibrator/activate'
sleep 1
adb shell 'echo 0 > /sys/class/leds/vibrator/activate'
```

Expected: a physical vibration of about 240 ms. `duration=240` maps exactly to
the 240 ms RTP bin; `duration=250` rounds to the 260 ms bin
(`(duration-1)/20`), still inside the 200–300 ms target.

If `240ms_RTP.bin` is not present, report the firmware gap instead of treating
it as a driver failure; the HAL path (step 4) uses the per-effect RTP bins
(`aw8697_*_RTP_*.bin`) that are present in the stock vendor/ODM firmware.

## 6. Evidence to capture

Keep first-run evidence under `fix-20261205/runtime/` (create it; do not
overwrite an earlier run):

- `uname -a`, `cat /proc/version`;
- full `dmesg` after boot and after each vibration;
- `lsmod`, `cat /proc/modules`;
- `ls -l /dev/awinic_haptic`, `ls -l /sys/class/leds/vibrator/`,
  `cat /sys/class/leds/vibrator/device_id`;
- `dmesg | grep -iE "aw8697|awinic|shmem_aops|Unknown symbol"`;
- the exact vibration command used and the observed physical result;
- `logcat` lines from the vibrator service.

## 7. Pass / fail

PASS requires all of:

1. `aw8697` loads with no `Unknown symbol`, specifically no `shmem_aops`;
2. `/dev/awinic_haptic` exists;
3. `/sys/class/leds/vibrator` exists and `device_id` is `833`;
4. a physical 200–300 ms vibration is observed via the HAL command (or the
   driver sysfs fallback when its RTP firmware is present);
5. no new crash, no touch/KSU/audio regression, and the device remains on the
   stock baseline when rebooted without the candidate image.

If any item fails, preserve the logs and report the failing step; do not retry
by flashing or by changing partitions.
