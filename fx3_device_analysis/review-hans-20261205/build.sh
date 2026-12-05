#!/usr/bin/env bash
# Reproduce the oplus_hans.ko out-of-tree build exactly as delivered.
#
# The vendor tree (oneplus11_a16/vendor/oplus/kernel/hans) is never modified;
# src/ is a copy with the two documented patches already applied.
set -euo pipefail
cd -- "$(dirname -- "$0")"

KERNEL_SRC=/home/bruce/kernel_build/.kernel-sources/e5-src
KERNEL_OUT=/tmp/e5d9-v8-kernel-out
CLANG=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin

export PATH="$CLANG:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

expected_symvers=b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f
actual_symvers=$(sha256sum "$KERNEL_OUT/Module.symvers" | cut -d' ' -f1)
if [ "$actual_symvers" != "$expected_symvers" ]; then
    echo "target Module.symvers mismatch: $actual_symvers" >&2
    exit 1
fi

make -C "$KERNEL_SRC" O="$KERNEL_OUT" M="$PWD/src" \
    CONFIG_OPLUS_FEATURE_HANS=m modules 2>&1 | tee logs/build-final.log

mkdir -p out
cp src/oplus_hans.ko out/oplus_hans.ko
sha256sum out/oplus_hans.ko
