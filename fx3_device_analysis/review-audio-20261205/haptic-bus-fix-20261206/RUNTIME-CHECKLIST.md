# Combined haptic-bus candidate — runtime checklist

Candidate:
`boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-hapticbus.img`
(sha256 `758be13e9daadb0493966bc32c0dd12fd14af03f84113bd5257229d77518f56d`,
`99217408` bytes).

Boot-only. Do not flash, change slots, vbmeta, verity or userdata. Do not stop,
restart or otherwise touch the camera service.

## 0. Preconditions

- Device is on the stock #155 baseline with a tested return path.
- `fastboot boot` of this candidate is approved.
- Keep the previous working boot image for rollback.
- `adb` and `dmesg` access.

## 1. Boot and base-health gate

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/haptic-bus-fix-20261206/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-hapticbus.img
adb wait-for-device
adb shell 'uname -a; cat /proc/version'
adb shell 'dmesg | grep -iE "KernelSU|kernelsu|ksu" | head'
```

Stop and capture logs if the device does not reach Android, touch/KSU regresses,
or the audio stack that already worked on `694e9541` regresses. Do not flash.

## 2. Haptic I2C bus gate (the new fix)

```sh
adb shell 'cat /sys/kernel/debug/devices_deferred'
adb shell 'dmesg | grep -iE "a8c000|a00000.qcom,gpi-dma|gpi-dma|i2c_geni|geni_i2c"'
```

Expected: **no** `a8c000.i2c` line in `devices_deferred`, and no
`supplier a00000.qcom,gpi-dma not ready` for it.

Find the adapter by OF path (its number is dynamic; there is no `i2cN` alias
for `a8c000`):

```sh
adb shell 'for d in /sys/bus/i2c/devices/i2c-*; do
  p=$(readlink -f "$d/of_node" 2>/dev/null)
  case "$p" in *a8c000*) echo "$d -> $p";; esac
done'
```

Expected: exactly one adapter, e.g.
`/sys/bus/i2c/devices/i2c-10 -> /sys/firmware/devicetree/base/soc/i2c@a8c000`
(the number may differ).

Then verify the client at `0x5a`:

```sh
adb shell 'ls -l /sys/bus/i2c/devices/ | grep -E "a8c000|005a"'
adb shell 'for c in /sys/bus/i2c/devices/*-005a; do echo "$c -> $(readlink -f $c/of_node)"; cat $c/name; cat $c/uevent; done'
adb shell 'dmesg | grep -iE "aw8697|awinic|haptic_feedback|shmem_aops|Unknown symbol"'
```

Expected:

- a client whose name is `aw8697_haptic` (or the DT node
  `/soc/i2c@a8c000/aw8697_haptic@5A`) at address `0x5a`;
- `driver` symlink to `aw8697`;
- the driver logs its probe and chip/device-id detection;
- no `Unknown symbol`, specifically no `shmem_aops`.

If the adapter exists but the client does not, capture the full `dmesg`
(`aw8697_i2c_probe`, GPIO, pinctrl, firmware) and stop before the physical test.

## 3. Device nodes

```sh
adb shell 'ls -l /dev/awinic_haptic'
adb shell 'ls -l /sys/class/leds/vibrator'
adb shell 'cat /sys/class/leds/vibrator/device_id'
adb shell 'cat /sys/class/leds/vibrator/state'
adb shell 'ls /sys/class/leds/vibrator'
```

Expected:

- `/dev/awinic_haptic` exists;
- `/sys/class/leds/vibrator` exists;
- `device_id` reads `833` (`0x341`, the DT `qcom,device_id`);
- attributes include `activate`, `duration`, `state`, `activate_mode`, `rtp`,
  `f0`, `cali`, `index`, `gain`, `vmax`, `seq`, `loop`, and the other AW8697
  test attributes.

## 4. Physical vibration — primary (Android vibrator HAL)

```sh
adb shell 'cmd vibrator_manager get_info'
adb shell 'cmd vibrator_manager synced 250'
```

Expected: one physical vibration of about **200–300 ms**. Capture:

```sh
adb shell 'dmesg | tail -n 100'
adb shell 'logcat -d -s VibratorManagerService VibratorHal*'
```

If `vibrator_manager` is absent on this build, use the stock vendor vibrator
path (the HAL normally opens `/dev/awinic_haptic`) and record the exact command.

## 5. Physical vibration — driver sysfs fallback

```sh
adb shell 'ls -l /vendor/firmware/240ms_RTP.bin /odm/firmware/240ms_RTP.bin 2>&1'
adb shell 'echo 240 > /sys/class/leds/vibrator/duration'
adb shell 'echo 1 > /sys/class/leds/vibrator/activate'
sleep 1
adb shell 'echo 0 > /sys/class/leds/vibrator/activate'
```

Expected: a physical vibration of about 240 ms. `duration=240` maps to the
240 ms RTP bin; `duration=250` rounds to the 260 ms bin, still in the target
window. If `240ms_RTP.bin` is absent, report the firmware gap; do not treat it
as a bus/driver failure (the HAL path uses the per-effect
`aw8697_*_RTP_*.bin` files).

## 6. No-regression checks

Run these after the haptic test; do not restart any service.

```sh
adb shell 'ls -l /sys/bus/i2c/devices/2-0034 /sys/bus/i2c/devices/2-0035'
adb shell 'cat /sys/bus/i2c/devices/2-0034/name /sys/bus/i2c/devices/2-0035/name'
adb shell 'dmesg | grep -iE "tfa98xx|tfa98xx.cnt|firmware" | tail -n 40'
adb shell 'getprop | grep -i camera'
adb shell 'dumpsys media.camera | head -n 20'
```

Expected: both TFA amps still bind on bus 2, the firmware path still loads (or
the same known firmware state as `694e9541`), camera service state unchanged.
Do not stop/restart `media.camera` or any camera provider.

## 7. Evidence to capture

Keep first-run evidence under `haptic-bus-fix-20261206/runtime/` (create it; do
not overwrite a previous run):

- `uname -a`, `/proc/version`;
- full `dmesg` after boot and after each vibration;
- `cat /sys/kernel/debug/devices_deferred`;
- the adapter/client discovery output from step 2;
- `ls -l /dev/awinic_haptic`, `ls -l /sys/class/leds/vibrator/`,
  `cat /sys/class/leds/vibrator/device_id`;
- the exact vibration command and observed physical result;
- `logcat` lines from the vibrator service;
- the no-regression outputs from step 6.

## 8. Pass / fail

PASS requires all of:

1. `a8c000.i2c` is not in `devices_deferred`;
2. an I2C adapter for `/soc/i2c@a8c000` exists;
3. the `0x5a` client probes with driver `aw8697` and no `Unknown symbol`;
4. `/dev/awinic_haptic` and `/sys/class/leds/vibrator` exist, `device_id=833`;
5. a physical 200–300 ms vibration is observed via the HAL command (or the
   sysfs fallback when its RTP firmware is present);
6. touch, KSU, the amp-bus audio state and the camera service are unchanged.

If any item fails, preserve the logs and report the failing step; do not retry
by flashing or by changing partitions.
