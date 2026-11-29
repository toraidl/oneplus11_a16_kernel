# Main-thread review required before any device command

Candidate image SHA-256: `9073883bb9c3e85afdf39b3fb905c70da4113f952c113947790e456ff249f947`. It is an offline static package. No ADB, fastboot, ARTEMIS, wrapper identity check, or device action was performed.

Only one module is added: `phy-msm-ssusb-qmp.ko`; module count becomes 32. The kernel, DTB, and cmdline remain byte-identical to the live-IIO baseline. CPIO path differences are limited to `init`, `modules.dep`, and the new module. The existing live 14-channel IIO gate remains byte-identical; the existing PDC sequence, TLMM real-direction parameters / 173-read observer, and seven-action PDPHY IRQ parser remain byte-identical. The new loader runs after PDPHY binding and a first seven-IRQ observation. It skips SS-PHY when PDPHY is not bound, the runtime DT fields do not match, or the platform OF association is absent/ambiguous, while leaving the capture path active.

The driver probe's existing `clk_set_rate(aux_clk, clk_round_rate(aux_clk, ULONG_MAX))` side effect is documented in `SOURCE_MODULE_AUDIT.md`; main-thread review should consider it before any run. The candidate does not call `usb_phy_init`, force a PHY power-up, or manually write registers. Normal probe-time memory mapping/resource acquisition remains part of the driver. The candidate does not load EUD, DWC3/SSUSB, redriver, generic PHY, IOMMU, or UFS modules, add a SCM DT node, or change raw PDC/TLMM/ADC/SMB5 logic.

Static package checks: boot-v2 payload/cmdline round-trip PASS; 32-module kernel-first ABI audit PASS (1,487 imports, zero CRC mismatch/untracked); all peer-module edges resolve within the package; exact CPIO diff set PASS; effective DT readback PASS. These are static checks only and establish neither module load nor provider binding nor USB function.

A pre/post wrapper is included at `builder/reviewed_run.py`, with unique tag `usbfix-ssphy-provider-candidate-reviewed-20261129` and a single image pin. `DEVICE_COMMANDS.txt` contains the exact commands for main-thread review. Neither command has been executed.
