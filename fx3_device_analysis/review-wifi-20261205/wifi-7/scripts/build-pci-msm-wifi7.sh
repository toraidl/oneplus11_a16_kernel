#!/usr/bin/env bash
set -euo pipefail
root=/home/bruce/kernel_build
src=$root/.kernel-sources/e5-src
out=$root/fx3_device_analysis/review-wifi-20261205/wifi-5/work/kernel-out
module=$root/fx3_device_analysis/review-wifi-20261205/wifi-7/work/pci-msm
clangbin=$root/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
export PATH="$clangbin:$PATH"
make -C "$src" O="$out" M="$module" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
  CROSS_COMPILE=aarch64-linux-gnu- CONFIG_PCI_MSM=m \
  KCFLAGS='-DCONFIG_PCI_MSM_MODULE=1' modules
cp "$module/pci-msm-drv.ko" \
  "$root/fx3_device_analysis/review-wifi-20261205/wifi-7/wifi-modules/00-pci-msm-drv.ko"
