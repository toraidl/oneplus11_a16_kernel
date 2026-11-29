# PMIC ADC5 channel-table repair — offline diagnostic candidates

**DIAGNOSTIC_ONLY. SMB5 and ADC5 have not been run on device. No device command was executed.** Device validation remains blocked until the main thread receives an independent review of this source patch and these exact candidate hashes.

## Result

The actual 5.15 module source is `oneplus11_a16/kernel_platform/msm-kernel/drivers/iio/adc/qcom-spmi-adc5.c`; it is the exact source snapshot already used by the existing provider candidate (SHA-256 `3ec9efdf...f1327`). Its matching built module was byte-identical to `out/kona-thinlto/dist/qcom-spmi-adc5.ko` (SHA-256 `8bebf560...f1365`). The provider-only capture had already shown that this driver rejected PM8150 VCOIN channel `0x85` and PM8150B / PM8150L board-id channel `0x12`.

The patch adds only two entries to the actual `adc5_chans_pmic[]` table:

- `ADC5_VCOIN` (`0x85`): IIO voltage, `SCALE_HW_CALIB_DEFAULT`, default prescale index 3 (1:6).
- `ADC5_GPIO1` (`0x12`): IIO voltage, `SCALE_HW_CALIB_DEFAULT`, default prescale index 1 (1:3).

Those defaults preserve the matching stock 4.19 `adc_chans_pmic5[]` entries. The first nine numerical prescale ratios in stock 4.19 and the actual 5.15 `qcom-vadc-common.c` were compared; their values match in order. Effective DT explicitly overrides VCOIN to 1:3 and board-id to 1:1 through the existing `qcom_adc5_prescaling_from_dt()` path. The already-supported `ADC5_SBUx` (`0x99`) entry is unchanged; its effective DT prescale is 1:3.

All **35 enabled channels across PM8150 SID 0, PM8150B SID 2, and PM8150L SID 4** are statically covered by the patched main ADC5 channel table. The machine-readable channel matrix is [channel-coverage.json](report/channel-coverage.json); the source metadata is [dt-channels.json](source/dt-channels.json). Existing strict validation, mux selection, IIO type, calibration, and common scaling code remain intact. `qcom-vadc-common` was not changed.

## Built candidates

- SMB5 arm: [usb-cascade-repair.img](candidate/arm-a-smb5-provider-repaired/usb-cascade-repair.img), SHA-256 `a822f94f7badbc7264fbed1b64d2c2110e05cb28febb40b806508d5272b87556`.
- Provider-only control: [usb-cascade-repair.img](candidate/arm-b-provider-only-repaired/usb-cascade-repair.img), SHA-256 `50c6c77de584512de89bd7d194ce3fd7df77a69f41952db63b6e5fe93c4c9069`.

Both reuse the same frozen Image (`0ff4cfba...48de0d`), DTB (`7a91c9a1...91ed55`), cmdline (`91fce6a3...e27`), PDC, TLMM modules, and reader. Both retain v30h TLMM diagnostic behavior: real direction reads for offsets 0–22 and forced-input returns for 23–45. This does not validate original TLMM behavior.

The CPIO pair has 40 records and differs **only in `init`**. The init-source diff is one line: the SMB5 arm loads `qpnp-smb5-main.ko`; the control emits `PROVIDER_ONLY smb5_load=0`. Relative to the v30h baseline, both CPIOs add `modules/modules.dep`, RTC, VADC common, the repaired ADC5 module, and SMB5. The SMB5 binary retains the existing narrow compatible-string patch needed to match the generic DT compatible. All other baseline entries are byte-identical. See [candidate-pair-audit.json](report/candidate-pair-audit.json) and [cpio-entry-diff.txt](report/cpio-entry-diff.txt).

The strict ABI audit reads the modules out of each final CPIO: 28 modules, 1,261 imports (1,203 kernel-first and 58 peer-only), zero CRC mismatches and zero untracked imports. `qcom-spmi-adc5.ko` vermagic is `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`; its dependency is `qcom-vadc-common`. Both boot-v2 component readbacks pass. Full module and build provenance are under `candidate/` and `report/`.

## Reproduction and review

Run [build/rebuild.sh](build/rebuild.sh), documented in [BUILD_COMMAND.txt](BUILD_COMMAND.txt), to rebuild the module in the task-local Kbuild output and recreate both candidates. No shared Kbuild output, Image, global symbols, CRCs, or vermagic are modified.

[REVIEW_BEFORE_BOOT.md](REVIEW_BEFORE_BOOT.md) records the gates and precise, unexecuted device commands. It explicitly separates offline build evidence from runtime provider/SMB5 behavior. No UFS, writer, USB-PD, PDPHY, PHY, EUD, or DWC3 payload was added.
