# SS-PHY provider candidate — offline handoff

This candidate adds the existing `phy-msm-ssusb-qmp.ko` to the reviewed 31-module live-IIO package. It preserves the kernel Image, DTB, cmdline, old 31 module payloads, and live 14-channel gate. It adds read-only runtime matching for the effective SS-PHY target and loads the module after PDPHY binding/IRQ observation only when PDPHY remains bound and the runtime OF data resolves uniquely.

## Evidence

- Base image: `49a2b1f4a5d7a650cfe7975209da6f6863aef2e33f7cd662c576c8b31199c5af`
- Candidate image: `9073883bb9c3e85afdf39b3fb905c70da4113f952c113947790e456ff249f947`
- New module: `a7c0f5db289182e1af1a77619aafe0b9708571c52b240029497bdddd597ded0d`
- CPIO changed paths: `init`, `modules.dep`, `modules/phy-msm-ssusb-qmp.ko`
- Module ABI: 32 modules, 1,487 imports, zero CRC mismatches or untracked imports; kernel-first resolution and packaged peer closure verified.
- Actual package DTB plus preserved one-entry stock DTBO readback: `/soc/ssphy@88e8000`, compatible `qcom,usb-ssphy-qmp-dp-combo`, reg `0x88e8000/0x3000`, extcon phandle resolves to PDPHY `qcom,qpnp-pdphy` at SPMI `0x1700`.

## Probe boundary

The driver registers a PHY provider and maps resources but does not call the PHY init callback in probe. It does perform the existing probe-time `clk_set_rate(aux_clk, clk_round_rate(aux_clk, ULONG_MAX))`; see `SOURCE_MODULE_AUDIT.md`. PHY regulator enable, clock enable, reset sequencing, QMP register programming, and PHY power-up are in the separate init callback, which this candidate does not invoke.

No runtime/device behavior is claimed. No device commands were run. For source, compile command, full hashes, wrapper and main-thread review notes, see files in this directory.
