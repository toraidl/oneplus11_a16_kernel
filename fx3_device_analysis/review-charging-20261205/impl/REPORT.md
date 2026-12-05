# Find X3 charging milestone A — PATH1 fallback candidate

**Result: offline boot candidate produced and structurally validated.**
No device access, adb, fastboot, partition write, service action, git commit, or kernel-Image rebuild occurred.

Candidate:

- Image: `boot-charging-neon1.img`
- Size: `98820096` bytes
- SHA-256: `8c0a074ef69febf980475ba91096536f0386042919e0186a60acc7126e9ea366`
- Exact runtime command when separately authorized:
  `fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-charging-20261205/impl/boot-charging-neon1.img`
  (`/home/bruce/platform-tools/fastboot` is version 37.0.1-15733141; **boot only, never flash**)

## Chosen fallback and why PATH1 is coherent

PATH1 was selected. The kernel Image and DTB are byte-identical to the pinned touch-neon4 components:

- kernel Image SHA-256 `c64f82f99ab3632425696ecd05cb28cbe0e8937e87d3fa947ea2cbc982cca5ce`
- boot-image DTB SHA-256 `3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2`
- bootconfig/footer SHA-256 `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`

The original blocker remains true: stock DTBO fragment 2 replaces the SMB5 BMS `io-channels` mapping, and `iio_map_array_register()` is unavailable in the trimmed export closure. PATH1 therefore does not depend on either mechanism.

The controlled replacement `qpnp-smb5-main.ko` keeps the existing SMB5 platform driver, battery owner, USBPD/PDPHY/regulator/role contracts, parameters, and charger registration. Its only functional delta is in `smb5-lib.c` (`smb5-bms-fallback.diff`):

1. If the normal DT-described QG IIO channel list exists, it is still used first unchanged.
2. If that list is absent, `smblib_get_prop_from_bms()` falls back to the read-only `bms` power_supply published by the external gauge bridge. It uses only exported kernel interfaces already present in the exact closure: `power_supply_get_by_name`, `power_supply_get_property`, and `power_supply_put`.
3. The fallback maps only measured telemetry: capacity, current, voltage, temperature, remaining charge counter, full-charge capacity, cycle count, and time-to-full.
4. `debug_battery`, `real_capacity`, `cc_soc`, `voltage_max`, `resistance_id`, `charge_full_design`, and later QG-only channels deliberately remain `-ENODATA`. In particular, `real_capacity` is **not** aliased to capacity; no smoothed SOC, resistance/profile, authentication, authorization, or classification is synthesized.
5. Because those auxiliary control inputs remain unavailable, the JEITA battery-profile selector and charge-termination/CC-SOC workaround cannot arm their policy paths on fabricated data. The fallback is telemetry-only and has no write method.
6. `bms_update_work` no longer permanently latches the missing-DT-channel state as fatal. When the gauge publishes `bms`, the pre-existing SMB5 `battery` supply receives one changed event so Android can reread real telemetry.

The external gauge bridge is unchanged from the reviewed read-only module. It registers its IIO provider before the single `bms` power_supply, uses the stock `oplus,bq27541-battery` compatible, performs standard telemetry reads, and does not implement unseal, calibration, smoothing, configuration, firmware, balancing, charge-policy, or charger-control writes. The only gauge write-like transaction is the documented non-persistent CONTROL `DEVICE_TYPE` identity selector needed for read-only discovery.

## Power-supply ownership

- `fx3-bq28z610-bms.ko` publishes exactly one supply named `bms`; it does not publish `battery` and has no `set_property` callback.
- `qpnp-smb5-main.ko` remains the sole publisher of `battery`.
- No second battery supply or competing owner was added.
- The `bms` supply type is `POWER_SUPPLY_TYPE_MAINS`, matching the Qualcomm/OPLUS 5.x BMS-type convention (`POWER_SUPPLY_TYPE_BMS` existed only in the older 4.19 ABI).

## Device-tree and GENI I2C evidence

The candidate does not change the raw DTB or the stock DTBO. Prior merge evidence remains valid:

- stock-effective `/soc/i2c@888000` is `okay`;
- `/soc/i2c@888000/bq27541-battery@55` survives as `okay`, compatible `oplus,bq27541-battery`, reg `0x55`, BQ28Z610 Boolean present, phandle `0x780`;
- the stock-overwritten SMB5 IIO mapping is irrelevant under PATH1.

The exact kernel source for the pinned Image has `CONFIG_I2C_QCOM_GENI=y` and `CONFIG_QCOM_GENI_SE=y`; `drivers/i2c/busses/i2c-qcom-geni.c` matches both `qcom,i2c-geni` and `qcom,geni-i2c`, while `drivers/soc/qcom/qcom-geni-se.c` matches the wrapper compatible `qcom,qupv3-geni-se`. The I2C driver contains the `qcom,wrapper-core` phandle lookup needed by this flat vendor DT. For `i2c@888000`, phandle `0x2c3` decodes to `/soc/qcom,qupv3_2_geni_se@8c0000`; clock cells decode as `se-clk = GCC_QUPV3_WRAP2_S2_CLK` (`123`), `m-ahb = GCC_QUPV3_WRAP_2_M_AHB_CLK` (`135`), and `s-ahb = GCC_QUPV3_WRAP_2_S_AHB_CLK` (`136`). Thus the adapter provider and clock IDs are built in/available before ramdisk module loading. The gauge module is loaded at `modules.load` line 44 and the SMB5 replacement remains at its original logical position, now line 45 immediately after the gauge row.

## Fake-capacity and reserve5 removal

Both ramdisk userspace writers were rebuilt and packed:

- `/init` from `work/init-stage4`, SHA-256 `ab48f59c036af8cc35e8cbe4489a40d58130f5123fc9df16a65e6b4066c56103`
- `/fx3-stage4-probe` from `work/fx3-stage4-probe`, SHA-256 `9d0b0c1a01cd2618ea1c32cff5b774297c993a6e74d6b50b752ff85705e5c4ad`

Static evidence in `work/fake-writer-removal.txt` is all PASS. Candidate readback additionally confirms that neither binary contains `/sys/class/power_supply/battery/capacity` nor the literal `80\n` write payload. The reserve5 raw diagnostic writer remains disabled in this no-partition-write variant.

Note that the SMB5 driver retains its pre-existing writable capacity mechanism for ABI compatibility; this candidate removes the writers rather than changing that charger ABI. Runtime validation must confirm no process writes capacity after boot and that any legitimate 80% has gauge provenance.

## Camera/watchdog hygiene

The watchdog-cancel block is retained unchanged in effect. The touch-neon4 inherited commands that stopped `vendor.camera-provider-2-4` were removed from `fx3-persist.sh`; the candidate leaves the camera service running as requested. This is an intentional one-file ramdisk change and is part of the validated CPIO delta.

## Module build provenance and ABI evidence

SMB5 replacement:

- artifact: `qpnp-smb5-main.ko`
- SHA-256 `6ad0610185fc3608f72d973cbbec5dbbca5fed8c54bbc4c029dca9cb89ed0f74`
- size `3636544` bytes
- vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- module name `qpnp_smb5_main`, depends empty
- exact `module_layout` CRC `0x0222dd63`
- 134 version imports, zero CRC mismatches, zero unresolved imports in `work/focused-abi.json`
- strict kbuild/modpost log `smb5-path1/kbuild.log`: zero warnings and zero errors

Gauge bridge:

- artifact: `fx3-bq28z610-bms.ko`
- SHA-256 `899fa990aeb411c6125c7623365417adbd5e941b68d5d485dfd09d65fb91cf56`
- vermagic identical, module name `fx3_bq28z610_bms`, depends empty
- exact `module_layout` CRC `0x0222dd63`
- 19 version imports, zero CRC mismatches, zero unresolved imports

Build inputs:

- SMB5 source baseline is the reviewed apid31-quiesce controlled module source, including the `qcom,qpnp-smb5` compatible and shutdown-quiesce parameters; `smb5-bms-fallback.diff` is the complete additional delta.
- Controlled kernel build tree: `/home/bruce/kernel_build/fx3_device_analysis/apid31-quiesce-v2-20261129/kernel` (same exact config/symvers/export closure as the pinned E5 kernel pair; `Module.symvers` prefix `b728e000`).
- Reference vmlinux used by the cohort gate: `/home/bruce/kernel_build/.kernel-sources/e5-src/vmlinux`, SHA-256 `3be7416fe1766c92040a9735c495182d77c9800b6e617427fe657925f8d33341`.
- Toolchain: `clang-r450784e`, `ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-`.
- Init/probe: Android NDK 28.2.13676358 `aarch64-linux-android35-clang` static aarch64 binaries.

## Cohort and image validation

`work/pack-validation.json` records full image readback:

- header changes only the ramdisk-size field;
- kernel, DTB and bootconfig footer are byte-identical;
- CPIO members 157 -> 158;
- one addition: `lib/modules/5.15/fx3-bq28z610-bms.ko`;
- six expected changes: `init`, `fx3-stage4-probe`, `fx3-persist.sh`, `modules.load`, `modules.dep`, and `qpnp-smb5-main.ko`;
- every unrelated CPIO record is byte-identical and all pre-existing member order is preserved;
- 129 `.ko` files exist in the final ramdisk payload, 126 rows in `modules.load`;
- output remains below the 96 MiB boot-partition budget.

The strict offline module gate in `work/offline-gate-bootload.log` passes for the complete **boot-load cohort**: every one of the 126 `modules.load` entries and its dependency closure, including the replacement SMB5, gauge, usbpd, pdphy, audio, touch-load, regulator, IIO and storage consumers:

- export collisions with vmlinux: 0
- module/module export collisions: 0
- built-in module-owner clashes: 0
- `this_module`/vermagic mismatches: 0
- `__versions` entries checked: 8321
- CRC mismatches: 0
- unresolved CRC records: 0
- unresolved undefined symbols: 0
- dependency-closure errors: 0
- modules.load ordering errors: 0
- unknown module options: 0

### Inherited non-boot-load file caveat, recorded exactly

A whole-file scan (`work/offline-gate.log`) also checks three byte-for-byte inherited files that are **not** in `modules.load` and not in its dependency closure:

- `i2c-qcom-geni.ko` — inert duplicate file; the exact kernel now has `CONFIG_I2C_QCOM_GENI=y` and this file is not loaded;
- `fx3_override/16-oplus_bsp_tp_custom.ko` and `fx3_override/17-oplus_bsp_tp_comon.ko` — optional late touch override payloads whose provider modules live in the external `/data/local/tmp/fx3mods` staging area, not the boot ramdisk.

That scan reports six unresolved symbols and associated dependency-closure diagnostics in those two override files, plus the built-in ownership diagnostic for the inert I2C duplicate. All 126 boot-load rows pass with zero failures. The three files were preserved byte-identically because removing or rewriting them would alter concurrent touch-validation behavior and is outside the charging scope. They cannot be resolved against the boot ramdisk alone; this is a pre-existing packaging property of touch-neon4, not a PATH1 SMB5/gauge ABI failure.

## DT/IIO mapping audit

Gauge IIO datasheet names are exactly the SMB5 consumer names for the measured subset:

- `capacity` <- BQ SOC, percent
- `current_now` <- BQ AverageCurrent, discharge-positive microamps in the raw QG/SMB5 consumer convention
- `voltage_now` <- BQ Voltage, microvolts
- `temp` <- BQ Temperature, decidegrees Celsius
- `charge_counter` <- BQ RemainingCapacity, microamp-hours
- `charge_full` <- BQ FullChargeCapacity, microamp-hours
- `cycle_count` <- BQ CycleCount
- `time_to_full_now` <- BQ TimeToFull, seconds

Unsupported channels return errors instead of zero or invented values. PATH1 normally consumes the equivalent power_supply properties; the IIO provider remains useful for direct runtime provenance and retains the original channel ordering/name audit evidence.

## Coordinator runtime checklist for milestone A

Do this only under the normal device-run authorization process; preserve first-run evidence and use exactly one reviewed boot attempt:

1. Confirm device identity PEDM00/Find X3, battery/cable state, slot, recovery route, and that the stock DTBO partition is untouched. Capture stock baseline battery telemetry first if required by the coordinator.
2. Run only:
   `fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-charging-20261205/impl/boot-charging-neon1.img`
3. Immediately preserve boot ID, `uname -a`, serial/uevent logs, `/proc/modules`, deferred-probe list, and first failure evidence. Do not retry in a loop.
4. Confirm driver ownership/binding:
   - GENI adapter for DT bus `888000` exists;
   - the `0x55` client binds to `fx3-bq28z610-bms`;
   - `sysfs`/`debugfs` show exactly one `bms` and exactly one `battery` supply;
   - `battery` is owned by `qpnp_smb5_main`, not by the gauge;
   - SMB5, usbpd, and PDPHY devices remain bound with no new deferred probe.
5. Confirm gauge provenance before trusting Android: read the gauge IIO device channels or `bms` supply directly, then compare `battery` capacity, status, health, temp, voltage_now, current_now, charge_counter, charge_full, cycle_count and time-to-full with units and errno. Check sign transitions while charging/discharging only if the run plan already permits normal USB charging observation; do not force charge.
6. Confirm there is no fake 80: inspect writes/mounts around `/sys/class/power_supply/battery/capacity`, check init/probe logs, and verify that an 80% value (if present) changes consistently with gauge SOC rather than being constant.
7. Confirm status/health provenance: SMB5 charger-register status/health may legitimately differ from gauge SOC/current; record both rather than treating a mismatch as proof of failure.
8. Regression checks: touch input and its I2C client, audio cards/playback device enumeration, display wake/brightness, `sys.boot_completed`, watchdog-cancel file creation, camera service state left running, and no new crash loops. Preserve evidence before any cleanup.
9. Negative checks: no RK826/SVOOC/charge-pump nodes bound or exercised, no USB/PD limit changes, no charger policy writes beyond stock SMB5 behavior, no gauge unseal/config/calibration commands, no reserve5 raw partition writes.
10. If capacity remains `-ENODATA` after the gauge binds, stop and preserve logs; do not reinstall any synthetic writer.

## Safety-gate statement

This candidate makes no charging-policy writes, no USB/PD limit changes, no RK826/SVOOC/charge-pump/high-power enablement, no firmware/MCU/adapter programming, no force-charge behavior, no bypassed limits, and no unbounded-current path. It does not write the reserve5 partition. No dtbo or other partition image was modified. PATH2 (kernel Image rebuild with `CONFIG_TRIM_UNUSED_KSYMS=n`) was not used.

## Remaining gated work

- Milestone A requires runtime validation before any charging milestone is considered closed.
- Milestone B (conservative USB/PD qualification) remains gated.
- Milestone C (RK826/SVOOC/high-power) remains prohibited and unqualified.
- Milestone D (stock policy/HAL/SELinux closure) remains unstarted.
