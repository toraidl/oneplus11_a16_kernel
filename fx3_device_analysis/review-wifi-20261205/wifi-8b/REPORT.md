# WiFi-8b CNSS2 RC0 enumeration bundle

**Status: source recovery, offline CNSS2 build, module bundle, DT overlay, and
static validation complete.** The bundle is ready for integration into the
combined package. No device access, flash, partition write, reboot, module
load/unload, or service/settings change was performed. No boot image was built.

## Deliverables

- Rebuilt `wifi-modules/60-cnss2.ko`: SHA-256
  `cd158ade4ade4cb49804722d638e5adf8d2a814d744a56fdaf0f91e060ad7323`.
- WiFi-8 host module, the eight unchanged WiFi package modules (seven helpers
  plus qcacld), in the numeric load order recorded in
  `wifi-modules/LOAD-ORDER.txt`.
- WiFi-8 integrated DT overlay `dt/wifi8-integrated.dtbo`: SHA-256
  `1b1ac00e55b58b6df042ec6954ee6c62482eb482b4200fe5f49d6d71c5ea7db5`.
- Source recovery details and compatibility evidence: `SOURCE-PROVENANCE.md`.
- Focused source patch and recovered source copies: `source/`.
- Static validation result: `validation.json`; validator: `scripts/validate-wifi8b.py`.
- One-run host, RC0, endpoint, firmware, and WLAN gates:
  `RUNTIME-CHECKLIST.md`.

## CNSS2 change and ABI result

The source shim preserves the existing PCI-domain-0 bus-present rescan branch.
For an absent bus it calls the typed host `msm_pcie_enumerate(0)` export only
for QCA6390 RC0, logs before and after, and returns the host result through the
existing error path, including `-EPROBE_DEFER`. It does not rescan a bus newly
created by the host call. No broad PCI adapter or unrelated API was added.

The built module has vermagic
`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`,
`module_layout` CRC `0x0222dd63`, and 323 imports. All 322 import/CRC pairs from
WiFi-7 are unchanged; the only new import is `msm_pcie_enumerate` with CRC
`0x83a5a53a`. All 66 exports and CRCs match WiFi-7. The exact helper and
`qca_cld3_wlan.ko` files remain byte-identical to WiFi-7. Validation found no
unresolved imports, CRC mismatches, or duplicate exports.

## Integration boundary

The WiFi-8b bundle contains WiFi modules and the integrated WiFi DT overlay. It
does not contain or replace audio providers. Keep the inherited TFA
`284c4b44`, machine, audio-extend, and Q6 modules from the combined package.

Static checks do not prove the host probe, RC0 enumeration, QCA endpoint
binding, firmware load, or WLAN operation. No runtime claim is made. On the
single reviewed run, require host probe success, the RC0 handoff return code,
`17cb:1101` under `/sys/bus/pci/devices`, `qca_cld3_wlan` insertion `rc=0`,
`wlan0`, a fresh scan, association, and DHCP evidence. Treat `aux_ucode.elf`
as a separate firmware gate, as recorded in the checklist.
