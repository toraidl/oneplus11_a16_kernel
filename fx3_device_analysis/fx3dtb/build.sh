#!/bin/bash
set -e
CL=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
export PATH=$CL:$PATH
cd /home/bruce/kernel_build/fx3_device_analysis/fx3dtb
make -C /home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/gki_kernel/common M=$PWD ARCH=arm64 LLVM=1 modules 2>&1 | tail -8
ls -la fx3dtb.ko 2>/dev/null
