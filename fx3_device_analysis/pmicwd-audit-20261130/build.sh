#!/bin/sh
set -eu
cd "$(dirname "$0")/module"
KDIR=/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled
CLANG=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
PATH="$CLANG:$PATH" make -C "$KDIR" M="$PWD" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- DEPMOD=depmod KBUILD_EXTRA_SYMBOLS=/home/bruce/kernel_build/fx3_device_analysis/pmicwd-audit-20261130/extra-Module.symvers modules
