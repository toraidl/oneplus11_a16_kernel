# Main review: normalized IOMMU ABI field evidence

2026-11-29. Host-only review, no driver load or device action.

Decision: accept the specified static field-layout scope, replacing the earlier insufficient zero-mismatch summary. Do not expand that result into complete functional ABI, probe readiness or DMA correctness.

All 14 artifact-manifest entries matched, and the read-only evidence invariant script passed when rerun. Reviewed normalized comparisons explicitly check size, enum values, members, missing fields and documented opaque/peer boundaries. They record 181/181 arm_smmu and 183/183 qcom_iommu_util comparable narrowed fields matching exact frozen-core BTF, without a mismatch or missing comparable member. The enum is now correctly four bytes with nine matching values. Four vendor-private peer types have actual normalized cross-module DWARF/split-BTF comparisons. Nested primary TCR offsets are separately represented.

Module duplicate conflict counts were representation artifacts according to independent re-extraction. Alternate exact-core DWARF duplicate records remain unavailable in the original extraction, but exact-core BTF supplies the canonical layout used here. Do not rerun the huge core DWARF pass solely to eliminate that redundant evidence limitation. Full function-pointer type/prototype graphs were not evaluated by this layout matrix; existing import CRC evidence remains a distinct layer.

Correct mechanical split-BTF decoding uses the modules' dist-vmlinux base. That does not substitute it for frozen common/vmlinux as the canonical core comparison.

The next useful work is resource/probe behavior: per-node SMMU/TBU clock and power contracts, actual provider implementations, reset/write scope and concrete firmware/master-state assumptions. A separate offline task owns that review. Existing DT draft still must be applied as a scoped transform to the latest accepted baseline rather than replacing newer SS PHY fixes. No SMMU or DWC3 load, consumer DMA or new boot is authorized here.
