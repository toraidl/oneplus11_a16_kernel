# Main review — iommu-cma-provider-stage-a-20261129 (2026-11-29)

All 80 SHA256SUMS entries are OK. `candidate/module-abi-audit.json` confirms: 34 modules, 1616 imports, `all_import_crcs_match=false`. The only mismatches are the two `qcom_iommu_util.ko` kernel-first imports `iommu_get_msi_cookie` and `iommu_put_dma_cookie`. The delivery correctly refused to treat vmlinux-owned rows in the peer symvers as peer evidence, and did not patch any CRC.

Verdict: HOLD. Diagnostic image `c6500928…` is not bootable evidence and no boot is authorized. Root cause and repair options are handled by the separate offline task `iommu-stagea-crc-mismatch-audit-20261129/`. A rebuilt module would have to pass a strict zero-mismatch audit, and its new package would need a fresh review, before any Stage-A boot.
