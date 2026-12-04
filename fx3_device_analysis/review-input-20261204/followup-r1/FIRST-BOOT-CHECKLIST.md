# PEDM00 Follow-up r1 — First-Boot Checklist

Offline verification is complete. This checklist is for the next authorized device boot; none of these commands has been run in this task.

## 1. Confirm the boot reached userspace without module-fatal reboot

```sh
adb shell uname -r
adb shell getprop sys.boot_completed
adb logcat -b all -d | grep -Ei 'InitFatalReboot|Failed to load kernel modules|Failed to insmod|oplus_project.*(failed|error)|already registered'
```

Expected: release `5.15.197-o-g5f6c469e916c-dirty`, `sys.boot_completed=1`, and no `InitFatalReboot`, module-load fatal, or duplicate `/proc/oplusVersion` registration. If logcat reports a match, preserve the complete boot log and reserve5 evidence before any retry.

## 2. Confirm the expected DT node and GENI I²C adapters

```sh
adb shell 'tr "\000" "\n" < /sys/firmware/devicetree/base/soc/i2c@a94000/compatible'
adb shell 'tr "\000" "\n" < /sys/firmware/devicetree/base/soc/i2c@a94000/status'
adb shell 'tr "\000" "\n" < /sys/firmware/devicetree/base/soc/i2c@a94000/synaptics20061@4B/compatible'
adb shell 'ls -l /sys/class/i2c-adapter'
adb shell 'ls -l /sys/bus/i2c/devices'
adb shell 'for d in /sys/bus/i2c/devices/*-004b; do [ -e "$d" ] && echo "$d" && cat "$d/name" 2>/dev/null; done'
```

Expected: the controller is enabled and reports `qcom,i2c-geni`; the child reports `synaptics-s3908`; `/sys/class/i2c-adapter` is non-empty; and `/sys/bus/i2c/devices` contains the `0x4b` client. Bus number may vary, so locate the `*-004b` entry rather than assuming a bus number.

## 3. Confirm the touch input device and actual events

```sh
adb shell 'grep -i -A8 -B2 -E "touchpanel|synaptics|s3908" /proc/bus/input/devices'
adb shell getevent -pl
```

Expected: `/proc/bus/input/devices` lists a touchpanel/Synaptics device with an event node. Use its event node for a short live capture, then touch several screen areas:

```sh
adb shell getevent -lt /dev/input/eventN
```

Replace `eventN` with the touch event node reported by `getevent -pl`; expect ABS/BTN touch events while touching the panel.

## 4. Confirm the physical power key reports `KEY_POWER`

Use `getevent -pl` to identify the PMIC power-key event node, then capture while pressing and releasing the physical power key:

```sh
adb shell getevent -lt /dev/input/eventN
```

Expected: key code `KEY_POWER` (`0x74`) with press and release values.

## 5. Capture driver probe and screen-cycle evidence

```sh
adb shell dmesg | grep -i -E 'qcom.*i2c|geni|synaptics|s3908|touchpanel|probe.*fail|oplusVersion|already registered'
```

Record the complete output, adapter and client paths, `/proc/bus/input/devices`, `getevent -pl`, and the physical touch/power-key captures. After the first successful touch interaction, test one screen-off/on cycle and repeat the touch capture; the Stage 6 `msm_drm.ko` does not import the QCOM panel-event trigger used by this touch stack.
