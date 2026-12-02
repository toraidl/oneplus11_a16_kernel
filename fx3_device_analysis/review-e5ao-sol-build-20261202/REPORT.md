# E5ao offline build and gate

[E5ao-cold-takeover.img](E5ao-cold-takeover.img) is complete. SHA-256 db30d1d4a062bbf9bfd8719fc69343829e977fd9818c7d6a76b148a3ac99a63a. Size 79,908,864 bytes. Boot v2 verification, the four-member E5al comparison, both module-specific ABI checks and all six whole-image ABI gates passed.

| Packed member | SHA-256 |
|---|---|
| msm_drm.ko | 81da45696a1b4265a22fc0e0780c9a46d02787846b56ab9df764ba203bbe2e6c |
| dispcc-sm8250.ko | 3c66d3765fb2dd9ab6e66e827bf31c5cf8fb5e788c6c3d9dc886c9fa0395bb56 |
| fx3-drm-test | ee0c827096bcb60accdfa09a7d54bbf19ba0a6b7ec4b9191191e81f9ebb2550f |
| modules.options with append | d8de2285dd9c883c304846e1251f714bc1f443f94fbd9ac45c8ec1374ef4263f |

[Artifact checksums](SHA256SUMS) · [Boot readback](work/payload-readback.txt) · [Four-member summary](work/member-readback.txt) · [Full newc comparison](work/member-readback.tsv)

## Provenance and build

- Applied the pinned 9487b5ec… DRM patch with zero fuzz to the staged E5t display source and compiled it through the existing vendor Kbuild path. The helper compiled statically for Android AArch64 with -Wall -Wextra -Werror from the exact Ergo source bf5e063a…. It contains the cold inactive route and per-clock rate/count markers. Packed modules.options appends only the prescribed fx3_cold_takeover=1 line. The E5am disable-delay-enable helper was excluded from the packed change. [Input checks](source-verification.txt) · [DRM build](work/build-drm.log) · [Helper build](work/build-helper.log) · [DRM markers](work/msm_drm.markers.txt) · [Helper markers](work/helper.markers.txt)
- Rebuilt the four-branch DISPCC module from identical patched source. The rebuild hashes to e77f6c62… because the output path changes debug data and the repository revision changes the scmversion field. The verified executable/data sections and non-debug relocation contents, symbol names/values, version records and ABI metadata match E5an. Selected the exact 3c66d376… E5an binary for the image, so the expected payload hash is preserved. [Clock build](work/build-clocks.log) · [Binary and metadata comparison](work/dispcc-rebuild-comparison.txt)
- E5al is the actual reference image. The other 90 newc records, including init, module order and dependency records, are byte-identical out of 94 total. Image-r47m e1b813fd… and DTB 8a3ff3f6… read back byte-for-byte. The boot header and cmdline match E5al outside the permitted payload size fields. The prepared vendor config and Module.symvers were copied into staging and matched their inputs after build. [Build input hashes](work/build-inputs.sha256) · [Packaging script](build-clocks-and-pack.sh) · [Packaging run](work/build-and-pack.log)

## ABI verification

Both modules have 960-byte this_module sections and the same name, full module vermagic, load-time dependencies, aliases and softdeps as their E5al counterparts. Their vermagic ABI flag suffix matches the pinned r47m kernel. The vendor module release token differs from the running kernel release, as it does in the E5al baselines. The checks are independent of the FX3 module loader bypass.

The actual packed msm_drm has 592 undefined symbols and 593 CRC records. The actual packed DISPCC has 23 undefined symbols and 24 CRC records. The import sets have no changes versus E5al. The patched DRM's of_node_name_eq already exists in its baseline import table and resolves to checksum 0x34f46cda in the target vmlinux. All expected providers are present in the respective ordered dependency closures. The whole-image gate reviewed 69 modules and 4,773 CRC records. [DRM modinfo](work/msm_drm.modinfo) · [DISPCC modinfo](work/dispcc-sm8250.modinfo) · [Target ABI summary](work/target-abi.txt) · [Per-symbol resolver](work/target-crc-imports.tsv) · [Whole-image gate](work/offline-gate.txt)

## Coordinator handoff

[One-boot plan](TEST-PLAN.md) covers parameter activation, inherited CTL retirement, PLL enable bit clearing, cold panel and DSI sequence, rate/stream/PPS, full-panel A, and delayed ESD. The limits are 34 seconds for candidate capture and 90 seconds from the same start to confirm stock recovery. The per-clock debugfs rates are cached CCF values, so source/link health also needs the operation markers and video. The code and image are offline-validated. The hardware path has not run here. No ADB, fastboot or partition operation was performed.
