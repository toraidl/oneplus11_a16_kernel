# ADC5 channel semantics audit

Date: 2026-11-29  
Scope: static/offline review of the three enabled ADC5 providers in the effective PEDM00 trees, the packaged 5.15 ADC5 module and its actual source, the OnePlus SM8250 4.19 source reference, DT bindings, and scaling helpers. No device operation, kernel/module build, or runtime test was performed for this audit.

Machine-readable row-by-row results: [channel-map.csv](channel-map.csv) and [channel-map.json](channel-map.json). The CSV has one row per enabled DT channel child (35 total). It records the decimal and hexadecimal mux code, label, DT prescale ratio, inverse gain applied to processed voltage, calibration flag, current 5.15 table entry, proposed 5.15 mapping, generic 4.19 source mapping, the 5.15 fallback index and the raw 4.19 table prescale field with its parser-usage caveat.

## Findings

1. The currently packaged 5.15 generic ADC5 table is missing exactly the enabled muxes `0x85` (`ADC5_VCOIN`) and `0x12` (`ADC5_GPIO1`) among these 35 children. `0x85` occurs once under PM8150 SID 0; `0x12` occurs once under PM8150B SID 2 and once under PM8150L SID 4. The driver's normal parser rejects entries whose selected table's `datasheet_name` is null, which matches the saved `-EINVAL` probe evidence.
2. `0x99` is already present in `adc5_chans_pmic` as `ADC5_SBUx`; it is also the binding alias `ADC5_SBUx_DIV3`. Its effective DT prescale is explicitly `<1 3>`. Do not add another table row, and do not infer the ratio from the old driver's raw table field.
3. The effective DT's prescale tuple is a physical ratio. In the packaged 5.15 driver, `prescale_index` is used as an index into that branch's ratio array only when DT omits the tuple. The five SMB5 channels all have explicit DT ratios, so the 5.15 table fallback does not determine their effective ratio.
4. There is a separate processed-value compatibility concern for the two USB temperature channels: the generic 5.15 table currently returns thermistor temperatures for `0x50` and `0x55`; the old Oplus battery consumer requests the same channel names as voltage and divides processed values by 1000 as microvolts-to-millivolts. If that consumer remains in the 5.15 target stack, a target-specific voltage mapping or consumer adaptation is required. This is distinct from ADC5 provider binding.

## Effective DT verification

The review used two already-existing effective binary trees, not a first-fragment grep of the DTBO source:

| Input | SHA-256 | Use |
|---|---|---|
| `fx3_device_analysis/overlay-tests/orig-base0-plus-dtbo.dtb` | `6c59bdcc15418cc99c6f90f0a5665fa9235f17b537b8e70d2ee5ee12c78e5b70` | Existing base plus stock-DTBO overlay result; decompiled to `orig-base0-plus-stock-dtbo.effective.dts` |
| `fx3_device_analysis/smb5-provider-candidate-20261129/candidate/arm-a-smb5-provider/dtb-v3e.dtb` | `7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55` | Frozen candidate; decompiled to `frozen-dtb-7a91c9a.effective.dts` |
| Full DTBO text snapshot `.../source/dt-evidence/dtbo.0.dts` | `dad3b53d4e37ef6cd2c46c34cd8134682dac51eeb689c4f6b2726b021551e1d0` | Full overlay source inspected as context; it contains later fragments and is not treated as the effective tree by itself |

The provider channel-child `reg`, label, enabled state, `qcom,pre-scaling`, `qcom,ratiometric`/calibration, and scale-override properties match between the two effective trees. There are 8 children on PM8150 SID 0, 18 on PM8150B SID 2, and 9 on PM8150L SID 4. All 35 are enabled, all specify `qcom,pre-scaling`, 19 select absolute calibration and 16 select ratiometric calibration, and none has a DT scale-function override. `qcom,ratiometric` selects the calibration graph; it does not select the thermistor or voltage scale function.

The channel inventory is:

| Provider | Enabled DT children (`node:reg`) |
|---|---|
| PM8150 SID 0 | `ref_gnd:00`, `vref_1p25:01`, `die_temp:06`, `vph_pwr:83`, `vcoin:85`, `xo_therm:4c`, `skin_therm:4d`, `pa_therm1:4e` |
| PM8150B SID 2 | `ref_gnd:00`, `vref_1p25:01`, `die_temp:06`, `chg_temp:09`, `bat_id:4b`, `smb1390_therm:0e`, `smb1355_therm:4e`, `usb_temp_adc:50`, `board_id:12`, `pm8150b_therm1:53`, `pm8150b_therm2:54`, `vph_pwr:83`, `conn_therm:4f`, `chg_sbux:99`, `mid_chg_div6:1e`, `usb_in_i_uv:07`, `usb_in_v_div_16:08`, `usb_supplementary_temp_adc:55` |
| PM8150L SID 4 | `ref_gnd:00`, `vref_1p25:01`, `die_temp:06`, `board_id:12`, `pm8150l_therm1:54`, `vph_pwr:83`, `camera_flash_therm:4d`, `skin_msm_therm:4e`, `pa_therm2:4f` |

For the five SMB5-required names, the effective PM8150B map is `mid_voltage -> 0x1e`, `usb_in_current -> 0x07`, `sbux_res -> 0x99`, `vph_voltage -> 0x83`, and `chg_temp -> 0x09`. The same node also declares `usb_temp_adc -> 0x50` and `usb_supplementary_temp_adc -> 0x55`; both are included in the row-by-row audit because their semantics can affect the Oplus USB-temperature consumer.

## Packaged 5.15 implementation and source provenance

The candidate's packaged `qcom-spmi-adc5.ko` SHA-256 is `8bebf56058c1daff65ce8c778061f44eb25308901649eb42b67e8b429fcf1365`, byte-identical to `fx3_device_analysis/reserve5-writer-offline/build/msm-kernel-output/drivers/iio/adc/qcom-spmi-adc5.ko`. Its `.qcom-spmi-adc5.o.cmd` names `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/iio/adc/qcom-spmi-adc5.c` as the compiled source and contains `-DOPLUS_FEATURE_CHG_BASIC`. The packaged source snapshot has the same SHA-256 as that source: `3ec9efdfd3237819f5e0fa3025543760d65226821a7cd01d0865e430318f1327`. This ties the review to the module actually packaged in the candidate rather than choosing a same-named source tree by guess.

For compatible `qcom,spmi-adc5`, that source selects `adc5_data_pmic`, whose `.adc_chans` is `adc5_chans_pmic`; it does not select the rev2, ADC7, or lite table. In the selected generic table, `ADC5_VCOIN` and `ADC5_GPIO1` have no initialized `datasheet_name`, while `ADC5_SBUx` is initialized as an IIO voltage channel with default scaling. `adc5_get_dt_channel_data()` rejects an in-range channel if the selected table slot has no `datasheet_name`; this explains the specific table-validation failure without invoking a TLMM explanation.

The packaged `qcom-vadc-common.ko` is also byte-identical to the existing MSM build output (SHA-256 `72093a37ba2d28724211fd9fb143c577b21b70c79a1984a44bb6e7dbbb775344`). Its `.cmd` names the same MSM kernel tree's `qcom-vadc-common.c`; the source hash is `c701a667fc6c17003c0c27c9a35641855965e7e980dbd3fb4284fafc39765aa7`.

The corresponding 5.15 binding header is `oneplus11_a16/kernel_platform/msm-kernel/include/dt-bindings/iio/qcom,spmi-vadc.h` (SHA-256 `f902ae6e5f9d1ff10263748003c38cfb6d51e20ba1045c9803f9ed7bec7ba83a`). It defines `ADC5_VCOIN=0x85`, `ADC5_GPIO1=0x12`, and both `ADC5_SBUx=0x99` and `ADC5_SBUx_DIV3=0x99`. The 5.15 C scale enum is in `oneplus11_a16/kernel_platform/msm-kernel/include/linux/iio/adc/qcom-vadc-common.h` (SHA-256 `b275388e2cfa5fb3a2b6604f8a8fb5eb06bfda88f828538afe7c48e9179df956`).

## 4.19 source reference and scale semantics

The separate `/home/bruce/android_kernel_oneplus_sm8250` source reference maps compatible `qcom,spmi-adc5` to `data_pmic5 -> adc_chans_pmic5`. Its distinct `qcom,spmi-adc5-7225`, `qcom,spmi-adc5-7225_s`, and `qcom,spmi-adc5_21027` compatibles select other tables and are not selected by the effective generic compatible. Therefore those specialized channel tables are not used as PEDM00 evidence. The generic table includes `ADC_VCOIN`, `ADC_GPIO1` under `OPLUS_FEATURE_CHG_BASIC`, and `ADC_SBUx`. The 4.19 source file hash is `22b078984421ca78ab989f2d0db477faf5ae27c6571baa9d7a2c45d7942c9648`.

No stock 4.19 `.qcom-spmi-adc5.o.cmd` or package-specific config was found to tie preprocessor flags to a shipped stock binary. Accordingly, conditional entries are marked as conditional in the CSV rather than promoted to a claim about a specific stock binary. The source-level generic table is confirmed; its compile-time Oplus options are not.

The 4.19 binding header is `/home/bruce/android_kernel_oneplus_sm8250/include/dt-bindings/iio/qcom,spmi-vadc.h` (SHA-256 `ed8c6aede8aca2adb23e95d3012e0c3116a117cd641e662f37ab8157a69aecf6`); its C scale enum is in `/home/bruce/android_kernel_oneplus_sm8250/drivers/iio/adc/qcom-vadc-common.h` (SHA-256 `f69dd6591f14083f8b1a19af02297332666a1708cca4c7179b2b23077b1aeb4e`), and the matching branch's `qcom-vadc-common.c` SHA-256 is `228347d07a4e973b37ed40ddfbe5698516bb4d24a19c763eb0c442822e39e9a0`. The driver and binding names therefore map to the same physical mux codes across these two source trees, while the function enum integers do not.

Both branches use the same nine physical prescale ratios in order: index 0=`1/1`, 1=`1/3`, 2=`1/4`, 3=`1/6`, 4=`1/20`, 5=`1/8`, 6=`10/81`, 7=`1/10`, 8=`1/16`. The DT parser looks up the literal numerator/denominator pair. Processed voltage scaling restores the divider by multiplying by denominator/numerator: `<1 3>` means an input ratio of 1:3 and a ×3 restore. Do not copy a table index as if it were a DT ratio. In the 5.15 source, the generic table's `prescale_index` is used only when `qcom,pre-scaling` is absent. In the inspected 4.19 source, the table has a `prescale_index` field, but source search finds no reads of it and `adc_get_dt_channel_data()` sets `prop->prescale` only when the explicit DT pair parses; this effective tree supplies that pair for all 35 children. The 4.19 CSV values therefore preserve the raw source field and show its hypothetical ratio-index interpretation only for comparison, not as a proven runtime fallback. For example, the 4.19 VPH/SBU raw field is 3, MID's is 6, and USB input voltage's is 16 (outside the nine-entry array); their effective DT ratios are respectively 1:3, 1:3, 1:6, and 1:16 as recorded in the CSV.

Use the branch's symbolic scale-function enum from its `qcom-vadc-common.h`; the related numeric DT scale constants are in that branch's binding header. The enum integers differ: 4.19 `PMIC_THERM=8`, `PM5_CHG_TEMP=10`, `PM5_SMB_TEMP=11`; 5.15 `PMIC_THERM=9`, `PM5_CHG_TEMP=11`, `PM5_SMB_TEMP=12`. Do not copy numeric enum values between branches. The shared names implement broadly corresponding voltage, PMIC-die, and charger-temperature models, but the helper implementations and integer-rounding order are not byte-for-byte equivalent. More importantly, the 5.15 PM5 SMB-temperature function is linear while the 4.19 generic source conditionally maps the SMB1390 AMUX channel through the 100-kOhm thermistor function under `OPLUS_FEATURE_CHG_BASIC`. The actual 4.19 build flag is unverified, so `smb1390_therm@0e` remains a temperature-curve decision requiring target configuration/consumer confirmation.

## Recommended mapping and fallback behavior

The smallest justified provider-binding repair is to add real entries to the 5.15 generic ADC5 table for the two missing physical muxes, preserving ordinary validation and every DT child:

| Mux | Effective channel(s) | Recommended 5.15 IIO type and function | Recommended fallback index | Reason |
|---|---|---|---:|---|
| `0x85` / 133 `ADC5_VCOIN` | PM8150 SID 0 `vcoin`, DT `<1 3>` | `IIO_VOLTAGE`, `SCALE_HW_CALIB_DEFAULT` | 1 (`1/3`) | Generic 4.19 table confirms VCOIN as voltage; DT explicitly has a 1:3 divider. The fallback is chosen to agree with this board's explicit ratio, not copied from legacy index 3. |
| `0x12` / 18 `ADC5_GPIO1` | PM8150B and PM8150L `board_id`, DT `<1 1>` | `IIO_VOLTAGE`, `SCALE_HW_CALIB_DEFAULT` | 0 (`1/1`) | Generic 4.19 source has the board-ID voltage row under `OPLUS_FEATURE_CHG_BASIC`; effective board-ID inputs are ratiometric and 1:1. |
| `0x99` / 153 `ADC5_SBUx` | PM8150B `chg_sbux`, DT `<1 3>` | Existing `IIO_VOLTAGE`, `SCALE_HW_CALIB_DEFAULT` | Existing index 1 (`1/3`) | Already supported in packaged table and binding; retain it without duplicate entry. |

The missing-entry repair must not remove any valid DT channel, bypass validation, add an empty table slot, or return a fabricated constant. Both `board_id` children share mux `0x12`; one valid table mapping should permit normal validation for both provider instances.

### Read-only comparison with `adc5-channel-repair-20261129`

The candidate source was inspected read-only for semantic conflicts. Its proposed IIO types and scale functions for VCOIN and board ID agree with this audit, and it adds no duplicate SBUx row. Its new 5.15 fallback fields are VCOIN index 3 and GPIO1 index 1, while this report recommends index 1 and index 0 to match the explicit PEDM00 DT ratios 1:3 and 1:1. This is a fallback-policy difference only: the effective DT gives all children explicit `qcom,pre-scaling`, so neither candidate's fallback is used for these 35 nodes. The older source table's raw values could be kept as documented generic defaults, but they are not proven active 4.19 stock behavior because that parser does not read `prescale_index`. The repair report should describe them as unverified source defaults rather than measured or runtime-confirmed stock fallback.

For SMB5's five channels, retain the effective DT values and the current IIO semantics: MID voltage is voltage/default with DT 1:6; USB input current is voltage/default with DT 1:1 (SMB5 uses the processed microvolts in its current calculation); SBUx is voltage/default with DT 1:3; VPH is voltage/default with DT 1:3; charger temperature is IIO temperature/PM5 charger-temp with DT 1:1. These ratios are explicit; the old 4.19 raw table fields are not consumed as fallbacks by the inspected parser.

For USB temperature, the OnePlus SM8250 consumer source requests `usb_temp_adc` and `usb_supplementary_temp_adc`, reads each with `iio_read_channel_processed()`, and divides by 1000 as a voltage in microvolts. The generic 5.15 entries at `0x50` (`ADC5_AMUX_THM4_100K_PU`) and `0x55` (`ADC5_GPIO4_100K_PU`) currently use the 100-kOhm thermistor function, so the processed result is a temperature rather than that expected voltage. The old generic source has Oplus-conditioned voltage mappings for these paths, but the exact stock 4.19 build options are unavailable. If the same consumer is present in the 5.15 target, preserve its voltage contract with a target-scoped mapping or adapt the consumer; do not silently change the global meaning of these muxes without auditing other consumers. This is a functional compatibility gate beyond making the provider probe.

## Saved runtime evidence and limits

The supplied saved capture `fx3_device_analysis/exp-boot1/device-logs/smb5-rtc-adc-providers-only-20261129/raw-diagnostic-extract.txt` records at lines 1997, 2001, and 2005 the provider errors `vcoin invalid channel number 133`, `board_id invalid channel number 18` on PM8150B, and the same `board_id` error on PM8150L. Lines 2505 and 2511 record `provider_iio_bound=0` and `SMB5 not-bound`. The companion runtime report says SMB5 was intentionally not loaded, so its unbound state is not a consumer probe result. These provider errors agree with the source's null-table-entry rejection. They are not evidence of a TLMM root cause; TLMM remains on the separate v30h diagnostic path.

This report establishes source/DT semantics and a minimal defensible mapping. It does not establish build success, live module binding after a repair, ADC sample values, USB-temperature curve correctness on the 5.15 target, or physical-device acceptance. Acceptance should require: source-level table entries for 0x85 and 0x12 with no duplicate 0x99; rebuilt packaged module traceable to the edited source; offline confirmation that all 35 DT children remain and validate with their explicit prescales; IIO channel type/processed-value checks for all five SMB5 inputs; explicit resolution of the 0x50/0x55 consumer contract and 0x0e SMB-temperature curve; and, when authorized, separate runtime evidence that the three providers bind and SMB5 completes probe. No such build or runtime acceptance was performed here.
