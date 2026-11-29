# Main review: corrected IOMMU provider DT and GDSC scope

2026-11-29. Host-only. No device or module-load action.

Decision: accept the corrected private DT transform for further offline packaging. Approve preparation of a software-DMA/CMA-provider-only first stage; do not load arm_smmu or any USB controller yet.

All 86 manifest entries match from project root. Independent FDT parsing checked the 398 overlay-rebase entries: all 590 changed u32 cells resolve to the same node path in their before/after phandle maps, with no target-identity mismatch. This strengthens the delivery's arithmetic +1 classifier, which alone was not enough to establish reference preservation. Independently verified the unchanged primary PHY register/init/clock/reset properties, disabled secondary, TLMM reserved ranges, and the intended PCIe TBU GCC 3-to-4 change in actual effective bytes.

The previously verified actual GCC ELF dispatch remains the basis for that clock correction. The delivered validator is appropriate for its pinned input; its object-container search is not a general section-aware ELF resolver, so do not reuse it for arbitrary providers without preserving symbol-section identity checks.

Reviewed frozen-core genpd source: late unused-poweroff is a late_initcall_sync over the domains registered at that time. pm_genpd_init and of_genpd_add_provider_onecell do not replay that pass on later registration. Thus the specific late-unused mechanism does not apply to GCC domains registered by this userspace module-loading baseline. This does not rule out all later power-off entry points or altered future load order.

No declared GCC power-domain consumer exists in the inspected effective tree. Both GCC GDSC initialization and the independent regulator's probe can nevertheless write the shared registers; absence of a consumer must not be generalized to no writes. The reviewed first TBU probes acquire supplies rather than enabling them. No new manual power controls or deletion of either existing interface is justified by this result.

Do not turn the report's proposed raw GDSCR before/after observations into an execution requirement under the existing no-raw-MMIO constraints. Use permitted binding, provider-object, driver-error and framework evidence where applicable, with its physical limits explicit. They do not prove firmware/master ownership.

Next packaging stage is deliberately earlier than SMMU reset: existing stable provider chain plus iommu-logger and qcom_iommu_util, with dma_dev bound and connected to the declared CMA. Inspect all util init-table effects, including selftests and allocators, before labeling that stage hardware-independent. arm_smmu, EUD, DWC3, SSPHY initialization and DMA consumers remain unloaded.

Separate future SMMU handoff issue: source shows arm_smmu_device_shutdown calls arm_smmu_device_remove, unregisters the IOMMU and writes sCR0 CLIENTPD. Reader compatibility after that operation is not established here. Preserve that concrete review item before an arm_smmu experiment; do not assume its kexec behavior matches the no-SMMU baseline.

A new software-provider candidate delivery must include exact module closure/CRC, live gates, DT/CPIO/boot readback and a pinned unexecuted wrapper. No actual boot is authorized by this review. The concurrent private USB PHY core rebuild is not an implicit input change to this frozen-Image experiment.
