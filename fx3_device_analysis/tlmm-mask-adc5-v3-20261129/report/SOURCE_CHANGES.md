# Source and payload changes

## Inherited and changed source

- Both init sources begin with the exact successful standard-mask baseline source at `source/input/mask-baseline/init_kexecfull.c`.
- Arm init source diffs are preserved as `candidates/arm-a-smb5-consumer/init_kexecfull.patch` and `candidates/arm-b-provider-only/init_kexecfull.patch`; their only pair-specific behavior is one SMB5 load versus the explicit provider-only marker.
- The ADC5 module is reused without rebuilding from v3. Its reviewed source and exact patch snapshot are in `source/input/adc5-source-v3/`; the `.ko` payload is SHA-256 `40b2ca9b51dd13c1783bef32e772292061af4965979bab2bf1d3cbf74c6d8710`.
- RTC, qcom-vadc-common, ADC5, and the original SMB5 module are immutable input snapshots in `source/input/additional-modules/`. SMB5 compatible matching is the existing fixed-width module patch, recorded in each candidate's `smb5-match-patch.json`.
- The checked-in builder, patch utility, ABI auditor snapshot, mask boot input snapshot, source patch, and v3 diagnostic reference are all included in this task directory and covered by `report/SHA256SUMS.txt`.

## Init behavior

- Retains the mask baseline's exact pinctrl-msm parameters: `skip_direction=-1`, real direction first `0`, last `1000000`, force-input first `0`, last `-1`, skip-range `0..-1`, trace enabled. No `0..22`/`23..45` directional override remains.
- Adds sysfs reads of the live TLMM `gpio-reserved-ranges` property and keeps the existing read-only TLMM direction diagnostics. It performs no TLMM direction writes.
- Loads RTC, qcom-vadc-common, and the reviewed v3 ADC5 provider, then checks RTC/alarmtimer and the exact SID2 ADC5 IIO device. The ADC finder requires `qcom,spmi-pmic`, parent SID 2, ADC reg `0x3100`, the exact `/soc/qcom,spmi@c440000/qcom,pm8150b@2/vadc@3100` OF full name, the live IIO device driver link, platform driver registration, and matching `DRIVER`/`OF_FULLNAME` uevent fields.
- Reports RTC/alarmtimer state, all three ADC node compatible/status/reg/parent/driver state, the SMB5 required-channel property, and provider IIO attribute names. It reads no ADC values. The live SMB5 `io-channel-names` property is logged even when the provider is absent. Frozen channel reference strings are explicitly labeled static references, not runtime findings.
- Arm A loads SMB5 once after the provider wait. Arm B logs `PROVIDER_ONLY smb5_load=0` and does not load SMB5.
- No UFS or writer, USB-PD, PDPHY, PHY, redriver, EUD, DWC3, or downstream module is added or loaded.

## CPIO delta

Each arm differs from the tested mask CPIO only at `init`, adds `modules/modules.dep`, and adds the four provider/consumer modules. Per-entry payload SHA-256, size, all 13 newc fields, and metadata-change flags are recorded in each candidate's `cpio-entry-diff.json`. The paired CPIOs differ only in the `init` payload, with identical newc metadata for every entry.
