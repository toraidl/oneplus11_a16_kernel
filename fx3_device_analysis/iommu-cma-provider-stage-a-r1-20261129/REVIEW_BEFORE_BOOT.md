# Review before any boot: Stage-A R1 IOMMU/CMA provider

Date: 2026-11-29. Host-only review material. **This file authorizes no boot.**

Candidate image SHA-256: `cce40a7a1df7e7d6a50431fa8bc522aab329ce6a12a5ec3e6dd0409f29e516e1`.

The strict offline ABI blocker from Stage-A R0 is repaired: all 34 packaged modules pass kernel-first/peer-fallback CRC closure with 1,616 imports, zero mismatches, zero untracked, and `module_layout=0x0222dd63`. Nevertheless, this is only static evidence. No device access, temporary boot, module load, binding observation, or recovery test has occurred.

A future execution agent must not infer readiness from this file. It needs separate root authorization and must use the R1 wrapper pinned to the hash above:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-r1-20261129/builder/reviewed_run.py iommu-cma-stagea-r1 --boot
```

Unique execution tag reserved for that separately reviewed arm: `usbfix-iommu-stagea-r1-reviewed-20261129`.

The wrapper preserves the original strict preconditions in form, but they have not been evaluated here: sole USB serial `7f95dee9`, stock `PEDM00/OP4E5D/kona`, `4.19.325-perf+ #155`, build `C.3601857-f47121-f4775e`, `boot_completed=1`, battery threshold, STOP-file absence, no prior execution evidence, pre/post reserve5 and `/proc/boot_dmesg` same-boot capture, and verified stock recovery.

Expected Stage-A runtime boundaries remain unchanged: separate module-load return codes from `/soc/dma_dev` binding; no fake readiness interface; `/sys/module/arm_smmu` absent; TBU/apps-SMMU unbound; no `msm-dwc3`, UDC, PHY init, role change, peripheral DMA, EUD/redriver/UFS activity, raw GDSCR access, regulator enable, translated-DMA claim, ownership claim, or DMA-completion claim.
