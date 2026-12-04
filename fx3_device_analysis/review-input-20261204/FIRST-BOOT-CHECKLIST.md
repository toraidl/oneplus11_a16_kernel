# First-Boot Checklist — PEDM00 Touch + Power Key

This is a post-boot validation checklist for the packaged candidate. No device was accessed during this build. Use it only after the candidate has been booted through an already approved path; this checklist does not authorize flashing or other device changes.

Set the exact authorized ADB serial first:

```sh
SERIAL='<authorized-device-serial>'
adb devices -l
adb -s "$SERIAL" shell getprop ro.product.model
adb -s "$SERIAL" shell getprop ro.product.device
adb -s "$SERIAL" shell uname -r
adb -s "$SERIAL" shell getprop sys.boot_completed
```

Confirm the phone is the PEDM00 / Find X3, `sys.boot_completed` is `1`, and the kernel release is `5.15.197-o-g5f6c469e916c-dirty` before evaluating input results.

## Module load and probe

```sh
adb -s "$SERIAL" shell su -c 'grep -E "^(smem|buildvariant|oplusboot|oplus_project|oplus_bsp_fw_update|panel_event_notifier|fingerprint_spi|oplus_bsp_tp_custom|oplus_bsp_tp_comon|oplus_bsp_tp_syna_comnon|oplus_bsp_tp_tcm_oncell|qpnp_power_on) " /proc/modules'
adb -s "$SERIAL" shell su -c 'cat /sys/module/oplus_bsp_tp_custom/parameters/dsi_display0'
adb -s "$SERIAL" shell su -c 'dmesg | grep -Ei "touchpanel|synaptics|s3908|goodix_fp|qpnp-power-on|unknown symbol|disagrees about version|invalid module format|firmware"'
```

Expect the listed modules to be present, the `dsi_display0` parameter to include both `synaptics-s3908` and `mdss_dsi_oplus20061_samsung_1440_3216`, and no unknown-symbol, version, or invalid-format errors. Review all probe errors even if the module appears in `/proc/modules`.

Check that the expected touch firmware is available in the existing vendor firmware paths:

```sh
adb -s "$SERIAL" shell su -c 'find /vendor/firmware /vendor/firmware_mnt/image -path "*/tp/20061/FW_S3908_SAMSUNG.img" -print 2>/dev/null'
```

The boot image does not add this firmware. If the command prints no path, inspect the device's established vendor firmware search locations and preserve the firmware-loading error before changing anything.

## Touchscreen

```sh
adb -s "$SERIAL" shell getevent -pl
```

Identify the new Synaptics/S3908 touchscreen event node from its name and ABS/MT capabilities. Replace `eventX` below with that node, then run the command while physically tapping, swiping, and dragging on the screen:

```sh
adb -s "$SERIAL" shell su -c 'getevent -lt /dev/input/eventX'
```

Expect multitouch position and tracking events, and confirm the physical interaction changes the Android UI. `adb shell input tap ...` only checks Android's software input path; it does not verify the touchscreen hardware.

## PMIC power key and screen-cycle behavior

Use `getevent -pl` to identify the PMIC power-key event node. Replace `eventY` with that node and observe while physically pressing and releasing the side power button:

```sh
adb -s "$SERIAL" shell su -c 'getevent -lt /dev/input/eventY'
```

Expect `EV_KEY KEY_POWER` down and up (Linux key code 116). Confirm a short press locks or wakes the screen, then repeat the physical touch check after the screen has been off for at least 10 seconds.

The packaged Stage 6 `msm_drm.ko` has the older `g8b939bbf6d30` vermagic and no import of `panel_event_notification_trigger`. The touch module's QCOM notifier symbols close statically, but blank/unblank event delivery from this display binary is unproven. Treat touch after screen-off/on as a required acceptance check and preserve the dmesg/event trace if resume fails.

## Preserve evidence

After the checks, save the outputs for device identity, module list, `getevent -pl`, touch and power-key event traces, firmware lookup, and filtered dmesg. Record the boot image SHA-256 alongside the device model and kernel release. Do not treat a successful boot or a software-injected tap as proof of physical touch or key behavior.

