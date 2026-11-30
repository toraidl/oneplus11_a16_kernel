#!/bin/sh
# Offline handoff-scan arm_smmu.ko rebuild; no device access.
set -eu
OUT=/home/bruce/kernel_build/fx3_device_analysis/smmu-handoff-20261130
KERNEL="$OUT/build/kernel"
ARM_SMMU_DIR="$KERNEL/drivers/iommu/arm/arm-smmu"
CLANG_BIN=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
export PATH="$CLANG_BIN:$PATH"
: > "$ARM_SMMU_DIR/.scmversion"
make -C "$KERNEL" \
    M="$ARM_SMMU_DIR" \
    ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
    KBUILD_EXTRA_SYMBOLS="$OUT/evidence/peer-modules-only.symvers" \
    -j6 V=1 modules
cp -f "$ARM_SMMU_DIR/arm_smmu.ko" "$OUT/module/arm_smmu.handoff.ko"
sha256sum "$ARM_SMMU_DIR/arm_smmu.ko" "$OUT/module/arm_smmu.handoff.ko"
