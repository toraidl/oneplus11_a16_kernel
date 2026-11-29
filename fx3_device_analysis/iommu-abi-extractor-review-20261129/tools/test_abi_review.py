#!/usr/bin/env python3
"""Offline invariant checks for the generated review evidence."""
import json
from pathlib import Path

R = Path(__file__).resolve().parents[1]
norm = json.loads((R / "evidence/normalized-abi-comparison.json").read_text())
header = json.loads((R / "fixtures/btf-header-fixture.json").read_text())
nested = json.loads((R / "fixtures/nested-io-pgtable-cfg-comparison.json").read_text())

assert norm["inputs"]["exact_common_vmlinux"]["sha256"] == "8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0"
assert norm["inputs"]["arm_smmu.ko"]["sha256"] == "a61f1a041151ad05dffff6bc6c98c4826de280d60b19a6f7973ba2ce43113b32"
assert norm["inputs"]["qcom_iommu_util.ko"]["sha256"] == "8238c1a78cfd24cc6c74748b44e730cfc89d22c36722275f5c51cea9193dc37c"
assert header["old_regex_result"]["enum"]["size"] == 0
assert header["fixed_parse_result"]["enum"]["size"] == 4
assert norm["core_type_comparisons"]["io_pgtable_fmt"]["canonical_size"] == 4
for typ, row in norm["core_type_comparisons"].items():
    for source, comp in row["comparisons"].items():
        if source in ("arm_smmu_dwarf_independent", "qcom_iommu_util_dwarf_independent") and comp["status"] not in ("match", "type_absent"):
            raise AssertionError((typ, source, comp["status"]))
assert norm["summary_counts_by_source"]["arm_smmu_dwarf_independent"]["member_match"] == 181
assert norm["summary_counts_by_source"]["qcom_iommu_util_dwarf_independent"]["member_match"] == 183
assert norm["summary_counts_by_source"]["arm_smmu_dwarf_independent"]["member_MISMATCH"] == 0
assert norm["summary_counts_by_source"]["qcom_iommu_util_dwarf_independent"]["member_MISMATCH"] == 0
for typ, row in norm["private_peer_comparisons"].items():
    assert len(row["present_sources"]) == 4, typ
    assert row["all_present_layouts_equal"], typ
for path, row in nested["primary_paths"]["paths"].items():
    assert row["all_equal"], path
for source in ("arm_smmu_dwarf_independent", "qcom_iommu_util_dwarf_independent"):
    assert norm["iommu_group_opaque_boundary"]["dwarf_type_boundary"][source]["complete_definition_count"] == 0
    assert norm["iommu_group_opaque_boundary"]["dwarf_type_boundary"][source]["incomplete_or_declaration_count"] > 0
assert norm["split_base_policy"]["exact_common_as_module_base_probe_returncode"] != 0
print("abi review evidence invariants: PASS")
