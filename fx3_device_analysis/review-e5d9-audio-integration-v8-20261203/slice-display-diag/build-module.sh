#!/usr/bin/env bash
set -euo pipefail
D=$(cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(cd -- "$D/../../.." && pwd)
FX3="$ROOT/fx3_device_analysis"
PLATFORM="$ROOT/oneplus11_a16/kernel_platform"
KERNEL="$PLATFORM/msm-kernel"
WORK="$D/work"
OUTPUT="$WORK/vendor-out"
PREPARED="$FX3/review-e5d8-display-no-preempt-20261203/work/vendor-out"
PROVIDER_PEERS="$FX3/review-e5d8-display-no-preempt-20261203/work/provider-peers.symvers"
DISPLAY="$WORK/display-drivers"
SYMVERS_ROOT="$FX3/review-r47-qseecom-module-20261201"
E5BT="$FX3/review-e5bt-kgsl-securefix-20261203"
export PATH="$PLATFORM/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PLATFORM/prebuilts/kernel-build-tools/linux-x86/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
export LC_ALL=C
cp "$PREPARED/.config" "$OUTPUT/.config"
cp "$PREPARED/Module.symvers" "$OUTPUT/Module.symvers"
cp "$PROVIDER_PEERS" "$WORK/provider-peers.symvers"
peer="$SYMVERS_ROOT/qcom-scm.Module.symvers $SYMVERS_ROOT/qseecom.Module.symvers $WORK/provider-peers.symvers $E5BT/work/secure-buffer/Module.symvers"
make -C "$KERNEL" O="$OUTPUT" -j12 M="$DISPLAY/msm" KBUILD_EXTRA_SYMBOLS="$peer" CONFIG_ARCH_KONA=y DISPLAY_ROOT="$DISPLAY" KERNEL_SRC="$KERNEL" clean
make -C "$KERNEL" O="$OUTPUT" -j12 M="$DISPLAY/msm" KBUILD_EXTRA_SYMBOLS="$peer" CONFIG_ARCH_KONA=y DISPLAY_ROOT="$DISPLAY" KERNEL_SRC="$KERNEL" modules
cp "$DISPLAY/msm/msm_drm.ko" "$WORK/msm_drm-rebuilt.ko"
sha256sum "$WORK/msm_drm-rebuilt.ko"
