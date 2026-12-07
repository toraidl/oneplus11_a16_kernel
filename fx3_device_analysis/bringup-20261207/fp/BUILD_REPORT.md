# Find X3 (PEDM00) fingerprint + sensors SSC out-of-tree module build report

Date: 2026-12-07  
Target kernel: `5.15.197-o-g5f6c469e916c-dirty`, arm64, `CONFIG_CFI_CLANG=y`, `CONFIG_CFI_PERMISSIVE` disabled

## Built artifacts

| module | artifact | SHA256 |
|---|---|---|
| `oplus_fp_common.ko` | `fp/oplus_fp_common.ko` | `b3587ca1cc100b31945804cfeb6c7b127395c369461a90f5284dcff263dab2be` |
| `goodix_optical_fp.ko` | `fp/goodix_optical_fp.ko` | `785d8b948bb46089942b3a0003170c66cccf8c098f76ec7cac8c55e342980f1c` |
| `sensors_ssc.ko` | `sensors/sensors_ssc.ko` | `d54ab6e0e50fb929298dde44ca301bfbe346e946552f99cce9a2f60544c2371f` |

`goodix_optical_fp.ko` has module dependencies `oplus_fp_common,boot_mode`.  `boot_mode` was intentionally retained because `get_boot_mode` is exported in `all-exports.symvers` by `lib/modules/5.15/boot_mode` with a matching CRC.

The fingerprint build uses `-DQCOM_PLATFORM -DFINGERPRINT_GKI_DISABLE`.  The latter matches the Find X3/SM8250 `kona_defconfig` (`CONFIG_OPLUS_FINGERPRINT_GKI_DISABLE=y`) and is required for the 4.19 vendor-HAL netlink ABI: `/proc/fp_kernel_event` reports `FP_DIRVER_NETLINK` (`1`), not the GKI interrupt-event mode.

## Device-tree match verification

Source checked: `review-integrated-20261206/impl-wifi18/work/final-effective.dts`.

### Sensors SSC

Node `/soc/qcom,msm-ssc-sensors` is present and matches the driver exactly:

- `compatible = "qcom,msm-ssc-sensors"`
- `status = "ok"`
- `qcom,firmware-name = "slpi"`
- `vdd-supply` -> `pm8150a_l10`
- `vddio-supply` -> `pm8150a_l8`

The node does **not** contain `qcom,rproc-handle`.  The stock SM8250/4.19 node also does not use that property; the 4.19 driver used the older subsystem-loader API instead.  The 5.15 driver was therefore adapted so a missing `qcom,rproc-handle` is non-fatal: the driver still probes, creates `/dev/sensors`, and provides the slow-timer ioctl, while boot/SSR loader writes through `/sys/kernel/boot_slpi` report failure instead of preventing probe.  The independent `/soc/qcom,ssc@5c00000` remoteproc node is present with `qcom,firmware-name = "slpi"`.

The port also enables the two DT-described sensor rails using the 4.19 SM8250 sequence (`vdd` approximately 3.0/3.1 V after regulator-constraint clamping, `vddio` 1.8-1.952 V, 200 mA load requests).  They are disabled again on module removal/probe-error cleanup.

### Fingerprint common

Node `/soc/oplus_fp_common` is present and matches:

- `compatible = "oplus,fp_common"`
- `oplus,fp_gpio_num = <1>`
- `oplus,fp_gpio_0` -> TLMM GPIO 9; the default pinctrl state is input/pull-up
- child `goodix_optical_G3S`: `oplus,fp-id = <1>`, `vendor-chip = <0x0b>`, `chip-name = "G_OPTICAL_G3S"`
- child `goodix_optical_backup`: `oplus,fp-id = <0>`, same vendor/chip values

`vendor-chip = 0x0b` is `FP_GOODIX_OPTICAL_95` in the driver enum, so `goodix_optical_fp` passes its sensor-type filter.  The primary and backup children use the same chip name/vendor, so either GPIO-9 level selects Goodix optical support.

### Goodix optical fingerprint

Node `/soc/goodix_fp` is present and matches:

- `compatible = "goodix,goodix_fp"`
- `goodix,gpio_irq` -> TLMM GPIO 23, flags `1`; pinctrl input/no-pull
- `goodix,gpio_reset` -> TLMM GPIO 68
- `interrupt-parent`/GPIO encoding is consistent with the driver use of `gpio_to_irq()`
- `ldo-supply` -> `pm8150_l16`
- `ldo-config = <3300000 3300000 150000>` (3.3 V, 150 mA)
- one `power_source_1` child using `power-mode = <1>` (`FP_POWER_MODE_LDO`), `power-name = "ldo"`, zero delay
- `notify_tpinfo_flag = <1>`, so touch netlink messages carry `struct fp_underscreen_info`
- no `ftm_poweroff_flag`, so the factory-mode power-off path is inactive in normal probing

## 4.19 vendor-HAL ABI comparison

The user-visible ABI is unchanged between the SM8250/4.19 and OPLUS 5.15 driver sources:

- `gf_spi.h` is byte-identical for ABI-relevant definitions.
- `gf_platform.c` and `gf_netlink.c` are identical.
- `fingerprint_event.[ch]` are identical after line-ending normalization.
- `include/oplus_fp_common.h` and `include/wakelock.h` are unchanged for the used ABI.

Preserved ABI details:

- character device: `/dev/goodix_fp`, dynamic major, name/class `goodix_fp`
- ioctl magic: `'g'`
- ioctl ordinals preserved: `INIT=0`, `EXIT=1`, `RESET=2`, `ENABLE_IRQ=3`, `DISABLE_IRQ=4`, `ENABLE_SPI_CLK=5`, `DISABLE_SPI_CLK=6`, `ENABLE_POWER=7`, `DISABLE_POWER=8`, `INPUT_KEY_EVENT=9`, `ENTER_SLEEP_MODE=10`, `GET_FW_INFO=11`, `REMOVE=12`, `CHIP_INFO=13`, `POWER_RESET=17`, `WAKELOCK_TIMEOUT_ENABLE=18`, `WAKELOCK_TIMEOUT_DISABLE=19`, `CLEAN_TOUCH_FLAG=20`, `AUTO_SEND_TOUCHDOWN=21`, `AUTO_SEND_TOUCHUP=22`, `STOP_WAIT_INTERRUPT_EVENT=23`
- netlink protocol: `NETLINK_TEST` / protocol number `25`
- netlink event IDs preserved: test `0`, IRQ `1`, screen off/black `2`, screen on/unblack `3`, TP down `4`, TP up `5`, UI ready `6`, UI disappear `7`
- because `notify_tpinfo_flag=1`, TP down/up payloads use the same `struct netlink_msg_info` layout as the 4.19 driver; other events retain the one-byte command payload
- proc nodes preserved: `/proc/fp_id` (`0666`), `/proc/lcd_type` (`0444`), `/proc/tee_bind_core` (`0666`), `/proc/fp_kernel_event` (`0666`)
- input device name remains `qwerty`; key mapping and navigation key codes are unchanged
- `/dev/sensors` ioctl ABI is unchanged: `DSPS_IOCTL_READ_SLOW_TIMER` is ioctl type `'d'`, ordinal `3`, with the 32-bit compat form enabled

The only relevant 4.19-vs-5.15 in-kernel difference found in `oplus_fp_common` is that the local SM8250 copy supports an array of optical-FP handlers while the 5.15 OPLUS copy supports one handler.  That is not a userspace ABI change.  This port keeps the 5.15 single-handler implementation; the Find X3 DT has one Goodix optical fingerprint driver, so this is sufficient.

The local SM8250 `gf_spi.c` also contains later custom early-UI/deduplication and `oplus_display_fp_touch_notify()` integration not present in the OPLUS 5.15 reference.  Those are kernel-internal display integration changes, not HAL ioctl/proc/netlink ABI changes, and were not imported because the target exported-symbol set has no `oplus_display_fp_touch_notify` or equivalent display-FP hook.

## Porting and stubbed/conditional hooks

1. **5.15 procfs API conversion:** all fingerprint proc nodes now use correctly typed `struct proc_ops` callbacks (`proc_read`/`proc_write`) instead of passing `struct file_operations` to `proc_create()`.  This is required for both the 5.15 API and strict Clang CFI.
2. **Module split exports:** `oplus_fp_common.ko` now exports the cross-module functions needed by `goodix_optical_fp.ko`: `get_fpsensor_type`, `opticalfp_irq_handler_register`, `opticalfp_irq_handler`, `wait_fingerprint_event`, `get_fp_driver_event_type`, `set_fp_driver_event_type`, and `send_fingerprint_message`.  These exports are required only because the originally built-in objects are now separate modules.
3. **`saved_command_line` hook stubbed:** `saved_command_line` is not exported by the target Image.  The LCD-vendor detection behind `/proc/lcd_type` is therefore compiled to the safe default `unknown` unless `FP_COMMON_USE_SAVED_COMMAND_LINE` is explicitly enabled in a future kernel that exports the symbol.  This affects only panel-vendor reporting; it does not affect probe, GPIO ID detection, power, reset, IRQ, netlink, or ioctl operation.
4. **DRM/FB notification hook unavailable:** target `.config` has both `CONFIG_DRM_MSM` and `CONFIG_FB` unset, and neither `msm_drm_register_client` nor a framebuffer notifier dependency is available in the exported-symbol set.  The driver therefore compiles the constant `MSM_DRM_ONSCREENFINGERPRINT_EVENT = 0x10` for type completeness but performs no display notifier registration.  This does not block probe, power, reset, IRQ, ioctl, or touch-event netlink operation, but see the residual risk below.
5. **OPLUS boot mode hook retained, not stubbed:** `get_boot_mode` is exported with a matching CRC by the target `boot_mode` module, so the factory-mode power-off logic remains intact.  The Find X3 DT does not set `ftm_poweroff_flag`, so this logic is dormant.
6. **Sensors SSC remoteproc adaptation:** missing `qcom,rproc-handle` is tolerated because that is the actual Find X3 DT shape.  If the property exists, the driver validates and releases the remoteproc reference with `rproc_put`; if absent, only loader/SSR control is disabled.  `/dev/sensors` timer ioctl remains available.
7. **Local headers:** only headers absent from the target kernel source were vendored into the two write directories (`msm_dsps.h`, OPLUS boot/project headers, `msm_drm_notify.h`, and fingerprint internal headers).  No target kernel or repository files outside the assigned directories were modified.

## CRC, CFI, and module metadata validation

Validation script: `fp/validate_modules.py`  
Raw summary: `fp/modvalidation.txt`

Each row compares every `modprobe --dump-modversions` import CRC against `vmlinux.symvers` plus `all-exports.symvers`; Goodix additionally uses `fp/oplus_fp_common/Module.symvers` for the inter-module fingerprint symbols.

| module | ok | mism | miss | `__cfi_check` | vermagic |
|---|---:|---:|---:|---|---|
| `sensors_ssc.ko` | 48 | 0 | 0 | present | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` |
| `oplus_fp_common.ko` | 44 | 0 | 0 | present | same |
| `goodix_optical_fp.ko` | 78 | 0 | 0 | present | same |

`llvm-nm` shows typed `.cfi_jt` entries for the file-ops, proc-ops, platform-driver, ioctl, notifier, and netlink callbacks.  No mismatched function-pointer casts were introduced; the 5.15 `proc_ops` conversion was the main strict-CFI repair.

## Residual risks / integration notes

- **Display UI-ready path:** because no exported MSM-DRM/FB notifier exists in the target module environment, `GF_NET_EVENT_UI_READY`, `GF_NET_EVENT_UI_DISAPPEAR`, and screen blank/unblank events are not generated automatically by display notifier callbacks.  Sensor IRQ, TP down/up netlink events, power/reset ioctls, and the explicit auto-touch ioctls remain functional.  End-to-end optical-FOD enrollment/unlock may still depend on the display stack delivering UI-ready through another target-specific mechanism; if it does not, an exported display notifier or equivalent kernel API must be added in-tree/in a display module.  This is the principal residual runtime integration risk, not a build or CRC blocker.
- **Touch path dependency:** TP coordinates and pressed state require the target touchpanel stack to call the exported `opticalfp_irq_handler`.  `oplus_fp_common.ko` exports the exact strong symbol with a clean CRC; runtime confirmation on the device was outside scope.
- **`/proc/lcd_type`:** reports `unknown` because `saved_command_line` is not exported.  If the vendor HAL uses this node for panel-specific optical parameters, an in-kernel lcd-type provider or export is needed.
- **SLPI boot sysfs:** `/dev/sensors` should be created and the slow-timer ioctl should work, but `/sys/kernel/boot_slpi` load/SSR control is inactive on the current DT because `qcom,rproc-handle` is absent.  The separate `qcom,ssc@5c00000` remoteproc node is expected to own normal SLPI lifecycle.
- No device-side insertion, ABI exercise, or runtime test was performed; `adb`, flashing, pushes, and device access were explicitly out of scope.
