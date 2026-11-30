# Vendor ABI line — summary from the extracted matrix

Input: `android-firststage-inputs-20261130/vendor/lib/modules` (45 files,
41 `.ko` + modules.alias/dep/load/softdep). Extraction and matrix:
`module-matrix.tsv`, `vendor-modules-extracted.json`; raw per-module
`modversions`/`nm` dumps are under `raw/` (local-only).

## Key result

All 41 stock vendor `.ko` were built for:

```
vermagic       4.19.157-perf+ SMP preempt mod_unload modversions aarch64
module_layout  0xd17e7f2f
```

The target is:

```
vermagic       5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64
module_layout  0x0222dd63
```

Every one of the 41 is therefore `NOT_LOADABLE_VERMAGIC_MISMATCH`. The
matrix also records 638 matching imports, 1688 kernel CRC mismatches, 89
missing-with-vendor-match and 649 missing-everywhere imports; these are
secondary to the vermagic/layout mismatch and do not change the verdict.

## First-stage relevance

`required_for_firststage_boot` is `NO` for all 41 modules. Their criticality
is late userspace:

- 31 audio/multimedia (P3)
- 2 WLAN/connectivity (P2)
- 2 modem/network (P2)
- 4 diagnostics/broadcast/camera/display optional (P4)

There is no UFS module in the stock vendor set: stock UFS is built-in
(`CONFIG_SCSI_UFS_QCOM=y`). The UFS modules used by 5.15 come from the kernel
build, not from `/vendor/lib/modules`.

## Consequence

- The stock vendor module set is not a first-stage blocker by itself.
- If the Android 17 userspace is kept, the audio/WLAN/rmnet modules must be
  rebuilt against the 5.15 kernel/Module.symvers and signed consistently;
  copying the 4.19 `.ko` files or stripping vermagic is not a valid fix.
- ABI work should wait for the UFS/first-stage path to reach second-stage;
  it does not change the UFS P0s.

## Evidence

- `module-matrix.tsv`: per-module vermagic/layout/imports/verdict.
- `vendor-modules-extracted.json`: structured extraction with source hashes.
- `extraction-summary.json`: totals and artifact hashes.
- `../../android-firststage-audit-20261130/SUMMARY.md`: cross-line synthesis.

The matrix is SWE-2.1 output; this prose summary is a main-thread condensation,
not an independent re-extraction.
