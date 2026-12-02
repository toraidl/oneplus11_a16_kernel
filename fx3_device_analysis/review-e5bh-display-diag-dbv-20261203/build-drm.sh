#!/usr/bin/env bash
set -eu
D=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$D")
P=$(dirname "$F")/oneplus11_a16/kernel_platform
B=$F/review-r47-qseecom-module-20261201
export PATH="$P/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
peer="$B/qcom-scm.Module.symvers $B/qseecom.Module.symvers $B/work/peer-only.Module.symvers"
K=$P/msm-kernel
source=$D/work/display-drivers/msm
set -x
exec make -C "$K" -j8 V=1 M="$source" KBUILD_EXTRA_SYMBOLS="$peer" \
  CONFIG_ARCH_KONA=y DISPLAY_ROOT="$D/work/display-drivers" \
  KERNEL_SRC="$K" O="$D/work/vendor-out" "$@" modules
