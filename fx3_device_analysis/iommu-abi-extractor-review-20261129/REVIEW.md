# IOMMU ABI extractor independent review — 2026-11-29

Offline host-only review confined to `fx3_device_analysis/iommu-abi-extractor-review-20261129/`.  No device/ADB/fastboot/ARTEMIS, no build, no boot packaging, no shared source/Kbuild/PROGRESS/candidate modification.  The original preparation directory was read-only input.

## Bottom line

1. 原报告的 **181/183 module field `match` 数字可复现**，且独立复核仍为 **0 size/member/enum layout mismatch**；但原工具 summary 只统计 `member_mismatches`，所以“`mismatch_count=0`”本身不足以证明闭环。
2.  corrected/bounded 复核后，**先前 narrowed static ABI field-layout 缺口可接受**：exact frozen-core `common/vmlinux` BTF 为 canonical，`arm_smmu.ko`/`qcom_iommu_util.ko` 的独立 DWARF 结果与其一致；vendor-private peer layouts 也首次做了真实 pairwise/normalized comparison。
3. **唯一仍未独立闭环的原始证据项**是 exact core **DWARF duplicate alternate definitions**：原 JSON 只保留首条与 conflict count，alternate rows 已丢失；本次按要求未重跑 64M 行 core DWARF。它不影响以 exact core BTF 为 canonical 的上述结论，但不能声称“所有 core DWARF duplicate definitions 已归一化验证”。
4. 本复核只覆盖静态 ABI/layout 证据；不作任何 device readiness、loadability、电源/SCM/固件上下文或真实 DMA 结论。

## Inputs and exact identities

| input | sha256 |
|---|---|
| `oneplus11_a16/kernel_platform/common/vmlinux` | `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0` |
| `out/kona-thinlto/dist/arm_smmu.ko` | `a61f1a041151ad05dffff6bc6c98c4826de280d60b19a6f7973ba2ce43113b32` |
| `out/kona-thinlto/dist/qcom_iommu_util.ko` | `8238c1a78cfd24cc6c74748b44e730cfc89d22c36722275f5c51cea9193dc37c` |
| original `abi-field-matrix.json` copy | `f559cce95f30b82b3dabc48544a6353c75a43855ee2ae593a357a8816c890362` |
| original nested evidence copy | `ba06cc84a96d39b07c9439ceec5c6dca7d402ffe3230089ae2dd914e1b55da12` |

`dist/vmlinux` sha256 is `30ad5818d08f4f78e83c31b80ff56edd7740c1add33afe7d55b5438c8c207438`.  It is **not** frozen-core canonical evidence.  It is only the mechanically required split-BTF base for these module files: using exact `common/vmlinux` as module split base fails with rc 234 (`invalid referenced type ID 135775`), while `dist/vmlinux` decodes successfully.  Canonical core comparisons below always use exact `common/vmlinux` BTF.

## Finding 1 — BTF enum size and insufficient summary: confirmed, corrected

Original `extract_abi.py` expected `size=` immediately after the quoted BTF type name.  Actual core output is:

```text
[25362] ENUM 'io_pgtable_fmt' encoding=UNSIGNED size=4 vlen=9
```

Because `encoding=UNSIGNED` intervenes, the old regex parsed canonical size as **0**.  The corrected parser reads key/value fields order-independently and gets **size=4, encoding=UNSIGNED, vlen=9** (`fixtures/btf-header-fixture.json`).

Corrected evidence:

- exact core BTF `io_pgtable_fmt`: size **4**, 9 values;
- original first core DWARF row, `arm_smmu` DWARF, `qcom_iommu_util` DWARF: size **4**, same 9 values;
- no enum value mismatch.

The original summary counted only member-offset `MISMATCH`; it did not score size equality, enum equality, `member_absent`, or type absence/boundary class.  Thus the original wording overstated what `0` meant.  After correction, however, the actual narrowed comparisons still pass.

## Finding 2 — duplicate conflict counts were representation-sensitive: confirmed and normalized

The original duplicate signatures included representation metadata: BTF `type_id`, DWARF `die_offset`, depth and similar row metadata.  Normalized comparison here ignores those representation fields and retains only type size, member names, absolute bit offsets, bitfield widths, and enum values.

Independent results:

| evidence | original representation-sensitive conflicts | normalized result |
|---|---:|---|
| exact core BTF `device` | 1 conflict / 2 defs | 1 unique layout |
| exact core BTF `dev_pm_info` | 1 conflict / 2 defs | 1 unique layout |
| `arm_smmu` DWARF `device` | 5 conflicts / 6 defs | 1 unique layout |
| `arm_smmu` DWARF `io_pgtable_cfg` | 4 conflicts / 5 defs | 1 unique layout |
| `qcom_iommu_util` DWARF `device` | 4 conflicts / 5 defs | 1 unique layout |
| `qcom_iommu_util` DWARF `io_pgtable_cfg` | 3 conflicts / 4 defs | 1 unique layout |
| vendor-private module types | original counts varied | all complete duplicates normalize to 1 unique layout in both modules |

Therefore the module “4–5 conflicts” were metadata artifacts, not actual ABI layout divergence.  This is now evidence-backed rather than ignored.

**Unverified boundary:** exact core DWARF had e.g. `device` 1515 representation-sensitive conflicts, but the original JSON discarded all alternate definitions.  They cannot be reconstructed post hoc.  Minimal follow-up, deliberately **not run here**, is one bounded streaming scan:

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/iommu-abi-extractor-review-20261129
python3 tools/core_dwarf_duplicate_scan.py \
  /home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/vmlinux \
  /home/bruce/kernel_build/fx3_device_analysis/iommu-abi-extractor-review-20261129/out/common-dwarf-duplicate-scan.json
```

This is expected to be a single ~64.5M-line `readelf` stream, not a repeated per-field scan.

## Finding 3 — hard-coded DWARF depth and nested TCR evidence

`canonical_member_view()` hard-coded direct-member depth as `2`; the correct rule is `target_depth + 1`.  This is a real tool correctness bug.  In the retained original dataset every target type DIE happened to be depth 1, so `depth==2` was numerically equivalent here; no current field result changes.

The independent parser uses real parent/child depth.  Nested `io_pgtable_cfg` evidence is usable after correcting path-relative interpretation:

- exact core BTF rows: **31**; independent `arm_smmu` DWARF rows: **31**; independent `qcom_iommu_util` DWARF rows: **31**;
- all duplicate nested definitions are one unique signature (`arm_smmu` 5 defs, `qcom_iommu_util` 4 defs);
- primary AArch64 S1 rows match across all three sources:
  - `arm_lpae_s1_cfg.ttbr` byte **48**;
  - `arm_lpae_s1_cfg.tcr` byte **56**;
  - `arm_lpae_s1_cfg.mair` byte **64**;
  - TCR bit ranges absolute in `io_pgtable_cfg`: `ips` 448..450, `tg` 451..452, `sh` 453..454, `orgn` 455..456, `irgn` 457..458, `tsz` 459..464.

Caveat: the original nested file's raw row field name `bit_offset_absolute` is container-relative for nested bitfields; its top-level `absolute_primary_offsets` values are the correct interpretation.  The new fixture stores canonical absolute bits explicitly.

## Finding 4 — opaque and vendor-private boundaries now really compared

### `iommu_group`

Independent small-module DWARF shows:

- `arm_smmu`: 0 complete definitions, 6 incomplete/declaration rows;
- `qcom_iommu_util`: 0 complete definitions, 5 incomplete/declaration rows.

`arm_smmu` undefined symbols include `iommu_group_get`, `iommu_group_get_iommudata`, and `iommu_group_set_iommudata` (`fixtures/iommu-group-symbol-hits.json`).  Thus treating `struct iommu_group` as opaque is evidence-backed; there is no module peer layout to compare and this absence is acceptable, not a hidden mismatch.

### vendor-private qcom types

For each of `qcom_io_pgtable_info`, `qcom_iommu_flush_ops`, `qcom_iommu_pgtable_log_ops`, and `qcom_iommu_ops`, all four evidence sources are present and normalize to the same layout signature:

1. `arm_smmu` independent DWARF;
2. `qcom_iommu_util` independent DWARF;
3. `arm_smmu` split BTF decoded with the correct module base;
4. `qcom_iommu_util` split BTF decoded with the correct module base.

Key peer layout: `qcom_io_pgtable_info` size **128**, members `cfg` bit 0, `iommu_tlb_ops` 704, `pgtable_log_ops` 768, `vmid` 832, `iova_base` 896, `iova_end` 960.  This closes the prior “prose says peer boundary” weakness for the narrowed private types.

### `io_pgtable_init_fns` absence in `arm_smmu`

This is boundary-consistent, not a member-layout gap: `arm_smmu` imports `qcom_alloc_io_pgtable_ops`/`qcom_free_io_pgtable_ops`; `qcom_iommu_util` exports those wrappers and imports core `alloc_io_pgtable_ops`/`free_io_pgtable_ops` (`fixtures/io-pgtable-allocator-symbol-hits.json`).  `io_pgtable_init_fns` is present in `qcom_iommu_util` and matches exact core.

## Corrected static ABI result

Canonical: exact `common/vmlinux` BTF.  Small-module DWARF was independently streamed once each (`arm_smmu` 232,581 lines; `qcom_iommu_util` 220,542 lines).  No core DWARF rerun.

| comparison | result |
|---|---|
| `arm_smmu` vs exact core BTF | 19/21 core target types present and matching; 181/181 comparable narrowed fields match; 0 member mismatch, 0 member absent, 0 size mismatch, 0 enum mismatch; absent types are `iommu_group` and `io_pgtable_init_fns` boundary absences |
| `qcom_iommu_util` vs exact core BTF | 20/21 core target types present and matching; 183/183 comparable narrowed fields match; 0 member mismatch, 0 member absent, 0 size mismatch, 0 enum mismatch; absent type is opaque `iommu_group` |
| original first core DWARF row vs exact core BTF | 21/21, 195/195 comparable fields match; alternate duplicate rows unavailable as noted |
| dist BTF auxiliary vs exact core BTF | 21/21, 195/195 comparable fields match; auxiliary only, not canonical |
| nested `io_pgtable_cfg` primary rows | exact core BTF == both module DWARF independent extractions |
| vendor-private peer types | 4/4 evidence sources equal for each of the four peer types |

Representative exact-core sizes now scored explicitly: `device` 912, `dev_pm_info` 344, `dev_iommu` 88, `iommu_fwspec` 24, `iommu_ops` 336, `dma_map_ops` 216, `io_pgtable_cfg` 88, `io_pgtable` 152, `io_pgtable_ops` 48, `io_pgtable_init_fns` 16, `iommu_group` 304, `of_phandle_args` 80, `platform_device` 1008, `io_pgtable_fmt` enum size 4.

## Accepted gaps vs still unresolved

Accepted within the narrowed static field-layout scope:

- core/public struct and enum layout for the extracted target set;
- nested `io_pgtable_cfg`/TCR layout;
- vendor-private qcom peer layouts listed above;
- opaque `iommu_group` boundary;
- `io_pgtable_init_fns` absence in `arm_smmu` as allocator-boundary absence.

Still unresolved or out of scope:

- exact core DWARF duplicate alternate definitions cannot be verified from the original JSON; use the one-pass helper above if that specific evidence is ever required;
- the normalized comparison is intentionally layout-only; it ignores type-identity/prototype details such as function-pointer signature graphs.  No mismatch is claimed, but full prototype ABI closure was not in the reviewed deliverable's field-matrix scope;
- all runtime/hardware items remain unassessed: power/GDSC/clock ownership, firmware context ownership, bootloader SMMU state, real translated DMA, and any load/probe safety.

## Generated artifacts and verification

Commands run inside this review directory:

```bash
python3 tools/abi_review_audit.py
python3 tools/test_abi_review.py
```

Invariant test result: `abi review evidence invariants: PASS`.

Primary artifacts:

| artifact | sha256 |
|---|---|
| `evidence/normalized-abi-comparison.json` | `3b1d5372febe88310e9d8ebc4ee391791c747a7779e791275afba86d55218f06` |
| `fixtures/btf-header-fixture.json` | `7e593f4185d2b041fcb60d3051aacbf7f006523300647aa86f06cfbaf0749102` |
| `fixtures/common-vmlinux-btf-target-layouts.json` | `1d9f65466de63618b06c17cefa0678eaebce4b32192a08d9acaafd0c6e60afc3` |
| `fixtures/module-dwarf-normalized-layouts.json` | `577744a121429522e4f3c142598ee9ca90127c64dc2ac693fa92afad34d9529f` |
| `fixtures/nested-io-pgtable-cfg-comparison.json` | `4b8cf4601246a215f03bb373134f342b095fbbf1bf0627a0e1b5023f8d93a7a9` |
| `tools/abi_review_audit.py` | `86b7b6b87a36f2a541dcc841a62875cca525731d30711ce18aece2bf783da93c` |
| `tools/extract_abi_fixed.py` | `24b62c4ae92e38e06649a86586a3114f78a1cbd17019a43982c12f81a3d520dc` |
| `tools/core_dwarf_duplicate_scan.py` | `fa8b361b1c07e1746a9a347b472fb8a6d6409000db431212fc4466658917bfe3` |
| `tools/test_abi_review.py` | `18f0c3ae322302ee84a36b8dcdeeda7dac9328978a29969cdcd79208389a28af` |
