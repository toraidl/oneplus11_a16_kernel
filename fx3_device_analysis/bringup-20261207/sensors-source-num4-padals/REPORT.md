# Find X3 oplus_sensor SOURCE_NUM 3 + pad_als — runtime / KSU test

Date: 2026-12-09 00:30–00:40 CST
Device: PEDM00 `7f95dee9`, kernel `5.15.197-o-g5f6c469e916c-dirty`
Build tree: `.kernel-sources/e5-src` + `.kernel-sources/e5d9-v8-kernel-out`
Image: boot53-class; no flash performed.

## Why the KSU overlay path could not work

- `oplus_sensor.ko` is loaded at `on post-fs` by `fx3_input_modules`
  (`/vendor/etc/init/hw/init.fx3-5.15.rc`), **before** KernelSU's
  `on post-fs-data` (`KERNEL_SU_RC` in `drivers/kernelsu/ksud.c`).
- The module is `[permanent]` because `mod->init != NULL && mod->exit == NULL`
  (`kernel/module.c`); `rmmod`/`rmmod -f` fail with EBUSY and
  `CONFIG_MODULE_FORCE_UNLOAD` is not set.
- Therefore a KSU file overlay cannot replace this particular module before it
  loads, and a runtime unload/reload of the stock module is impossible.

## KSU-compatible workaround (no flash)

Keep the stock module loaded but unbind its platform driver (`sensor_devinfo`),
then load a renamed copy with a different module/driver name:

- `oplus_sensor3` / `sensor_devinf3`: plain SOURCE_NUM 3 build.
- `oplus_sensor4` / `sensor_devinf4`: SOURCE_NUM 3 **plus** `pad_als_data_init()`.

`pad_als_data_init()` and `pad_als_data_clean()` were declared `extern` in
`oplus_sensor_devinfo.c` but never called anywhere in the 5.15 source (also
true in `oneplus11_a16/vendor/oplus/sensor/...`).  `oplus_sensor4` calls
`pad_als_data_init()` after `sensor_proc_dir` is created and
`pad_als_data_clean()` on remove.

Runtime sequence (tested manually, then packaged as `post-fs-data.sh`):

```
echo soc:oplus_sensor > /sys/bus/platform/drivers/sensor_devinfo/unbind
insmod /data/adb/modules/fx3-sensor-num3/oplus_sensor4.ko
setprop ctl.restart vendor.oplusSensor-1-0
setprop ctl.restart oplus_sensor_fb
```

## Results

Working:

- `oplus_sensor4` loads and probes:
  `oplus_devinfo_init call` / `oplus_devinfo_probe call` /
  `oplus_devinfo_probe success` / `pad_als_data_init call`.
- `/proc/sensor/pad_als/` now exists (before: missing), with
  `row_coe = "110 110"` and the six expected proc nodes.
- OPLUS HAL now reads the pad-light coefficient successfully:
  `getPadLightSensorCaliData coe[110, 110]` (before: open `/proc/sensor/pad_als/*`
  failed). `getVicePadLightSensorCaliData coe[110, 110]` too.
- The stock `oplus_sensor` module and the renamed test modules all stay loaded;
  `sensor_devinf4` is bound to `soc:oplus_sensor`.

Still missing:

- Android framework: `mLightSensor = null`, `mAmbientLux = -1`;
  `dumpsys sensorservice` has no light/ALS/prox entry.
- `/mnt/vendor/persist/sensors/sensors_list.txt` contains no
  `tcs3408`/`alsps`/light entry.  The registry **does** contain
  `tcs3408_common.*`, `alsps.*`, `alsps_platform.*`, `cct_*`,
  `devinfo.als`, etc., so the config/registry is present but QCOM SSC is not
  publishing the sensors.
- This matches the earlier 2026-12-08 analysis: the SLPI/SSC I2C sensor
  drivers (TCS3408 ALS + ALSPS prox) are not instantiated on the 5.15 port.
  The ODM/vendor JSON set is identical to the 8T ODM (the port's 7 files are
  byte-identical to a subset of the 8T's 17), and the same configs work on the
  4.19 kernel; on 4.19 the ALS path is AP-side, while the 5.15 port depends on
  SSC.

## KSU module

`ksu-module/` contains:

- `module.prop` — id `fx3-sensor-num3`, version 2.0
- `post-fs-data.sh` — waits for the stock driver, unbinds it, loads
  `oplus_sensor4.ko`, restarts the OPLUS HALs, rolls back to the stock driver if
  insmod fails
- `oplus_sensor4.ko` is deployed to the device but not committed (binary)

Installed on device at `/data/adb/modules/fx3-sensor-num3/`; the old
`system/vendor/lib/modules/5.15/oplus_sensor.ko` overlay was removed.  The
module applies on the next cold boot; the current runtime was already switched
manually.

## Next step

The remaining auto-brightness blocker is QCOM SSC enumeration of
`sns_tcs3408`/`sns_alsps`, not the OPLUS devinfo or the ODM config:

1. Enable SSC/SLPI debug logging and restart `vendor.sensors.qti`/`sscrpcd`;
   capture why the I2C drivers do not publish (`sensors_list.txt` stays
   without tcs3408/alsps).
2. Compare `alsps_platform` bus/IRQ/rail values (registry: bus 5, slave 0x46,
   `dri_irq_num` 122; Find X3 DT `psensor@0`: bus 5, irq 129) and the
   tcs3408 bus/address (registry `tcs3408_platform`: bus 4, slave 0x39).
3. If SSC cannot probe the hardware on 5.15, evaluate the 4.19-style AP-side
   TCS3408/ALSPS driver path instead of SSC.
