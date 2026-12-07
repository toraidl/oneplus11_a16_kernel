#!/usr/bin/env bash
set -euo pipefail

out=$(cd "$(dirname "$0")" && pwd)
repo=$(git -C "$out" rev-parse --show-toplevel)
toolchain=$repo/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
export PATH="$toolchain:$PATH"
make -C "$repo/oneplus11_a16/kernel_platform/msm-kernel" \
    O="$repo/.kernel-sources/e5d9-v8-kernel-out" M="$out/project-src" \
    ARCH=arm64 LLVM=1 LLVM_IAS=1 CONFIG_ARCH_KONA=y CONFIG_CFI_CLANG=y \
    CONFIG_LTO_CLANG_THIN=y KBUILD_EXTRA_SYMBOLS="$out/project-provider.symvers" modules
