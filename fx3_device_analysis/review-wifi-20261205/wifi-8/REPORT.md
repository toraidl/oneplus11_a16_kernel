# Find X3 WiFi-8 host probe candidate

## Status

Offline build, package, DT, and module-order validation completed. This is a
host probe candidate for integration into the coordinator's combined KSU+KGSL,
charging, audio, vibration, HANS, WiFi-8, and volume-key test package. The
standalone image here is only a reproducible offline package check; it is not
the next device-test image.

- Offline image: `boot-stage13-wifi-8.img`, 88,682,496 bytes, SHA-256
  `5ca18068f7104af2b81899b1078c5c9f1cd32c843a28183789e16f60b86474fb`.
- Host: `wifi-modules/00-pci-msm-drv.ko`, SHA-256 recorded in `SHA256SUMS`.
  Vermagic matches the pinned 5.15.197 kernel; `module_layout` CRC is
  `0x0222dd63`; `msm_pcie_enumerate` export CRC is `0x83a5a53a`.
- The packed image retains the pinned kernel Image, base footer/bootconfig,
  KSU userspace, KGSL module, provider/audio CPIO cohort, and modules.load/dep.
  The late-load host module remains separate from the ramdisk.
- ABI validation audited the 125 active ramdisk modules followed by the ten
  late-load files in their listed order: zero unresolved imports, CRC
  mismatches, ambiguous resolutions, later-only provider violations, export
  collisions, or duplicate internal module names. Every helper, CNSS2, and
  qcacld module is byte-identical to WiFi-7; only the host module changed.
- Effective-tree verification passed for both the standalone and integrated
  DT inputs. The integrated raw input was exactly
  `891934a4a4a84839a5e0d9efd011654290de606cdc7b864e9c18e6c331fe0ccb`.

## CNSS2 enumeration gate

The Route B staged CNSS source baseline documented in WiFi-2 is absent at
`wifi-2-routeB/build/wlan-src/platform/cnss2/pci.c`; its platform Module.symvers
and build tree are absent as well. I therefore kept the WiFi-7
`60-cnss2.ko` byte-identical (SHA-256
`37fc08c0f7aa4a89b79b730645ba55d77e3cf4a700f1c108f4c4d29bae064c8a`). The
pinned disassembly shows `pci_find_bus(rc_num, 0)` at `0x1ab84`; a null bus
branches over the rescan and continues to PCI driver registration. The binary
has no `msm_pcie_enumerate` import. The host-only probe candidate therefore
leaves PCI enumeration and functional Wi-Fi explicitly **OPEN**. Do not infer
endpoint enumeration from successful host or module binding.

The separately built host exports `msm_pcie_enumerate` with CRC `0x83a5a53a`,
but unchanged CNSS2 does not consume it. All nine existing Wi-Fi helpers and
qcacld are unchanged, so their CNSS exports and import CRCs remain the WiFi-7
cohort. Rebuilding CNSS2 requires recovering the exact Route B source and ABI
inputs and reviewing the narrow RC0 WLAN-power handoff first.

## Integrated DT handoff

Two overlays are delivered:

- `dt/pcie-clocks.dtbo` changes only the `clocks` properties on
  `/soc/qcom,pcie@1c00000` and `/soc/qcom,pcie@1c10000`. This is the host-only
  overlay and is the only DT change in the standalone image.
- `dt/wifi8-integrated.dtbo` applies those same two clock cells and adds the
  boolean `qcom,wlan` property to `/soc/qcom,cnss-qca6390@b0000000`. That
  property is absent from the supplied 891934a4 raw baseline and is required
  by the reviewed WiFi DT cohort.

The current integration sequence is: amp-bus DTB `711e4c2a`, apply the
haptic `i2c@a8c000` DMA-property removal to produce raw DTB `891934a4`, apply
the WiFi-8 integrated overlay, merge the separately reviewed camera DT
changes while preserving this three-property delta, then apply stock `dtbo.0`
for effective-tree validation. The resulting WiFi-8 delta relative to 891934a4
is exactly: two PCIe clock-property replacements and one `qcom,wlan` property
addition. The overlay targets no camera, amp-bus, I2C, audio, or haptic nodes.
If integration starts from a tree that already has `qcom,wlan`, use
`pcie-clocks.dtbo` and retain the existing boolean property.

## Module integration points

Use the ten existing filenames in `wifi-modules/LOAD-ORDER.txt`. Insert
`00-pci-msm-drv.ko` first, before cfg80211 and CNSS helpers. Load CNSS2 after
its unchanged dependencies and before `90-qca_cld3_wlan.ko`. Keep the host
module's 5.15.197 ABI cohort and the pinned kernel's `module_layout` CRC. The
host is one-shot: successful bind attributes are suppressed and the diagnostic
build has no module exit entry, so do not unload/reinsert it during the test.

## Device evidence and limits

No target runtime evidence was collected. The supplied serial `7f95dee9` was
not attached. The reachable ADB endpoint identified itself as a KB2000/OnePlus
8T, and direct wireless ADB at `192.168.144.247:5555` returned “No route to
host”. The exact commands and observations are in
`logs/device-readonly-attempt.txt`. No device state was changed.

The runtime checklist is in `RUNTIME-CHECKLIST.md`. It separates platform
binding from PCI enumeration, endpoint binding, firmware loading, and WLAN
operation. In particular, `aux_ucode.elf` remains a later firmware gate, not a
reason to discard a successful PCI result.
