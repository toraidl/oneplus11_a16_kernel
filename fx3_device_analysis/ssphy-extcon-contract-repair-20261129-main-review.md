# Main review: USB PHY core extcon repair direction

2026-11-29. Host-only review; no device command, core build or patch application by the main thread.

All ten delivery SHA entries matched. Accept the evidence-backed core capability mismatch and the rejection of fake charger providers/no-op VBUS callbacks. Under the chosen constraints, no valid module-only repair was demonstrated. Authorize a separate private core implementation/build task, not a boot.

The failure binding is consistent with prior main review: actual module imports usb_add_phy_dev; the fatal message comes from frozen core; live PHY extcon points to the USBPD role provider, which lacks charger-type IDs. Existing role/orientation handling should remain with the glue and genuine PHY connect/disconnect callbacks. This is not proof of a new charging-hardware failure.

The capability-aware subscription loop is a reasonable repair direction for valid provider/notifier objects: unsupported cable lookup returns -EINVAL, other registration errors remain fatal. The change affects generic core behavior, including non-target providers with incomplete charger cable sets, so regression coverage must include all/subset/none, actual VBUS/ID branches and allocation/error propagation.

Required correction before compiling the proposal: when zero charger subscriptions exist, the draft leaves type_nb.notifier_call non-NULL. The unchanged function tail then calls __usb_phy_get_charger_type, which treats no positive cable states as USB_CHARGER_ABSENT and schedules a zero-current notification/uevent. Lack of charger information is not a measured unplug event. Disable that unregistered type-tracking initialization and preserve UNKNOWN/DEFAULT without creating charger notifications. A private revision may clear the branch-owned callback or use an equivalently precise guard; no public struct layout change is necessary.

Build/provenance requirements:

- Frozen common/.config is polluted and must not be used. Use the exact embedded IKCONFIG, original clang/toolchain and explicit config-difference audit. The plan's generic gki_defconfig example is not sufficient to preserve the running experimental baseline.
- Preserve the existing dirty kexec FDT/initrd, module compatibility and contiguous-PTE changes. Include and hash the stock-FDT incbin input. Do not reset the shared tree or replace the frozen Image/dist outputs.
- Build unpatched and patched private baselines in the same controlled environment. Attempt the original Image reproduction; if it differs, explain with concrete source/config/build evidence and hold readiness where equivalence cannot be established. No binary editing to fabricate a match.
- Recheck exported symbol/CRC differences and all 32 actual packaged modules against the rebuilt kernel. Header/CRC rewriting to mask drift is prohibited.
- A future provider-only package should preserve the 7216 DT/cmdline/CPIO/reader components, changing only the intended rebuilt Image wherever possible. Keep SSPHY register/clock fixes, secondary disabled and all prior provider gates. No SCM-node/SMMU/controller or DMA stage is part of this build.

The private build task may deliver a reviewable candidate if provenance and compatibility checks pass. Any device startup requires a separate main review and execution task. Successful binding would still not establish PHY init, link training or UDC/data functionality.
