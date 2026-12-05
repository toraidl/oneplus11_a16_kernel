# Integrated PEDM00 5.15 image

## Build result

- Candidate: `boot-integrated-pedm00-5.15.img`
- SHA-256: `96de6464ecbabfb46c6778884e55adbfb34f8e13c63bc4284f4b6d7595a92c1a`
- Size: 99,758,080 bytes; cap 100,663,296 bytes; headroom 905,216 bytes.
- Kernel Image `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5` and KGSL module `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b` are byte-identical to the pinned KSU+KGSL cohort.
- Packed raw DTB SHA-256: recorded in `manifest.json`. Bootconfig footer and the inherited audio firmware search path, including `/odm/firmware`, are preserved.
- Ramdisk section: 57,148,756 bytes, SHA-256
  `d800790962f981f702351ef11e29be8003549dda124484fa683616f41569cc51`;
  uncompressed CPIO: 212,412,972 bytes; gzip member: 57,148,599 bytes; CPIO
  alignment pad: 1 byte. The preserved 156-byte bootconfig footer SHA-256 is
  `93d7907f56135fe2f1dd3420a52b3bb32b9a336d6b4ae3213bf34004597d712d`.
- CPIO: 164 records including `TRAILER!!!`; 132 embedded `.ko` records and 129 first-stage load entries. See `CPIO-DELTA.md` for every changed path.

This is one offline candidate only. It has not been booted. No device write,
flash, reboot, module operation or service action was performed.

## Components and decisions

- Audio, TFA firmware, and haptics inherit from the pinned 758be13e image.
  The TFA module is `284c4b44831f04fb503818237649774b4903a90a411b2ab2f637e0ee585b8739`; embedded `tfa98xx.cnt` is
  `3fef1668c1c2e4f8b4b7068379c4395a64a4c43c5360ef2ba884dc66d9abc349`.
  AW modules retain hashes `b7dca689…` and `155c9111…`.
- Charging uses the newer charging-neon4-KSU handoff: gauge module
  `7d0f432ef19d1ee1e371b310f1231420902a1a8ab2935fda20375c218364f10a`,
  SMB5 fallback `6ad0610185fc3608f72d973cbbec5dbbca5fed8c54bbc4c029dca9cb89ed0f74`,
  and that candidate’s `init` and `fx3-stage4-probe`. The gauge logs registration,
  bus-agnostic client/match state and bounded `device_attach` results. This
  follows the later charging-owner handoff, which superseded the earlier
  no-scan gauge instruction. It preserves the read-only/no-fake-capacity
  contract. The full active-cohort ABI gate was rerun on the integrated image.
- `oplus_hans.ko` SHA-256
  `a9c1b070f86466c7f3f0e8e75c6e28ddd81d065b5d2b5d8b56318971b166684d` is
  added after the existing module rows. Runtime HANS/daemon health remains an
  open gate.
- Raw DTB starts from `891934a4…`; only the `dmas` and `dma-names` properties
  at `i2c@888000` were newly removed. The inherited `i2c@884000` and
  `i2c@a8c000` deletions remain. `DT-RAW.diff` and `DT-EFFECTIVE.diff` compare
  the full final allowlist against the pinned KSU base and its stock `dtbo.0`
  effective tree: exactly six property deletions, no additions or replacements.
- WiFi-8 is omitted as a complete cohort. Its owner validation passes ABI
  checks for its own 125 active ramdisk modules plus ten late modules, but its
  boot image replaces the pinned TFA/audio providers: TFA
  `284c4b44 → cd9b0bce`, machine `0b9bb2cd → 574b568e`, audio-extend
  `733ffa1c → cce14c32`, and Q6 `944fb06f → 90ee2233`. That does not prove
  compatibility with this image’s retained audio cohort. CNSS2 also has no
  `msm_pcie_enumerate` import, so enumeration remains open. Separately, a
  measured retained-audio projection with the ten WiFi modules and directory
  is 104,947,712 bytes, 4,284,416 bytes over the cap. See `WIFI-SIZE-GATE.txt`.
  WiFi host, modules, providers and DT changes are all omitted.
- Camera integration is omitted. The persist script leaves the camera
  provider running and keeps watchdog cancellation. Volume/power-key source,
  DT and ramdisk changes are zero; the physical-input diagnosis remains a
  runtime gate because no physical key event capture is available.

## Offline validation

- Pack readback: PASS; image SHA, kernel, raw DTB, footer, CPIO count/order,
  inherited records and component hashes all match the pinned manifest.
- DT raw/effective allowlist after stock DTBO: PASS.
- Active first-stage module cohort: PASS, 129/129 modules and 129 load rows.
  No CRC mismatch, unresolved symbol, duplicate owner, built-in collision,
  vermagic/`this_module` mismatch, dependency/load-order error or unknown
  module option. Gauge ELF data relocations target the `fx3_bms_probe` CFI
  jump-table entry; OF and I2C match tables are present. See `module-abi.log`
  and `gauge-elf-audit.txt`.
- The all-record audit also sees 20 diagnostics from three inherited files
  outside `modules.load`: `i2c-qcom-geni.ko` and two `fx3_override` modules.
  Baseline and integrated diagnostic lines are identical. Those files remain
  byte-carried in the image but outside the active load cohort. See
  `module-abi-comparison.md`.
- Size cap: PASS for this WiFi-omitted image; WiFi composite projection fails
  by 4,284,416 bytes while preserving the approved audio cohort.

## Device evidence and remaining limits

Read-only identity access through `192.168.144.228:5555` first exposed only
`emulator-5554` in the nested list, so that endpoint was not used as the
target. A direct wireless retry at `192.168.144.247:5555` reached the intended
PEDM00/OP4E5D on build `C.3601857-f47121-f4775e`, boot ID
`c294170a-53d0-404d-98ca-8e9d06e50799`. The data-side `capture.sh`,
`fx3-heartbeat.sh`, and `heartbeat.log` are present, and `capture.sh:134`
contains the requested heartbeat launch line. This was read-only; the
integrated image was not booted. See `DEVICE-READONLY.md`.

The archived heartbeat for boot
`06568873-cab4-4a2f-bbb9-2c9637c8505a` showed screen sleep at uptime 716.70 s,
then 319 seconds of a dark backlight with continuous uptime and
`susp_ok=0 susp_fail=0`; logcat showed no later WAKE transition. This was a
screen sleep without a framework wake transition, not a kernel suspend hang.
It does not prove that the physical power key generated no input event. The
integrated runtime checklist captures physical power and volume events before
assigning cause.

The data-side heartbeat launch is not replaced by this image’s loader, and
`fx3-persist.sh` does not remove or truncate `fx3mon` or `heartbeat.log`. The
heartbeat script is not embedded because the existing launch path is present;
a second launcher could create duplicate heartbeat writers. Confirm its
10-second cadence before any sleep test.

Only the coordinator runs the single authorized temporary boot after
reviewing the image, current STOP state, runtime checklist and recovery path.
