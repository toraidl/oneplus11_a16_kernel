# Independent main-thread review gate — no device test performed

This directory contains two offline diagnostic images only. Neither was booted. The main thread must review the sources, CPIO/image evidence, hashes, and limits before separately authorizing any device test.

## Baselines and output image hashes

- Device-tested standard-mask baseline image: `1252592f80763139669056d49983f2a8fd28df03b27fcd96743b5baeac76af74`.
- Historical ADC5 repair v1 SMB5-arm image (not the later v3 image) used only as provenance for existing diagnostic/module work: `a822f94f7badbc7264fbed1b64d2c2110e05cb28febb40b806508d5272b87556`.
- Historical ADC5 repair v1 provider-only image (not the later v3 image) used only as provenance: `50c6c77de584512de89bd7d194ce3fd7df77a69f41952db63b6e5fe93c4c9069`.
- New arm A, SMB5 consumer: `f264b05edaba63914b4d486db8956fb977bbd8c100f9c9d37ef745dbefd86204`.
- New arm B, provider-only: `957109797d47287f0cb692e11c9e14310ca8618b28540fe2404d2649d67b5817`.
- Reused v3 ADC5 module: `40b2ca9b51dd13c1783bef32e772292061af4965979bab2bf1d3cbf74c6d8710`.
- Patched SMB5 module: `82113123b0b606f98ad512602ddc11322c2175262a89ac4a06b707e0fc8c081f`.

Exact component and archive hashes are in each arm's `SHA256SUMS.txt`, `bootv2-readback.json`, and `cpio-entry-diff.json`.

## Fixed baseline components

Both arms use the tested mask baseline Image, DTB, cmdline, PDC, pinctrl-msm, pinctrl-kona, and reader payloads. Their hashes are guarded by the builder. The merged-DTB evidence was copied with the baseline inputs: stock DTBO entry 0 and `androidboot.dtbo_idx=0` are recorded; merge/readback retained `gpio-reserved-ranges` cells `[28,4,40,4]`. The live log reads this property from sysfs and labels its source as sysfs.

The init retains the tested mask's exact parameters: `fx3_diag_skip_direction=-1 fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=1000000 fx3_diag_force_input_first=0 fx3_diag_force_input_last=-1 fx3_diag_skip_range_first=0 fx3_diag_skip_range_last=-1 fx3_diag_trace_direction=1`. No old real-read `0..22` or force-input `23..45` settings remain.

## Package evidence

- Both images passed the builder's boot-v2 packed-component byte readback.
- Both actual CPIOs contain 28 modules and 1261 imports: 1203 kernel-first and 58 peer-only. Package-derived ABI reports show zero CRC mismatches and zero untracked imports.
- Baseline-to-arm CPIO delta is exactly `init`, four module payloads, and `modules/modules.dep`; every other payload is unchanged. Pair-to-pair CPIO delta is `init` only.
- Runtime ADC matching is gated on the generic `qcom,spmi-pmic` parent, SID 2, ADC reg `0x3100`, exact OF full name, live IIO driver link, registered platform driver, and matching driver/full-name uevent fields. It does not fall back to `qcom,pm8150b` parent matching.
- Node/channel references and live metadata are labeled separately. No ADC sample/value is read. Static channel strings are not asserted as runtime truth.

## Acceptance boundary

This is static package/build evidence only. It does not establish module load success, live RTC/ADC/SMB5 binding, channel attribute availability, safe boot, GPIO ownership, all-GPIO access, USB-PD/PDPHY/PHY/redriver/EUD/DWC3 binding, or UDC/gadget operation. The provider-only arm is the first proposed test; the SMB5 arm is gated on a separately reviewed successful provider-only result. Exact commands are preserved in `NOT_EXECUTED_DEVICE_COMMAND.txt` and were not run.
