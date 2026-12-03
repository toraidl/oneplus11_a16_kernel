#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
K=${K:-/tmp/e5d9-v8-kernel-out}
out=${1:-"$here/../work/providers-build"}
rm -rf "$out"; mkdir -p "$out"; cp "$here"/*.c "$here/Kbuild" "$out/"
PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
make -C "$K" M="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  KCFLAGS='-Werror' modules
