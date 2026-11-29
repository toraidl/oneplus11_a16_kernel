# Review before any device run

This directory is an offline static repair candidate. No ADB, fastboot, ARTEMIS, device selection/preparation, boot, or flash command was run. The independent wrapper is present but was not executed.

## Candidate delta

- Previous retained image: `4fb4d67b9aecc5a74bceae53252981402fd1676d256c8ec7a32e0d3c4acfa29e`.
- New image: `e9b38e6b29bf00fc8d4b7e467c9ad8668dc9faaa25a5444a837efe460917fe4a`.
- CPIO is byte-identical to the old 31-module candidate (`6eff2406ced29781da105b659bae60b5134a2d1e78ce5525e6da2ea0aaa9137c`); module count, `init`, and all 31 module files are unchanged. There are no added modules or init diagnostic changes.
- The only packed boot-v2 component changed is `dtb-v3e.dtb` (`fbbc3359…32aca`). The frozen kernel Image (`0ff4cfba…48de0d`), CPIO/gzip, cmdline, original PDC, standard 173 TLMM mask/direction observer, ADCv3/RTC/alarmtimer, HS PHY and SMB5 inputs remain byte-for-byte from the previous candidate.
- No EUD/SCM node, SSPHY, DWC3, extra module, driver workaround, or swallowed-IRQ source change was added.

## Static repair

The actual packaged `usbpd.ko` contains all 14 requested channel strings and imports the expected IIO consumer calls. The exact SMB5 provider mapping and each channel's type, access semantics and unit are documented in [`DT_RESOURCE_MAP.md`](DT_RESOURCE_MAP.md) and [`source/usbpd-smb5-iio-map.json`](source/usbpd-smb5-iio-map.json).

The candidate base DTB reuses SMB5 base phandle `0x6e4`, adds `#io-channel-cells = <1>`, and puts the 14 standard `io-channels` / `io-channel-names` properties on PDPHY. During the pinned stock DTBO entry 0 merge, SMB5's effective phandle is `0x7ab`; candidate consumer references resolve to that effective provider. All 14 ordered names/pairs and phandle uniqueness pass after the merge. The DTBO archive and entry are unchanged.

The stock DTBO merge record says entry 0 is the selected entry and the stock DTBO image has only one entry. The frozen image cmdline itself does not contain a literal `androidboot.dtbo_idx=0`; therefore actual bootloader-applied FDT state still needs a runtime readback. No runtime claim is made here.

## Runtime gates retained for later review

The copied wrapper uses a unique tag, pins the new image hash, preserves the `STOP_ALL_TESTS` circuit breaker, and retains automatic pre/post reserve5 and `/proc/boot_dmesg` captures plus the strict one-shot FFS runner. It was not called.

If later authorized, separate module-load return codes, driver registration, device binding, IRQ request logs and real IRQ action lines. PDPHY's IRQ helper logs request/lookup errors but returns success, so binding alone is not success. Require all seven exact `/proc/interrupts` actions: `sig-tx`, `sig-rx`, `msg-tx`, `msg-rx`, `msg-tx-failed`, `msg-tx-discarded`, `msg-rx-discarded`, and review the first probe error in the raw post `/proc/boot_dmesg` capture. Do not manually request IRQs.

Even successful channel lookup, PDPHY binding and seven actions would not establish USB-PD negotiation, UDC registration or a USB data path. Those remain untested.

