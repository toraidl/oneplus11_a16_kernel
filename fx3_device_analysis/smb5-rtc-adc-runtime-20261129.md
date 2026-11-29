# SMB5 RTC/ADC5 provider-only runtime capture — 2026-11-29

## Decision

The first, provider-only arm produced a valid 5.15.197 raw ramoops capture and returned safely to stock. RTC and the selected alarmtimer child bound. The PM8150B ADC5 provider did **not** bind: the raw probe log reports an invalid `board_id` channel number 18 and `probe ... failed with error -22`; live IIO inspection reports `provider_iio_bound=0`. Therefore the reviewed gate for the SMB5 consumer arm was not met. The original SMB5 candidate was **not** booted. No further boot was run.

This is diagnostic evidence only. The image retains v30h's real TLMM direction reads for offsets 0–22 and forced-input returns for 23–45; it does not validate original TLMM behavior, all GPIOs, PDPHY, UDC, or USB gadget operation.

## Target, preflight, command

Target remained the sole USB device `7f95dee9`, model PEDM00 / device OP4E5D, SoC kona, build `C.3601857-f47121-f4775e`, stock `4.19.325-perf+ #155`. Before the run: ADB state `device`, `boot_completed=1`, battery 100%, and root `exp-boot1/device-logs/STOP_ALL_TESTS` absent. The runner repeated its stock kernel, boot-complete, battery and serial checks immediately before rebooting to bootloader.

Exact command: [device-test-command.txt](exp-boot1/device-logs/smb5-rtc-adc-providers-only-20261129/device-test-command.txt)

Provider-only image SHA-256: `516774c3d318a03e5b1b859ec118ec323a704554a76f64f440d311a43f6276c6` (recorded in the run directory). This is the reviewed provider-only image. It was booted with `fastboot boot`; no partition was flashed.

## FFS capture and runner outcome

`fastboot boot` returned 0. The 22d9:2767 reader appeared at t=55s. Its one-shot first read returned 4,194,304 bytes in raw `DBGC` format. The existing validator accepted the capture, found the 5.15.197 banner and verified the base diagnostic chain. Raw capture SHA-256: `a10a1133488dbf55bda5ee2a6738a2579ef33b294455f5005760efdd0215c1fa`. Runner final status was `capture_ok=1 diagnostic_chain_ok=1`; normal stock ADB returned at t=182s and `boot_completed=1` at t=195s (runner exit 0).

The runner's base-chain acceptance does not substitute for the separate provider gate. The raw capture, validator JSON/text, one-shot PyUSB output, test log, fastboot output and line-numbered diagnostic excerpt are preserved in `exp-boot1/device-logs/smb5-rtc-adc-providers-only-20261129/`.

## Runtime findings

- **RTC/alarmtimer:** `rtc-pm8xxx.ko` load rc=0. `rtc0` is `rtc-pm8xxx`, its reported compatible is `qcom,pm8941-rtc`, and the RTC driver is bound. The runtime diagnostic separately reports `alarmtimer_driver_bound=1` and selected platform device `/sys/bus/platform/devices/alarmtimer.0.auto`; this is stronger than observing `rtc0` alone.
- **ADC5 load and probes:** `qcom-vadc-common.ko` and `qcom-spmi-adc5.ko` load rc=0. Probe logs show PM8150, PM8150B and PM8150L ADC nodes fail with `-22`; for target PM8150B@2 `vadc@3100`, `board_id invalid channel number 18` is followed by `adc get dt data failed` and probe failure. The live report says `ADC5-LIVE provider_iio_bound=0`. No IIO parent binding or usable channel attributes were reported, and the runtime line does not report the target node's `compatible` value.
- **PDC/SPMI:** qcom-pdc load rc=0, PDC bound, SPMI arbiter bound, and all 10 real SPMI peripherals bound (the `spmi-0` arbiter pseudo-node is not counted as a peripheral). The captured base diagnostic chain verifies.
- **TLMM/Kona diagnostic baseline:** both `pinctrl-msm.ko` and `pinctrl-kona.ko` load rc=0; the kona pinctrl device binds, and its probe returns rc=0. This is only the v30h diagnostic path described above, not original TLMM or full GPIO acceptance.
- **Other probe state:** the three core PMIC GPIO providers bind. The PM8009 auxiliary GPIO remains unbound and the deferred list reports `regulator-dbb1` waiting on its PM8009 pinctrl supplier. PDPHY is unbound and UDC is absent. These statuses do not establish USB gadget behavior.
- **SMB5 consumer:** explicit `PROVIDER_ONLY smb5_load=0` marker is present. `qpnp-smb5-main.ko` is absent from the module load map; the SMB5 device reports driver unregistered/unbound. This is intentional control behavior, not a test of SMB5 probe success or failure.

The capture's important raw lines, with one-based line numbers and byte offsets, are in `raw-diagnostic-extract.txt`; validator details are in `ffs-validation-attempt-1.json`. The runtime does not provide a bound ADC5 IIO channel set, so none is inferred.

## Stock recovery and reserve5 provenance

Post-run checks again show USB `7f95dee9`, PEDM00/OP4E5D, kona, stock `4.19.325-perf+ #155`, `boot_completed=1`, battery 100%, and no root STOP marker. The runner did not create a STOP marker. There is no STOP original/hash to archive for this successful-capture run; the guard was absent both before and after.

Host-only pre/post snapshots were read through ADB root; no device-side temporary file or partition write was used:

- Pre reserve5: 67,108,864 bytes, SHA-256 `90954642971ca0fe125d9ffe7bc13eedaa555dd19d3cdde07af68d6eab0d2160`.
- Pre `/proc/boot_dmesg`: 2,091,153 bytes, SHA-256 `1569fc68adcfd0fc62df38a8e468abfff2dc8db7e006c402957c0ae6e3423ebd`.
- Post reserve5: 67,108,864 bytes, SHA-256 `5639e5002c0654742baff7135200e487e40e238eacda7ce9f77caa21770d3bc4`.
- Post `/proc/boot_dmesg`: 805,204 bytes, SHA-256 `ef3f37d9a4fb16bccba6e1a8df0e205e4986549afb870020647d4d0b57ba3994`.

The reserve5 parser validated full geometry and all slot headers using the saved same-identity sidecars. Only slots 7 and 0 changed: they advanced to bootcounts 1495 and 1496, both stock 4.19. Slot 0/1496 matches the post `/proc/boot_dmesg` writer extent `[0x491000, 0x492000)`. No 5.15 reserve5 record was recovered. Full parser output is in `reserve5-pre-post-analysis/report.md` and its manifest.

## Gate and next minimum step

The second arm is blocked solely by the explicit provider requirement that target ADC5 bind and expose channel attributes (alongside the already-satisfied RTC/alarmtimer and baseline checks). Do not run the SMB5 consumer image on this evidence. The next minimal step is an offline audit of the PM8150B ADC5 node's channel definitions against the matching ADC5 driver/source and known-good donor DT, focused on the invalid `board_id` channel value 18. Only after a narrowly corrected/rebuilt provider-only candidate shows the intended ADC5 provider and channel attributes in runtime should a new reviewed device run be considered. No source or candidate was changed in this run.
