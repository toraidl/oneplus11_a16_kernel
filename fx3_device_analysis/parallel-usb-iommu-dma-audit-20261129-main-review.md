# Main review of USB IOMMU/DMA audit

Date: 2026-11-29. Source/artifact review only; no device commands, SMMU loads or DMA experiments.

Checked the input manifest: 27 of28 input hashes still match. PROGRESS.md is an append-only live record and has advanced since the audit snapshot; this expected difference does not alter the frozen Image/module/source inputs. Original audit outputs remain unchanged.

## Accepted static blockers

- qsmmuv500_tbu_probe requires qcom,iova-width. The inspected effective tree lacks it; qsmmuv500_tbu_register rejects a driverless TBU child. This is a concrete mismatch with the selected vendor driver, not a measured SMMU probe failure.
- arm_smmu_device_probe first requires qcom_dma_iommu_is_ready. Inspected qcom-dma-iommu-generic.c: the matching platform provider sets readiness only after noncoherent validation, reserved-memory/CMA association, atomic-pool initialization and a DMA mask. A missing compatible node cannot supply this readiness through module load alone.
- The inspected skip-init property is not consumed by this driver. With the selected non-GVM build and no handoff-smrs property, the source reset path rewrites stream/context configuration; the stock property cannot justify an identity/bypass or preserved-mapping assumption. No actual reset has occurred in this project stage because the SMMU modules remain unloaded.
- Late provider loading is not an accepted automatic repair for a consumer already bound after direct-DMA fallback. The report's relevant fwspec/ops and replay paths support provider-before-consumer staging. Phrase the limitation within the current no-rebind/no-driver-mutation experiment constraints, rather than asserting no possible kernel implementation could ever reconfigure DMA.
- The DMA gate belongs before DWC3 child/core event-buffer setup. Provider binding or IOMMU group presence is necessary evidence for the intended path, not alone proof of actual translated bus traffic or the final dma_ops/domain identity.

## Limits and corrections

- The full ABI has not passed. The extracted matching public layouts are useful, but inline accessors do not inherently protect layout: they may compile field offsets into a module. The still-unverified consumed fields in struct device, dev_archdata, and relevant page-table interfaces require targeted evidence. Do not label these gaps low-risk solely because accessors are inline.
- register_iommu_sec_ptbl is guarded by CONFIG_MSM_TZ_SMMU; in the inspected build where that option is unset, the header's inline returns zero. The presence of a call in arm_smmu_init source does not establish an active firmware call in this artifact. Other secure-domain paths remain separate.
- Filling two DT properties does not make hardware initialization ready. TBU width values must be derived per matching node/reference, the DMA provider must reference actual existing CMA metadata, and power/clock/firmware ownership and reset effects remain runtime unknowns. No addresses, clock IDs, memory-carve sizes or success stubs may be invented.
- A dedicated provider experiment would execute normal initialization, including register effects; its diagnostics being read-only does not make the experiment hardware-read-only. It needs its own reviewed candidate and execution scope.

## Next independent work

A new offline Devin task owns iommu-provider-preparation-20261129/: close the exact consumed-field ABI gaps, prepare a minimal per-node DT/source transformation and host merge validation if evidence supports it, and record the remaining runtime gates. It does not build a boot image or get device authority. Its work stays separate from the actual SS PHY register-contract repair and must account for phandle rebasing before any future integration.
