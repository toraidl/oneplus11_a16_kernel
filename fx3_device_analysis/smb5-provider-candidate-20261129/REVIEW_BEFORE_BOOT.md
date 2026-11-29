# REVIEW BEFORE BOOT — DIAGNOSTIC ONLY

> **DIAGNOSTIC_ONLY. NOT A PRODUCTION FIX. NOT DEVICE TESTED. DO NOT BOOT BEFORE MAIN-THREAD REVIEW.**
>
> This candidate deliberately retains the v30h A TLMM diagnostic behavior: actual direction reads for offsets 0–22 and forced-input returns for 23–45. The forced-input path changes gpiolib's cached direction semantics. It does not prove original TLMM behavior, complete GPIO correctness, or USB/UDC operation.

## Candidate intent

This is an isolated follow-up branch to check whether the missing RTC and ADC5 suppliers allow the generic PM8150B SMB5 node to probe. It reuses the exact v30h `arm-a-read-0-22` Image, DTB, cmdline, helper-original PDC module, diagnostic pinctrl modules, base diagnostic modules, and `rkernel`/`rinitrd` reader. Only the init source/binary is changed and four provider modules plus `modules/modules.dep` are added to its CPIO.

No TLMM source/module/parameters, Image, DTB, PDC, or cmdline change was made. No `fw_devlink` change, writer, UFS module, USB-PD/PDPHY, PHY, redriver, EUD, or DWC3 is present. The candidate stops at SMB5 supplier/probe evidence and is not an end-to-end USB test.

The prior independent TLMM review found no tool defect established, but noted that force-input changes cached semantics and read/skip paths can change logging/tracepoint behavior. The GPIO28 result and v30n no-capture pair still have no captured fault site or root cause. Further GPIO sweeps and repeated fork/kexec/panic attempts are stopped. This branch preserves that uncertainty; it does not wait for or repair TLMM.

## Added providers and runtime collection

The init load order is: existing PMIC parent; `rtc-pm8xxx.ko`; `qcom-vadc-common.ko`; `qcom-spmi-adc5.ko`; the unchanged v30h providers and TLMM/Kona; then `qpnp-smb5-main.ko`. Each load logs its own `rc`. SMB5 is loaded once after a bounded wait of at most 12 seconds for an alarmtimer RTC selection and a bound ADC5 IIO provider. Afterward, the existing 15-second settle precedes the final diagnostic and kexec to the unchanged reader.

The bounded read-only report records:

- RTC class `rtc0` name, compatible, driver-link presence, modalias, and wakeup state, plus whether an `alarmtimer.N` platform child has a bound driver. An `rtc0` node alone is not treated as alarmtimer selection.
- ADC5 IIO device name, parent `qcom,spmi-adc5` compatible, driver binding, runtime SMB5 `io-channel-names`, and provider IIO channel attribute names. It lists attributes without reading channel values.
- SMB5 compatible, modalias, driver registration versus device binding, and `uevent` through the inherited v30h live diagnostic.
- Per-module load rc, `devices_deferred`, and the complete captured probe log for messages such as `QPNP SMB5 probed successfully` or the first provider/probe error.

Static DT/source evidence and the provider chain are documented in [DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md); snapshots are under `source/`.

## Offline package evidence

- The packed CPIO contains 39 entries versus 34 in the v30h A baseline: only `init` changed; added files are `modules/modules.dep`, `rtc-pm8xxx.ko`, `qcom-vadc-common.ko`, `qcom-spmi-adc5.ko`, and the PM8150B-compatible-patched `qpnp-smb5-main.ko`. Every other entry payload is byte-identical, including `qcom-pdc.ko`, the TLMM modules, `rkernel`, and `rinitrd`. See `candidate/arm-a-smb5-provider/cpio-entry-diff.txt` for per-entry old/new hashes.
- All 28 packaged modules passed the strict actual-CPIO ABI audit: 1,261 imports, kernel-first with peer-only fallback, zero CRC mismatches, zero untracked imports, and `module_layout` in 28/28. Full report: `candidate/arm-a-smb5-provider/module-abi-audit.json`.
- `modules/modules.dep` has 28 rows and resolves all module metadata dependencies, including `qcom-spmi-adc5.ko -> qcom-vadc-common.ko`.
- Boot-v2 header and component readback passed: Image 41,875,968 bytes; ramdisk gzip 32,408,214 bytes; DTB 571,428 bytes; cmdline 344 bytes. `bootv2-readback.json` records the check.
- Image `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`; DTB `7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55`; cmdline `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`; helper-original PDC `a0db04dbdb3a1d894b721f1a156489e08c209908abe971ba648f073ad4e12159`.
- Candidate boot image SHA256: `a77043f27dcce12e936ade05ddc0077b3719b9657aab852c64eda4a68e842d0a`.

The local same-magic/CRC bypass is part of the frozen kernel Image; this task made no such change. The independent import audit still checks all package imports against the pinned kernel/peer symbol data.

## What a future device review must decide

Nothing in this offline build establishes module load success, RTC/ADC binding, SMB5 runtime match/probe success, or a safe boot. Before any later run, review this report and the generated command file; then recheck target identity, stock/boot-complete state, the STOP guard, and the strict runner preflight. Do not infer success from `finit_module rc=0` or driver registration alone.

If a later authorized capture is made, review separately: RTC driver plus alarmtimer child; ADC5 driver and channel attributes; SMB5 runtime compatible/modalias/device-driver link; explicit SMB5 success or first probe error; full deferred suppliers; FFS validity and safe stock recovery. A successful SMB5 probe would still not prove PDPHY, UDC, or gadget operation. No test was run here.

Build command: [BUILD_COMMAND.txt](BUILD_COMMAND.txt). The device command in [device-test-command.txt](device-test-command.txt) is for review only and was not executed.
