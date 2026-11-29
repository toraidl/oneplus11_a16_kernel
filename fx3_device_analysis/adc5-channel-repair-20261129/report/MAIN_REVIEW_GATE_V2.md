# Main review: ADC5 module and target detector

No device boot is authorized by this offline review. Preserve original v1 artifacts. Use the TLMM standard-reserved-range validation first before any integration; these v2 images still retain the v30h direction override limitation.

The driver patch adds only VCOIN0x85 and GPIO1/board-id0x12. Stock fallback ratios are preserved by numeric value (1:6 and1:3), with effective DT overrides to1:3 and1:1 respectively. Existing SBUx0x99 was not duplicated. Offline coverage reports35/35 enabled channels. Independent semantic audit remains pending.

Main review found a v1 detector defect: it required parent compatible qcom,pm8150b, while actual valid5.15 provider-only capture records parent_compatible=qcom,spmi-pmic and stock DTBO declares that generic PMIC compatible. The v1 image pair is retained as an untested superseded detector.

The separate build/build_candidate_gate_v2.py fixes the predicate to generic qcom,spmi-pmic plus exact SID2, ADCreg0x3100, qcom,spmi-adc5, full OF_FULLNAME=/soc/qcom,spmi@c440000/qcom,pm8150b@2/vadc@3100, actual IIO parent driver link and matching DRIVER uevent/registered driver. This does not treat PM8150/PM8150L readiness as PM8150B readiness. The old predicate accidentally checked existence of the uevent path instead of preserving the driver-link check; v2 saves the actual driver-link result before reading uevent.

Provider-only v2 SHA256: 9d78a491f5c1da62e75cc25eeb34813ca4e27ee03e024b92f6eda518ae23e53d
SMB5 v2 SHA256: fd77c7e54b6b020390efb9e26446ede8fe700f372466fa745930ee3647fefc5b

Both actual packages pass28-module/1261-import audit with zero mismatch/untracked and bootv2 readback. report/candidate-pair-gate-v2-audit.json checks pair CPIO only differs in init. No ADC hardware samples or live binding acceptance have been obtained for either repaired module.

Reproduction (from workspace root):

```sh
python3 fx3_device_analysis/adc5-channel-repair-20261129/build/build_candidate_gate_v2.py --provider-only
python3 fx3_device_analysis/adc5-channel-repair-20261129/build/build_candidate_gate_v2.py
python3 fx3_device_analysis/adc5-channel-repair-20261129/build/audit_candidate_pair_gate_v2.py
```

The root SHA256SUMS.txt belongs to the original delivery and was not replaced; each new v2 arm has its own SHA256SUMS.txt and the separate v2 review manifest covers the new builder, audit and report.


## Main-thread correction after independent review (2026-11-29)

The preceding v1/v2 statements about preserving a stock runtime fallback are superseded. The inspected 4.19 parser does not read the channel-table prescale_index field; all35 effective children have explicit DT pre-scaling. Those raw fields were not evidence of actual stock fallback behavior. The v3 source chooses missing-entry defaults to match PEDM00 DT: VCOIN index1=1:3 and GPIO1 index0=1:1. Explicit-DT behavior is unchanged.

35/35 is table/parser coverage, not proof of equivalent conversion semantics. Independent audit identifies a potential Oplus USB-temperature consumer voltage-vs-temperature contract at0x50/0x55 and unresolved stock configuration for0x0e. These are separate integration gates; current five SMB5 channel mappings do not include those three channels. No sampling or physical acceptance is established. See adc5-channel-audit-20261129/report.md and MAIN_REVIEW_GATE_V3.md.
