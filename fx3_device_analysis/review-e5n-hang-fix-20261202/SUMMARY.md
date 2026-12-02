# E5n hang review

E5n stops logging after RSC success and a neighboring KGSL worker message, before the new SDE child probe and MDP initialization. The trace does not prove the first create was entered. The leading hardware candidate is the first apps SMMU GR0 S2CR/SMR write for the unsecure display stream. A global IOMMU/device-link wait and later default-domain attachment remain plausible. The ramdisk contains the S2 Qualcomm arm_smmu module and the packaged apps node is QSMMUv500 with no GDSC regulator list. A runtime-PM-triggered reset from the reference kernel's arm-smmu implementation therefore does not explain this build.

The next single reviewed boot should retain E5n's MDP-only configuration and use display and vendor SMMU breadcrumbs. This can separate a platform create hang from a client-attach or component readiness failure. The functional alternative creates the children before SDE master probe, retains their real parent and both readiness matches, and unwinds owned children and drivers on failure. It avoids parent-probe nesting. A synchronous create inside KMS bind would instead risk recursive `component_mutex` acquisition.

All three clean diffs passed pinned-source apply and reverse dry-run checks. This was an offline source review. No build, device action or repository publication was performed.

[Analysis](/home/bruce/kernel_build/fx3_device_analysis/review-e5n-hang-fix-20261202/ANALYSIS.md) · [Patches and apply instructions](/home/bruce/kernel_build/fx3_device_analysis/review-e5n-hang-fix-20261202/patches/README.md) · [Single-boot plan](/home/bruce/kernel_build/fx3_device_analysis/review-e5n-hang-fix-20261202/TEST-PLAN.md) · [Risks](/home/bruce/kernel_build/fx3_device_analysis/review-e5n-hang-fix-20261202/RISKS.md)
