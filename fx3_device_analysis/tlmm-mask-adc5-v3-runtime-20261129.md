# TLMM mask + ADC5 v3 runtime — 2026-11-29

## Executed arm and preflight

Only the reviewed provider-only arm was run. The reviewed SMB5-consumer arm was not run because the provider acceptance gate was incomplete.

```sh
timeout 330s bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/tlmm-mask-adc5-v3-20261129/candidates/arm-b-provider-only/usb-cascade-repair.img usbfix-tlmm-mask-adc5-provider-only-20261129 300
```

- Image SHA-256: `957109797d47287f0cb692e11c9e14310ca8618b28540fe2404d2649d67b5817`.
- Target: sole ADB device `7f95dee9`, USB `5-1`, PEDM00 / OP4E5D / kona, build `C.3601857-f47121-f4775e`, stock kernel `4.19.325-perf+ #155`.
- Immediate preflight: one authorized ADB device, `boot_completed=1`, battery 100%, host free space 246 GiB, and `exp-boot1/device-logs/STOP_ALL_TESTS` absent. The image hash was rechecked immediately before the runner.
- The operation used temporary `fastboot boot`; it did not flash a partition. The run made no userdata, DDR-marker, ADB-server, USB-descendant, UFS, or writer changes.

## Capture and independent TLMM review

The runner loaded the image (`fastboot boot` rc=0). FunctionFS reader `22d9:2767` appeared at t=55 s. It performed one sequential 4 MiB read; the original `ffs-capture-attempt-1.bin` and runner copy `ffs-capture.bin` are byte-identical, SHA-256 `f89a52d21bb31106c5f9b4420affd06f6d7738d73505e7e1504d89801ba600c0`. The preserved attempt validator reports raw `DBGC`/ramoops format, `capture_valid=true`, the 5.15.197 banner, and `diagnostic_chain_verified=true`.

Independent parsing of the raw bytes in `direction-audit.json` found:

- 173 `get_direction_before` callbacks and 173 `get_direction_after` callbacks. Both exact offset sets are `0–27, 32–39, 44–180`; there are no duplicates.
- Reserved offsets `28–31` and `40–43` have no callbacks. There are zero skip markers and zero callbacks with `force_input=1`.
- Every returned direction equals its recorded actual direction. The eight outputs were GPIOs `8, 46, 60, 61, 63, 72, 75, 139`.
- The live property line says `source=sysfs gpio-reserved-ranges_hex=0000001c000000040000002800000004`.
- `gpiochip_add_return rc=0` (`has_valid_mask=1`, `gpio180_valid=1`), `gpio_init_return rc=0`, `msm_gpio_init_return rc=0`, `probe_return rc=0`, and `kona_probe_return rc=0`.

The validator reports 27 runtime module-load result entries, all rc=0; this is separate from the offline package review's 28-module CPIO audit. PDC is bound, and all 10 of 10 SPMI peripherals are bound (`spmi-0` is the unbound pseudo-device). The three core PMIC GPIO providers PM8150, PM8150B, and PM8150L are bound. Auxiliary PM8009 GPIO remains unbound and is not counted as a core provider.

## RTC and ADC5 gate

The captured `RTC-LIVE` line reports `rtc0_present=1`, `rtc-pm8xxx` bound, wakeup enabled, and the selected `alarmtimer.0.auto` device bound.

All three expected ADC5 platform nodes report `driver_bound=1`, `DRIVER=qcom-spmi-adc5`, generic parent `qcom,spmi-pmic`, and no captured invalid-channel or ADC5 probe-failure message. The PM8150B node is SID 2, register `0x3100`, with uevent full name `/soc/qcom,spmi@c440000/qcom,pm8150b@2/vadc@3100`. Its node `status` metadata is `<unavailable>` in this capture; the driver link and uevent are separately present.

The acceptance gate is still **not met**: `ADC5-LIVE` reports `provider_iio_bound=0`. The diagnostic therefore emitted no IIO provider path or `adc_attributes` list. Its `smb5_io_channel_names` are present as DT configuration text, not as proof of live IIO attributes. The channel-reference line is likewise static metadata: `mid_voltage` → `chg_mid` mux `0x1e`; `usb_in_current` → `usb_in_i_uv` mux `0x07`; `sbux_res` → `chg_sbux` mux `0x99`; `vph_voltage` → `vph_pwr` mux `0x83`; `chg_temp` → mux `0x09`. No ADC value was sampled, and none of these references establishes that the required live channel attributes exist.

The provider-only trace explicitly says `PROVIDER_ONLY smb5_load=0`; the SMB5 module is absent from runtime load results, and SMB5 is not bound. This is expected for this arm and yields no SMB5 consumer probe conclusion. PDPHY and UDC are also absent; this run makes no USB-PD, PHY, or UDC acceptance claim.

The second arm is blocked because the required PM8150B IIO binding and channel-attribute evidence are missing. Its reviewed image SHA-256 is `f264b05edaba63914b4d486db8956fb977bbd8c100f9c9d37ef745dbefd86204`; **its command was not executed**. The gated command was:

```sh
timeout 330s bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/tlmm-mask-adc5-v3-20261129/candidates/arm-a-smb5-consumer/usb-cascade-repair.img usbfix-tlmm-mask-adc5-smb5-consumer-20261129 300
```

No third boot or source modification was made.

The smallest source-backed next step is offline diagnosis of the exact IIO discovery path before any new device authorization: provider `adc5_find()` in the packaged init checks the `qcom,spmi-adc5` IIO node, SID 2, reg `0x3100`, generic PMIC parent, exact full name, driver link, uevent, and registered platform driver at lines 177–196; channel attributes are listed only after that match at lines 244–253. The matching ADC5 driver probe at `source/input/adc5-source-v3/qcom-spmi-adc5.c:1272-1366` ends by registering the IIO device. This capture does not establish which discovery predicate is missing or why, so the next analysis should compare those source checks with the actual sysfs/device association, without treating the static DT channel names as runtime proof.

## Stock restoration and reserve5 attribution

The runner returned to stock at t=195 s and verified `4.19.325-perf+ #155` and `boot_completed=1`. Post-snapshot identity again reported PEDM00 / OP4E5D / kona, build `C.3601857-f47121-f4775e`, battery 100%; only `7f95dee9` was attached.

Host-only pre/post reads used `su` with `/dev/block/sdf17` and `/proc/boot_dmesg`; no device-side temporary files were used. Both reserve5 snapshots are 67,108,864 bytes and passed geometry/header validation:

- Pre reserve5: `21f6a4e1678a4d99c177ee58a3f1f9fcb3f68ffe392dd652e05fc14fe580f215`; pre `/proc/boot_dmesg`: `18ec9596adaa671a574378e738d03235ccaa46ea25d5e31d02c5375b81be9688`.
- Post reserve5: `080cf476aa66ad0870e5eaa8ab83b6bcccd90f202ed94a0f543f41ec82211f37`; post `/proc/boot_dmesg`: `0bdbab378f9e642b0b8249642d4af19f5d614a46cde7aaf9021c94a190472262`.
- The parser found changed slots 3 and 4. The active post record is stock `4.19.325-perf+`, slot 4 / bootcount 1500; no 5.15 reserve5 record was found. This attributes the observed post writer to restored stock chronology, not to the temporary 5.15 boot.
- The root STOP marker was absent before and after; there is no STOP artifact hash.

Raw attempt, validator output, runner logs, pre/post identity, snapshots, reserve5 parser output, and the independent direction audit are retained under `exp-boot1/device-logs/usbfix-tlmm-mask-adc5-provider-only-20261129/`.
