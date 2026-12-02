#!/usr/bin/env bash
set -eu
D=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$D")
P=$(dirname "$F")/oneplus11_a16/kernel_platform
B=$F/review-r47-qseecom-module-20261201
export PATH="$P/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
K=$D/work/r38
peer="$B/qcom-scm.Module.symvers $B/qseecom.Module.symvers"
target=$1
shift
case "$target" in
  drm) source=$D/src/display-drivers/msm
       options=(CONFIG_ARCH_KONA=y DISPLAY_ROOT="$D/src/display-drivers" KERNEL_SRC="$K") ;;
  kgsl) source=$D/src/graphics-kernel
        options=(CONFIG_ARCH_KONA=y KERNEL_SRC="$K") ;;
  pll) source=$D/src/mdss-pll
       options=() ;;
  clocks) source=$D/src/clocks
          options=() ;;
  *) exit 2 ;;
esac
if [[ "${VENDOR_KBUILD:-0}" == 1 ]]; then
  peer="$peer $B/work/peer-only.Module.symvers"
  K=$P/msm-kernel
  for i in "${!options[@]}"; do
    if [[ "${options[i]}" == KERNEL_SRC=* ]]; then options[i]=KERNEL_SRC="$K"; fi
  done
  options+=(O="$D/work/vendor-out")
fi
set -x
exec make -C "$K" -j8 V=1 M="$source" KBUILD_EXTRA_SYMBOLS="$peer" "${options[@]}" "$@" modules
