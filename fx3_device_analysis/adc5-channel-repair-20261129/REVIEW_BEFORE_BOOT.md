# REVIEW_BEFORE_BOOT — offline candidates only

> **DIAGNOSTIC_ONLY. NOT DEVICE-TESTED. SMB5/ADC5 NOT YET ON HARDWARE. Do not run before independent main-thread review of the source patch, both exact image hashes, the candidate CPIO audit, and explicit device authorization.**

## Exact candidate hashes

- SMB5 arm: `a822f94f7badbc7264fbed1b64d2c2110e05cb28febb40b806508d5272b87556`.
- Provider-only arm: `50c6c77de584512de89bd7d194ce3fd7df77a69f41952db63b6e5fe93c4c9069`.

## Findings to review

1. The captured failure was source-compatible and actionable: the exact 5.15 main table lacked `0x85` VCOIN and `0x12` board-id, while existing `0x99` SBUx support was present. The repaired source adds only the two missing rows and retains the driver's invalid-channel checks.
2. The default prescale values were mapped by comparing actual numeric ratios, not copying enum/table indices. The first nine stock 4.19 and 5.15 ADC5 ratios match by value. Stock fallback defaults are preserved; explicit DT properties continue to select VCOIN 1:3 and board-id 1:1.
3. `adc5_find()` now gates on the IIO device's `of_node` compatible `qcom,spmi-adc5`, ADC `reg` base `0x3100`, parent compatible `qcom,pm8150b`, parent SID `2`, an IIO device driver link, the registered `qcom-spmi-adc5` platform driver, and `DRIVER=qcom-spmi-adc5` in the device uevent. PM8150@0 or PM8150L@4 cannot satisfy the gate by merely binding.
4. Init logs each of the three ADC node paths' compatible/status/reg/parent/SID and driver-link state; emits the exact frozen effective-DT channel metadata (reg, label, prescaling, ratiometric flag and settle-time marker); and reports attributes from the specifically identified PM8150B IIO device. It lists metadata only and does not read ADC values. RTC/alarmtimer diagnostics are retained.
5. Both final CPIOs pass the package-derived strict ABI audit and boot-v2 component readback. Their CPIOs differ only in `init`; details and every per-entry baseline hash are in `report/candidate-pair-audit.json`.

## Candidate limitations and fixed inputs

- Both arms retain v30h TLMM diagnostic behavior: real reads at offsets 0–22, forced-input return at 23–45. It remains diagnostic and may affect cached direction semantics. The original TLMM path is not repaired or validated here.
- Baseline-to-candidate CPIO changes include the necessary diagnostic init, new provider modules (`rtc-pm8xxx`, `qcom-vadc-common`, repaired `qcom-spmi-adc5`), generated `modules/modules.dep`, and the SMB5 module with the already-existing fixed-width OF compatible match patch. This complete delta is disclosed in `report/candidate-pair-audit.json`; the two new arms themselves vary only SMB5 load/marker.
- Image, DTB, cmdline, PDC, pinctrl modules, and reader are byte-identical to frozen v30h. No writer/UFS, USB-PD/PDPHY/PHY, redriver, EUD, or DWC3 module is added.
- Offline coverage/build/package evidence does not establish on-device module load, IIO attributes, probe success, safe boot, USB behavior, or user-visible behavior.

## Device gate sequence

If a later device run is authorized, the **provider-only arm must run first**. Continue to the SMB5 arm only after a valid capture, normal stock recovery, RTC plus selected alarmtimer bound, the exact PM8150B SID 2 ADC5 provider bound with useful channel attributes, and all other gates pass. Verify the three ADC node states and confirm no invalid-channel error remains. The required SMB5 channels are `mid_voltage`, `usb_in_current`, `sbux_res`, `vph_voltage`, and `chg_temp`; verify their channel attributes are present in the target IIO report. Do not infer channel values or sample them for this gate.

For the SMB5 arm, separately inspect SMB5 compatible/modalias, exact device-driver binding, first probe outcome, and deferred suppliers. A successful SMB5 probe still does not validate PDPHY, UDC, or gadget operation. Any no-capture, provider mismatch, unresolved required attribute, failed stock recovery, STOP marker, or unexpected anomaly ends the sequence.

Exact wrapper commands are in [device-test-command.txt](device-test-command.txt). They are review-only and **were not executed**. The ARTEMIS/ADB/fastboot environment was not touched by this offline task.
