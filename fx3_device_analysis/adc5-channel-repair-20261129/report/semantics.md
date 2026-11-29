# ADC5 table and scaling semantics

## Source provenance

- The packaged source is the matching `oneplus11_a16/kernel_platform/msm-kernel/drivers/iio/adc/qcom-spmi-adc5.c`, SHA-256 `3ec9efdfd3237819f5e0fa3025543760d65226821a7cd01d0865e430318f1327`.
- Its original built `.ko` exactly matches `oneplus11_a16/kernel_platform/out/kona-thinlto/dist/qcom-spmi-adc5.ko`, SHA-256 `8bebf56058c1daff65ce8c778061f44eb25308901649eb42b67e8b429fcf1365`. The frozen candidate's original `qcom-vadc-common.ko` likewise matches the same dist artifact (SHA-256 `72093a37ba2d28724211fd9fb143c577b21b70c79a1984a44bb6e7dbbb775344`).
- Both driver source snapshots, matching binding headers, and both VADC common source/header families are preserved under `source/`. The actual source patch is `source/qcom-spmi-adc5.patch`.

## Relevant rows and effective DT overrides

- 4.19 `adc_chans_pmic5[]` defines VCOIN (`ADC_VCOIN`, 0x85) as IIO voltage / `SCALE_HW_CALIB_DEFAULT` / fallback ratio index 3 (1:6). The 5.15 ratio table has the same numerical 1:6 at index 3. The effective PM8150 DT explicitly sets 1:3, which the existing DT parser resolves and places in channel properties.
- 4.19 `adc_chans_pmic5[]` defines GPIO1 board-id (`ADC_GPIO1`, 0x12; under `OPLUS_FEATURE_CHG_BASIC`) as IIO voltage / `SCALE_HW_CALIB_DEFAULT` / fallback ratio index 1 (1:3). The 5.15 ratio table has the same numerical 1:3 at index 1. Effective PM8150B and PM8150L DT explicitly set 1:1.
- `ADC5_SBUx` (0x99) was already present in the actual 5.15 main table as IIO voltage / default scaling / prescale index 1 (1:3); the effective SMB5 channel node explicitly also sets 1:3. No SBUx table entry was added.

The patched array leaves ADC register values and hardware mux selection untouched. Existing parse logic still rejects channels with no populated table entry. `ADC5_CHAN_VOLT` supplies the voltage IIO type and processed mask, while `SCALE_HW_CALIB_DEFAULT` keeps the normal calibrated voltage converter. DT-provided pre-scaling still goes through `qcom_adc5_prescaling_from_dt()` and `qcom-vadc-common`; no helper or global export was changed. The full per-channel table/type/name/scale audit is [channel-coverage.json](channel-coverage.json): 35/35 enabled DT channels mapped, no missing rows.

## Validation evidence

`build/audit_channel_coverage.py` parses the actual 5.15 binding values and patched `adc5_chans_pmic[]`, compares the stock 4.19 and 5.15 ratio values, and checks all three effective DT channel sets. The built ELF retains the `vcoin`, `board_id_vdata`, and existing `chg_sbux` strings. Actual CPIO modules pass the pinned kernel-first / peer-only strict import audit with zero mismatches and zero untracked symbols. This is static/package evidence, not live ADC conversion evidence.


## Main-thread correction after independent review (2026-11-29)

The preceding v1/v2 statements about preserving a stock runtime fallback are superseded. The inspected 4.19 parser does not read the channel-table prescale_index field; all35 effective children have explicit DT pre-scaling. Those raw fields were not evidence of actual stock fallback behavior. The v3 source chooses missing-entry defaults to match PEDM00 DT: VCOIN index1=1:3 and GPIO1 index0=1:1. Explicit-DT behavior is unchanged.

35/35 is table/parser coverage, not proof of equivalent conversion semantics. Independent audit identifies a potential Oplus USB-temperature consumer voltage-vs-temperature contract at0x50/0x55 and unresolved stock configuration for0x0e. These are separate integration gates; current five SMB5 channel mappings do not include those three channels. No sampling or physical acceptance is established. See adc5-channel-audit-20261129/report.md and MAIN_REVIEW_GATE_V3.md.
