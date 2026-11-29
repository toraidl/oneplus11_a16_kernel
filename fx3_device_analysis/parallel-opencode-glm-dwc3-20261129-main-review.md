# Main-thread review of the OpenCode Go GLM USB audit

Date: 2026-11-29. Read-only source/artifact review; no device commands, module builds, or candidate changes.

Original report: `parallel-opencode-glm-dwc3-20261129/report.md`. All nine entries in its SHA256SUMS.txt verified. The original report and patch draft remain unchanged.

## Findings accepted for planning

- The effective child DT has `dr_mode="drd"`. The MSM glue's parser in `msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5689` does not recognize that value; the built-in core separately converts UNKNOWN to OTG in `common/drivers/usb/dwc3/core.c:54`. These paths differ and need a compatibility decision before controller acceptance.
- The glue looks up the child's USB role switch and checks IS_ERR, not NULL (`dwc3-msm-core.c:5641`). `usb_role_switch_find_by_fwnode()` returns NULL when absent; `usb_role_switch_set_role(NULL, ...)` returns success without changing a role. This is a real integration concern for this glue's role-switch API path.
- Use the exact vmlinux's embedded configuration rather than the current mutable common/.config. The supplied snapshot has DWC3 dual-role and USB_ROLE_SWITCH built in, OF_IOMMU/IOMMU_DMA enabled, and ARM_SMMU disabled in the core. Vendor SMMU module viability requires separate package and runtime checks; a disabled core setting alone does not disqualify the module.
- In the inspected kernel path, after initcalls and with the default zero deferred-probe timeout, an unavailable IOMMU provider yields -ETIMEDOUT. `of_iommu_configure()` only propagates -EPROBE_DEFER; `of_dma_configure_id()` can therefore continue through arch_setup_dma_ops without an IOMMU. This describes software fallback, not correct hardware DMA operation or a successful USB probe.

## Corrections and limits

1. **Missing role-switch does not prove that UDC can never appear.** `common/drivers/usb/dwc3/drd.c:565` has an alternative extcon path and, if absent, a hardware-OTG path. The latter schedules OTG mode through `dwc3_set_mode()`; `core.c:262` invokes `dwc3_otg_update()`, whose device-role branch calls `dwc3_gadget_init()` (`drd.c:406`). The exact vmlinux contains dwc3_drd_init, dwc3_otg_update, and dwc3_gadget_init symbols, independently checked with nm. Hardware capability/revision, OTG status/IRQ, and actual executed path remain unknown. The report's unconditional "OTG gadget never runs" prediction must not become a runtime gate.
2. The role-switch concern can still be addressed with standard target DT properties if supported by the exact kernel. Before choosing a glue source alias, consider a target-only child `dr_mode="otg"` property together with an explicitly reviewed `usb-role-switch` property; confirm stock overlay readback and keep it separate from provider tests. This is a possible later candidate, not an applied repair.
3. **SCM readiness is not already established.** The report's P2 statement that SCM is ready conflicts with the separate DeepSeek readiness audit. SCM module load rc0 is insufficient. No EUD load is authorized before an actual SCM binding/readiness gate and separate SCM probe review. No EUD implementation has been delivered by the DeepSeek analysis task.
4. **ignore_loglevel does not enable missing dev_dbg call sites.** The embedded config has CONFIG_DYNAMIC_DEBUG unset and CONFIG_DYNAMIC_DEBUG_CORE enabled. Debug output depends on actual object compilation flags and call sites. Plan explicit observable messages or object verification before relying on `Adding to IOMMU failed` or state-machine dev_dbg lines as mandatory evidence.
5. No-SMMU software fallback is not automatically the conservative DMA configuration: the bootloader's stream state and address translation are unknown. Conversely, loading SMMU modules is a new hardware initialization stage. Neither branch is accepted for real USB DMA solely from import CRCs or qcom,skip-init.
6. The draft patch's provenance sentence saying vendor vermagic matches the frozen Image is inaccurate. The release-string difference and existing custom module-loader behavior were already documented; do not reopen it as a new observed load failure. Use the established exact Image/vmlinux and kernel-first CRC evidence.

## Execution order retained

First finish the active USBPD/PDPHY IIO mapping task on the proven HS-PHY/SMB5 baseline. Validate PDPHY binding, its USBPD parent/class association and all seven requested IRQ actions separately from module load status. Only then review SS PHY provider enablement and SCM/EUD as isolated stages. Controller release, IOMMU policy, role-switch configuration, UDC registration, and host-side gadget enumeration remain later acceptance steps. No new boot is authorized by this review.
