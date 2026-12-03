# E5BW KGSL stage 3 stop

E5BW derives from E5BU image SHA-256 6e60464271b9f5db01e47e4ecda5fa7058ebde33aaec27e1151044185fae440c. The packed image is 80,568,320 bytes with SHA-256 47eeefddfe062d508e4acc9b0bd7f02c252a3b1803fa5879a490a0dbea0d7553. It rebuilds msm_kgsl.ko with compiled fx3_kgsl_stop_stage=3 and fx3_kgsl_wdt_sec=0. The image preserves the E5BU firmware bootconfig and changes only the KGSL module data in the initramfs. The candidate has not been booted. [Image](/home/bruce/kernel_build/fx3_device_analysis/review-e5bw-kgsl-stop3-20261203/E5BW-kona-kgsl-stop3.img)

## E5BU stage 1 result

E5BU run 1 identified PEDM00 / OP4E5D on stock #155 after recovery. During the candidate boot, the recorded firmware path was /vendor/firmware, both GPU open attempts reported preemption_init ret=0, /dev/kgsl-3d0 existed, and the live values were stop_stage=2, wdt_sec=0, last_stage=1, done_stage=1. Since done_stage advances only after a successful stage exit, the E5BU result establishes stage 1 exit ret=0 and confirms that SQE plus GMU firmware setup completed. The deliberate stage 2 stop prevented testing GMU GDSC/clocks. [E5BU finding](/home/bruce/kernel_build/fx3_device_analysis/review-e5bu-gpu-fw-20261203/RUN-1-FINDING.md) · [E5BU live capture](/home/bruce/kernel_build/fx3_device_analysis/review-e5bu-gpu-fw-20261203/run1/live.txt)

## Build

The module build copies the frozen kernel output and Qualcomm graphics-kernel source into this review directory, applies the same E5BT patches, and applies the E5BW stop-stage patch. It compiles msm_kgsl.ko with the existing E5BT secure-buffer symbol versions. The packer replaces only lib/modules/5.15/msm_kgsl.ko in E5BU, restores the same kernel bootconfig footer, and preserves the boot header, Image, DTB, all other CPIO data and metadata, and modules.load. The KGSL /data override remains removed. [Module patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5bw-kgsl-stop3-20261203/patches/0006-kgsl-e5bw-stop3.patch) · [Build](/home/bruce/kernel_build/fx3_device_analysis/review-e5bw-kgsl-stop3-20261203/build.sh) · [Module build](/home/bruce/kernel_build/fx3_device_analysis/review-e5bw-kgsl-stop3-20261203/build-modules.sh)

## Offline checks

Packed readback checks the KGSL ELF parameters, E5BU bootconfig path, exact single CPIO module delta, unchanged 71-module set and order, CPIO metadata, E5BH Image, E5BJ DTB, secure_buffer.ko, msm_drm.ko, helper, modules.dep and modules.options. The existing kernel and module gate then checks exports, CRCs, dependency closure and load order against the packed readback. [Payload readback](/home/bruce/kernel_build/fx3_device_analysis/review-e5bw-kgsl-stop3-20261203/payload-readback.txt) · [Offline gate](/home/bruce/kernel_build/fx3_device_analysis/review-e5bw-kgsl-stop3-20261203/offline-gate.txt) · [Checksums](/home/bruce/kernel_build/fx3_device_analysis/review-e5bw-kgsl-stop3-20261203/SHA256SUMS)

## First boot target

The one-run capture sequence is in [RUN-ONE-SHOT.md](/home/bruce/kernel_build/fx3_device_analysis/review-e5bw-kgsl-stop3-20261203/RUN-ONE-SHOT.md). It records the pre-run stock reserve5 image and boot ID, then captures live stage parameters, early dmesg and a full reserve5 image while the 5.15 boot is alive. This avoids relying on reserve5 after stock may overwrite it.

The expected pass sequence is stage 1 EXIT ret=0, stage 2 gmu_gdsc_clks EXIT ret=0, stage 3 STOP, and done_stage=2. If stage 2 hangs before exit, review the GMU GDSC/clocks path while preserving the first live capture. If it passes, the next candidates can advance the stop to stage 4 and stage 5 independently. No device boot, reboot, flash, or fastboot command was run during this build.
