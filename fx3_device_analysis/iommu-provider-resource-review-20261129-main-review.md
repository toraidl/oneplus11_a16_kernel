# Main review: SMMU/TBU resource contract

2026-11-29. Host-only review; no driver activation or new device action.

All 22 SHA entries match when checked from the project root, which is the manifest's path base. Independently verified gcc-sm8250.ko symbols and ABS64 relocations: the clocks table starts at .data+0xf0; slot 3 targets .data+0xa60 within gpll9, and slot 4 targets .data+0xb00 within gcc_aggre_noc_pcie_tbu_clk. The effective PCIe TBU's GCC ID 3 is therefore a concrete contract defect for this provider. It has not caused an observed device failure because SMMU has not been loaded.

Accept the distinction between missing suppliers and unverified binding: the four MNOC qcom,gdsc supplier nodes and regulator module exist. Resource acquisition still needs actual binding gates. Missing clocks/regulator lists on other nodes are not automatically a driver hard failure; their physical handoff state remains unmeasured.

Accept the static reset scope as a material staging condition: normal SMMU probe reprograms mapping groups/context banks and does not honor the stock skip-init property. This is architectural register initialization, distinct from a reset-framework property. It does not prove either a firmware ownership conflict or its absence. References to entry state should mean the initial 5.15 kernel handoff; in the current workflow 5.15 is fastboot-booted, whereas kexec subsequently enters the 4.19 reader.

Next offline work is authorized in a separate directory:

- Apply the clock correction through a reusable scoped DT transform on the latest 7216 register-corrected DT, together with the earlier iova-width/dma-provider additions and dynamically validated IIO rebasing. Do not transplant the old 3ff6 tree, which predates the SS PHY register/init repair.
- Add an actual-ELF-backed host validator rejecting the old ID.
- Resolve the four GDSC regulator/genpd shared-register write paths and possible consumers. Shared physical address alone is not proof of a live conflict, but absence of an explicit TBU power-domain consumer alone also does not prove the GCC registration/unused path never writes it.

This authorizes no boot packaging, SMMU load, DMA policy change or controller probe. A future rebuilt core also needs its own artifact/ABI binding before any IOMMU conclusions are reused. Existing module presence/rc0 is not binding, power ownership or translated-DMA evidence.
