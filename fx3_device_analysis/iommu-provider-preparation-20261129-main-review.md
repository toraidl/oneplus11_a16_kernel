# Main review: IOMMU provider preparation

2026-11-29. Host-only; no device command, new build or load authorized.

All 17 input and 35 output manifest entries match current files. The DT draft is scoped: per-TBU widths from the local Kona reference (USB's anoc_1 is 36), a dma provider referencing the existing CMA, and the associated 14 IIO phandle rewrites. It starts from the older 3ff6 register-table lineage: it must remain a transform to apply to a future accepted baseline, not replace the newer SS PHY repair tree.

The new evidence is useful: independent checks of the delivered matrix show 181/183 matching arm_smmu/qcom_iommu_util member rows respectively, no scored member_absent, and matching previously missing device tail/PM/IOMMU/pgtable offsets. Peer qcom_io_pgtable_info members shown in the delivery also agree. These observations are narrower than blanket ABI completion.

The extractor needs a bounded independent correction before accepting its full PASS summary:

- Its BTF enum header parser misses size when encoding appears between name and size; io_pgtable_fmt is recorded as size zero against DWARF size four. This is a parser artifact, not proof of an enum ABI mismatch.
- Summary counts only member MISMATCH, leaving size/enum/missing checks implicit. A zero count alone is insufficient.
- Duplicate-definition conflict comparison includes representation details (DIE offsets/type IDs/depth). Large conflict counts may be false positives, but only the first definition is retained, so the current output cannot resolve this by itself.
- Direct-member normalization uses a fixed depth; the nested pgtable evidence must be evaluated separately.

A separate Devin task is reviewing these specific issues using bounded core BTF/module extraction, without repeating the huge core DWARF pass. No new broad hardware audit is requested. Independently, power/domain ownership and SMMU reset effects remain unverified; even a corrected static ABI PASS will not authorize consumer DMA or loading SMMU.
