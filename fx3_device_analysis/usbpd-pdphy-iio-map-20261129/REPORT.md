# USBPD/PDPHY IIO map repair candidate

## Result

The static gap is repairable using the existing 5.15 IIO consumer/provider binding. I mapped all 14 `usbpd_iio_channel_map` names to existing SMB5 `smb5_chans_pmic` properties with matching read/write behavior and units, then built an independent candidate using only standard DT properties. There was no need to patch a driver, register a legacy IIO map, or add a module.

| Artifact | SHA-256 |
|---|---|
| Previous USBPD/PDPHY candidate image | `4fb4d67b9aecc5a74bceae53252981402fd1676d256c8ec7a32e0d3c4acfa29e` |
| New independent boot image | `e9b38e6b29bf00fc8d4b7e467c9ad8668dc9faaa25a5444a837efe460917fe4a` |
| New candidate base DTB | `fbbc3359587697fd572097014290f5f5a0efc0f30e8c3fd0902de136cc332aca` |
| Effective base + stock DTBO entry 0 DTB | `28386b83550287c64ee767cb8494d150f68e2e60864f4bda477aab32f8586c93` |
| CPIO, unchanged from previous candidate | `6eff2406ced29781da105b659bae60b5134a2d1e78ce5525e6da2ea0aaa9137c` |

## What was verified

- The actual packaged `usbpd.ko` ELF has all 14 required names and imports the channel-get, processed-read and raw-write calls. The actual SMB5 ELF contains all 14 corresponding provider labels.
- Every name maps to a current SMB5 `PSY_IIO_*` property ID, SMB5 channel type, read/write handler and unit. The specifier is the SMB5 driver's channel ID; it is not an ADC5 physical input number.
- SMB5's existing base phandle `0x6e4` was reused. The DT patch adds `#io-channel-cells = <1>` and the PDPHY named channels. The stock overlay's effective SMB5 phandle is `0x7ab`, so the channel specifiers use that effective value. Both the base DTB roundtrip and merged effective-tree roundtrip preserve all 14 ordered names and pairs; phandles are unique.
- The PDPHY node and its parent chain have no `io-channel-ranges`. The only such properties in the effective tree are on separate VADC nodes. The 31 packaged module ELFs have zero imports of `iio_map_array_register` and `iio_map_array_unregister`; SMB5 itself has no alternate legacy map.
- 31 packaged modules passed the pinned kernel/peer ABI audit: 1,448 imported symbols, zero CRC mismatches and zero untracked imports. Boot-v2 header/payload/cmdline readback passed.
- CPIO, module set, init, frozen kernel Image, cmdline, original PDC and existing diagnostic gates are unchanged from the old candidate. Only the base DTB changed. No EUD/SCM, SSPHY, DWC3, or extra modules were added. The stock DTBO artifact was read and merged offline but not modified.

## Device and overlay boundary

No ADB, fastboot, ARTEMIS, device preparation, boot or flash command was run. The new image is untested. The frozen stock DTBO evidence identifies entry 0 and records a single-entry DTBO image; the cmdline bytes themselves do not include a literal `androidboot.dtbo_idx=0`, so the actual bootloader-applied FDT is not established here. No claim is made about runtime IIO lookup, module loading, probe/bind, IRQ actions, USB-PD negotiation, UDC registration or data transfer.

The prior seven-IRQ action gate and raw first-probe-error review are retained for a later, separately reviewed run. The wrapper was copied and pinned but not executed. The exact offline build and review-only future command are in [`DEVICE_COMMANDS.txt`](DEVICE_COMMANDS.txt).

## Files

- [`DT_RESOURCE_MAP.md`](DT_RESOURCE_MAP.md) and [`source/usbpd-smb5-iio-map.json`](source/usbpd-smb5-iio-map.json): per-channel mapping and machine-readable details.
- [`SOURCE_MODULE_AUDIT.md`](SOURCE_MODULE_AUDIT.md), [`candidate/source-module-map-audit.json`](candidate/source-module-map-audit.json), and [`source/module-abi-audit.json`](source/module-abi-audit.json): ELF, map registration and ABI evidence.
- [`candidate/bootv2-readback.json`](candidate/bootv2-readback.json), [`candidate/cpio-entry-diff.json`](candidate/cpio-entry-diff.json), and [`candidate/dtbo-iio-readback.json`](candidate/dtbo-iio-readback.json): package readback and diffs.
- [`REVIEW_BEFORE_BOOT.md`](REVIEW_BEFORE_BOOT.md): later runtime evidence gates and current limits.
- [`candidate/usb-cascade-repair.img`](candidate/usb-cascade-repair.img): independent candidate image.

