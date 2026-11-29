# SMB5 consumer runtime — 2026-11-29

## Scope and decision

One independently authorized temporary `fastboot boot` was run on USB device `7f95dee9` (PEDM00 / OP4E5D / kona, incremental `C.3601857-f47121-f4775e`). No partition was flashed. The reviewed image was unchanged and its SHA-256 matched the authorization. The run produced one valid 4 MiB raw DBGC capture and returned to stock `4.19.325-perf+ #155` with `sys.boot_completed=1` at t=182s. No further boot was attempted.

The SMB5 module load returned 0 and its driver registered, but the target device did not bind. The live `deferred-list` reports `c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5` waiting for supplier `88e3000.hsphy`; no SMB5 probe errno or `firstdev_err` is present in the capture. Therefore this run confirms the SMB5 consumer did not reach a successful bind/probe. It does not establish PDPHY, UDC, or USB success; those remained absent and are not counted as SMB5 failures.

## Preflight, command, and capture

- Before boot, the main-thread pre-snapshots were independently rechecked without modification: reserve5 67,108,864 bytes, SHA-256 `45ac9d3c9e18503b87dd12c14f7c1430b438bf01e90490783606a390acdb1990`; `/proc/boot_dmesg` 1,314,099 bytes, SHA-256 `3cf1d11daba89d42f8359671cbad00ed8fd2ff267cd69c341d65d2d1b74aaae3`. Their geometry and sidecar attribution had passed the provided pre-analysis. The pre identity boot ID `97737075-8ff4-44b6-9a64-4c638583e8de` matched the device immediately before boot; sole ADB device, stock kernel, boot complete, battery 100%, and absent `STOP_ALL_TESTS` were confirmed.
- Authorized command, executed once:

  ```sh
  timeout 330s bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/iio-gate-fix-20261129/candidates/arm-a-smb5-consumer/usb-cascade-repair.img usbfix-iio-observer-smb5-reviewed-20261129 300
  ```

- Image SHA-256: `5276a71649942c6aac78fc2ee65b82d76554b74d9ff3b9217d49fe215e5dd625`.
- Runner preflight passed; `fastboot boot` returned 0. The `22d9:2767` FFS reader appeared at t=43s. The single stream read returned 4,194,304 bytes. `capture_valid=true`, raw DBGC format and diagnostic chain verified. `ffs-capture-attempt-1.bin` and `ffs-capture.bin` are byte-identical; each SHA-256 is `67395466e1bc52892c2b2e4e59cdf45056fddb37c367d320410d80f22eed00ff`.
- Runner final state: normal ADB, stock `4.19.325-perf+ #155`, boot complete, exit 0. Post identity boot ID `01f18a19-21a2-4e79-be1f-e3a4c07daa5c` differs from the pre-run stock boot ID, as expected after temporary boot and recovery. Post battery was 100%. `STOP_ALL_TESTS` remains absent.

## SMB5 result and provider chain

- `qpnp-smb5-main.ko` load result is `rc=0` (`FX3ISO: smb5_driver_load=0`; `FX3DIAG: load /modules/qpnp-smb5-main.ko rc=0`). The runtime reports `compatible=qcom,qpnp-smb5`, `driver_registered=1`, modalias `of:Nqcom,qpnp-smb5T(null)Cqcom,qpnp-smb5`, but `device_driver=unbound`; `FX3DIAG: SMB5 not-bound` is explicit.
- Deferred supplier: `88e3000.hsphy not ready`. No SMB5-specific `probe ... failed with error`, `firstdev_err`, or numeric SMB5 probe errno appears. A separate PM8009 GPIO `-5` and RPMh `-22` are present; neither is reported as the SMB5 probe error.
- The target PM8150B ADC5 node is SID 2, `reg=0x3100`, compatible `qcom,spmi-adc5`, bound to `qcom-spmi-adc5` and exposed at `/sys/bus/iio/devices/iio:device2`. All five SMB5-required live attributes were present: `in_voltage_chg_mid_input`, `in_voltage_usb_in_i_uv_input`, `in_voltage_chg_sbux_input`, `in_voltage_vph_pwr_input`, and `in_temp_chg_temp_input`. No ADC value was sampled; temperature curve and conversion semantics remain unverified.
- RTC provider was bound (`rtc0`, `rtc-pm8xxx`, wakeup enabled); `alarmtimer` driver was bound and selected `alarmtimer.0.auto`. PDC was loaded `rc=0` and bound. Ten of ten real SPMI peripheral children were bound. Core PM8150, PM8150B, and PM8150L GPIO providers were bound; auxiliary PM8009 remained unbound. These remain distinct from SMB5 binding.

## TLMM live mask and direction trace

The live `gpio-reserved-ranges` mask was `0000001c000000040000002800000004`. Independent parsing of this capture found exactly 173 unique before/after direction reads for offsets `0–27, 32–39, 44–180`; before and after sets matched. No reserved offset was called, there were zero skipped callbacks, zero `force_input=1` rows, and actual/returned directions agreed. The actual output offsets were `8, 46, 60, 61, 63, 72, 75, 139`. `direction-audit.json` records the parse.

## Stock reserve5 attribution

After stock recovery, host-side `adb exec-out su -c 'cat …'` read `/dev/block/sdf17` and `/proc/boot_dmesg` directly; no device-side temporary files were used. The post reserve5 snapshot is 67,108,864 bytes, SHA-256 `80a744b8742720f15f1a5edecfdcb910b59fbfcd765806ae19d3aaa29fa4af55`; post `/proc/boot_dmesg` is 823,618 bytes, SHA-256 `dc5ded6848de7cb3941cf9f792b889bacd6c786956c20d2d9b08ae397fe90820`.

The reserve5 tool validated the pre sidecar against slot 6 / bootcount 1502 and the post sidecar against slot 0 / bootcount 1504. Only slots 0 and 7 changed; both new records identify stock `4.19.325-perf+`. Slots 1–6 remained byte-identical. No 5.15 record was found in the post snapshot. This is a valid pre/post comparison for this consumer run. It does not repair or replace the separate missing pre-snapshots from the earlier provider-only run; that archival gap remains as recorded in `MAIN_REVIEW.md` and the earlier runtime report.

## Narrow next diagnostic, if separately authorized

This capture narrows the immediate blocker to the missing HS-PHY supplier. The effective DT source in `iio-gate-fix-20261129/source/input/mask-baseline/candidate-effective-base-plus-stock-dtbo.dts` declares `hsphy@88e3000` with compatible `qcom,usb-hsphy-snps-femto`. The reviewed package metadata reports 28 modules and explicitly excludes the `phy` family (`candidates/arm-a-smb5-consumer/module-dependencies.json`). The smallest informative follow-up is to identify and validate the matching HS-PHY provider plus only its required clock/regulator/reset supplier closure, then check that `88e3000.hsphy` binds before observing SMB5 again. This capture does not prove which individual missing dependency prevents HS-PHY readiness. Do not infer a need for PDPHY, UDC, DWC3, or a broader USB stack from this SMB5 result alone.

## Evidence hashes

The per-file SHA-256 list for this run is `exp-boot1/device-logs/usbfix-iio-observer-smb5-reviewed-20261129/SHA256SUMS.txt`. Key hashes:

| Artifact | SHA-256 |
|---|---|
| Reviewed image | `5276a71649942c6aac78fc2ee65b82d76554b74d9ff3b9217d49fe215e5dd625` |
| FFS capture / attempt 1 | `67395466e1bc52892c2b2e4e59cdf45056fddb37c367d320410d80f22eed00ff` |
| Validator JSON | `d717dd92e1097ae33a8058e303270b245b8b9fdcc79d760c13dbbe66ac34b844` |
| Pre reserve5 | `45ac9d3c9e18503b87dd12c14f7c1430b438bf01e90490783606a390acdb1990` |
| Post reserve5 | `80a744b8742720f15f1a5edecfdcb910b59fbfcd765806ae19d3aaa29fa4af55` |
| Pre `/proc/boot_dmesg` | `3cf1d11daba89d42f8359671cbad00ed8fd2ff267cd69c341d65d2d1b74aaae3` |
| Post `/proc/boot_dmesg` | `dc5ded6848de7cb3941cf9f792b889bacd6c786956c20d2d9b08ae397fe90820` |
