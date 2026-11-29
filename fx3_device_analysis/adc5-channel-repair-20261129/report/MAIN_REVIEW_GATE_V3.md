# Main review: v3 ADC5 defaults and semantic limits

OFFLINE ONLY. No device boot executed or authorized here. The TLMM standard-reserved-range candidate remains the first validation step; this ADC pair still inherits v30h diagnostic direction overrides. V1/v2 artifacts are retained.

The independent audit establishes that the legacy4.19 table prescale_index fields have no read reference in the inspected parser. Prior reports calling these verified stock runtime defaults were incorrect; errata are appended to semantics.md and MAIN_REVIEW_GATE_V2.md.

V3 adds only missing VCOIN0x85 and GPIO1/board-id0x12 as calibrated IIO voltage channels. Defaults are index1=1:3 and index0=1:1, matching PEDM00 effective DT. All35 children have explicit DT pre-scaling, so current-DT behavior is unchanged from v1/v2. ExistingSBUx0x99 remains untouched. Source patch: source/qcom-spmi-adc5-fallback-v3.patch. Private module build: build/module-v3/.

The target detector retains the v2 correction: generic qcom,spmi-pmic parent, SID2, ADCreg0x3100, full PM8150B OF_FULLNAME, actual driver-link and DRIVERuevent.

IMPORTANT:35/35 means table/parser coverage, not equivalent conversion semantics. The independent audit identifies a possible old Oplus voltage consumer vs generic thermistor-temperature mismatch at0x50/0x55, and uncertain stock configuration for the0x0e curve. These are separate integration gates. The five SMB5-required inputs are0x1e,0x07,0x99,0x83,0x09; the old Oplus USB-temperature consumer is not included in these test packages. Do not claim full USB-temperature compatibility or sample correctness.

Private Kbuild completed. Each actualCPIO audits28modules/1261imports, zeroCRC mismatch/untracked; bootv2 readback passes; pairCPIO onlyinit differs. Actual numerical samples and binding after repair remain untested.

Provider-only v3 SHA256: cf2841e74cfd976c5295bd8d028e5da8e146145422edb9e6740522f66f2e8149

SMB5 v3 SHA256: 42272cc9c6f24b1894229badf4992cc55cb7eec31dd9ca558e764bf8e0caa9a8

Reproduce using `python3 fx3_device_analysis/adc5-channel-repair-20261129/build/rebuild_gate_v3.py`. The rebuild writes only isolated v3 Kbuild/module/candidate outputs. The output kernel tree source is read only via make O=/M=.

Original root manifest is archived as SHA256SUMS.delivery-v1.txt; current root manifest reflects explicit report errata and new v3 evidence. Original candidate manifests and images remain unchanged.
