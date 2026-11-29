# IIO observer fix runtime — 2026-11-29

## Scope and result

Only the reviewed provider-only candidate ran. It was a temporary `fastboot boot`; no partition was flashed and no userdata was changed. The provider run passed the live IIO, TLMM, RTC, PDC/SPMI, and safe stock-restore checks. The SMB5 consumer arm was **not run** because the required pre-run reserve5 and `/proc/boot_dmesg` host snapshots were not captured. That missing evidence is not reconstructible after the run, so the conditional second-arm authorization did not activate.

## Target and preflight

- Sole ADB device: USB `7f95dee9`, bus `5-1`; PEDM00 / OP4E5D / kona (SM8250).
- Fingerprint: `OnePlus/PEDM00/OP4E5D:17/CP2A.260605.016/C.3601857-f47121-f4775e:user/release-keys`.
- Pre-run stock kernel: `4.19.325-perf+ #155`; `boot_completed=1`; battery 100%; host free space 245 GiB.
- `ro.boot.slot_suffix` returned empty; slot suffix is therefore unreported.
- `fx3_device_analysis/exp-boot1/device-logs/STOP_ALL_TESTS` was absent in the explicit host check before the runner and remains absent after it. There is no marker file to hash. The runner's own preflight passed.
- Candidate image SHA-256: `e446366daa4ab49ed1bcf6bd3a42340a7dc9264b0f68e55fedf5d3d99a4300dc`.

## Executed command and capture

```sh
timeout 330s bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/iio-gate-fix-20261129/candidates/arm-b-provider-only/usb-cascade-repair.img usbfix-iio-observer-provider-20261129 300
```

The runner preflight passed and `fastboot boot` returned 0. The `22d9:2767` reader appeared at t=43s. Its sequential stream was read once: `ffs-capture-attempt-1.bin` and the preserved `ffs-capture.bin` are identical, 4,194,304 bytes, SHA-256 `de59eb29becb6fe0e678236bdf1a35de46aa0a67a6ff6b7daf18db1ff5f88fe3`. The validator accepts raw DBGC/ramoops format, validates the 5.15.197 banner and diagnostic chain, and reports `capture_valid=true`; no reread was attempted.

The runner returned to normal ADB at t=170s. It observed stock `4.19.325-perf+ #155` and `boot_completed=1` at t=182s; runner exit was 0.

## Live TLMM, PMIC and RTC evidence

Independent parsing of the raw capture is saved as `direction-audit.json` in the run directory:

- Before and after each contain exactly 173 unique offsets: `0–27, 32–39, 44–180`.
- The live `gpio-reserved-ranges` mask is `0000001c000000040000002800000004`.
- No reserved offsets were called; no skipped callback marker or `force_input=1` callback was present. Actual and returned directions agree for all calls. The eight actual outputs were GPIOs `8, 46, 60, 61, 63, 72, 75, 139`.
- `gpiochip_add_return`, `gpio_init_return`, `msm_gpio_init_return`, MSM probe return, and Kona probe return are all `rc=0`; the live valid-mask flag is 1 and GPIO 180 is valid.
- PDC is bound; all 10 real SPMI peripheral children are bound (`spmi-0` is the unbound pseudo-device). The three core PMIC GPIO providers PM8150, PM8150B and PM8150L are bound. Auxiliary PM8009 GPIO is unbound.
- RTC evidence: `rtc0_present=1`, `rtc-pm8xxx` bound, wakeup enabled, `alarmtimer_driver_bound=1`, selected device `alarmtimer.0.auto`.

## ADC platform binding and IIO discovery — separate evidence

All three `qcom,spmi-adc5` platform nodes report `driver_bound=1` and `DRIVER=qcom-spmi-adc5`; the capture's invalid-channel/probe-error list is empty. The required PM8150B target is SID 2, `reg=0x3100`, under generic parent `qcom,spmi-pmic`; the full uevent path is `/soc/qcom,spmi@c440000/qcom,pm8150b@2/vadc@3100`.

Separately, the corrected IIO observer reports `provider_iio_bound=1`, `provider_device=/sys/bus/iio/devices/iio:device1`, compatible `qcom,spmi-adc5`, and `provider_driver_bound=1`. It enumerates live attributes including all five required by SMB5:

| SMB5 name | ADC channel / mux | Live IIO attribute |
|---|---|---|
| `mid_voltage` | `chg_mid` / `0x1e` | `in_voltage_chg_mid_input` |
| `usb_in_current` | `usb_in_i_uv` / `0x07` | `in_voltage_usb_in_i_uv_input` |
| `sbux_res` | `chg_sbux` / `0x99` | `in_voltage_chg_sbux_input` |
| `vph_voltage` | `vph_pwr` / `0x83` | `in_voltage_vph_pwr_input` |
| `chg_temp` | `chg_temp` / `0x09` | `in_temp_chg_temp_input` |

The complete runtime attribute list is preserved in `ffs-validation.json` and `ffs-capture.bin`. This confirms discovery and attribute presence; no ADC values were sampled and this does not validate conversions. The existing `0x50/0x55` processed-temperature versus legacy Oplus consumer contract and `0x0e` curve risk remain unresolved and outside this test.

This is provider-only: the capture explicitly records `PROVIDER_ONLY smb5_load=0`; SMB5 is not bound, so it yields no SMB5 consumer probe result. PDPHY is not bound and UDC is absent. Neither is treated as a provider failure or USB acceptance.

## Stock reserve5 attribution and missing pre evidence

After stock returned, host-only `su` reads captured `/dev/block/sdf17` and `/proc/boot_dmesg` directly; no device-side temporary files were used. The post reserve5 snapshot is 67,108,864 bytes, SHA-256 `45ac9d3c9e18503b87dd12c14f7c1430b438bf01e90490783606a390acdb1990`. The post `/proc/boot_dmesg` is 880,541 bytes, SHA-256 `ec98fe3daabed09c16e84422b051db605b3401ac1727b59619b623d6ed831c5f`. The reserve5 tool validated the full 8-slot geometry and bound that sidecar to slot 6, bootcount 1502, stock `4.19.325-perf+`; writer extent is `[0x1092000, 0x1093000)`. No 5.15 record appears in this post snapshot. This identifies the active post writer as stock; without a pre snapshot, it is not a pre/post delta analysis.

The run directory contains no pre-run `oplusreserve5-pre.raw` or `proc-boot_dmesg-pre.raw`. I did not relabel an older run's snapshots as this arm's pre-state. Their absence blocks the next arm under the task's fail-closed rule, despite the live provider gate passing.


## SMB5 consumer arm — not executed

The authorized image SHA-256 is `5276a71649942c6aac78fc2ee65b82d76554b74d9ff3b9217d49fe215e5dd625`. The exact gated command was:

```sh
timeout 330s bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/iio-gate-fix-20261129/candidates/arm-a-smb5-consumer/usb-cascade-repair.img usbfix-iio-observer-smb5-20261129 300
```

It was not executed: the required pre-run host reserve5 and `/proc/boot_dmesg` snapshots are missing. Consequently there is no consumer capture or capture SHA. No third boot, source change, additional ADC sampling, or extra GPIO scan was made.

The complete evidence directory is `fx3_device_analysis/exp-boot1/device-logs/usbfix-iio-observer-provider-20261129/`, including raw capture/attempt, validator output, runner log, preflight and post identity, independent direction audit, post snapshots, reserve5 analysis and STOP status.
