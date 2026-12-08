Static offline checks, no device access and no kernel/module build.

bash -n: bash_n_rc=0
shellcheck -S warning: shellcheck_rc=0
patch dry-run against review-charging-20261205/impl/gauge/fx3-bq28z610-bms.c: patch_dry_run_rc=0

Script write-surface audit:
- probe-identity.sh contains no partition/data/vendor/tracefs/sysfs write commands, no i2cdetect, no /dev/i2c open, no module operation, no unbind/rebind, and no setenforce.
- Its only output redirections are to the host output directory; adb commands are cat/readlink/ls/getprop/getenforce/id/dmesg/grep/test/echo command probes.
- Stage C intentionally exits before device access.

Stage B patch write-surface audit:
- The added sysfs show method calls only fx3_bq_read_word() on the existing client for 0x00 and direct telemetry registers.
- It does not call fx3_bq_read_device_type(), bq27541_i2c_txsubcmd equivalents, i2c_smbus_write_* or any data-flash/MAC selector.
- CONTROL is a readback of the sticky selection already made by the pre-existing probe. FW/chemistry/design capacity/serial are explicit UNAVAILABLE_ZERO_WRITE_POLICY markers.
- SMEM item 418 is memory-read only and emits no challenge/response bytes.

Known static limitations:
- The patch was dry-run applied but not compiled, per instruction.
- The auth SMEM byte layout is inferred from the 4.19 OPLUS struct layout; it is evidence-only and never a fresh authentication claim.
