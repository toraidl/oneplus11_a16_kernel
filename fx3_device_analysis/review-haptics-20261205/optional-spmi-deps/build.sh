#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/bruce/kernel_build
REVIEW="$ROOT/fx3_device_analysis/review-haptics-20261205"
KSRC="$ROOT/.kernel-sources/e5-src"
SRC="$REVIEW/optional-spmi-deps/src"
LOG="$REVIEW/optional-spmi-deps/logs/build.log"
TOOLCHAIN="$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"
BUILD_TOOLS="$ROOT/oneplus11_a16/kernel_platform/prebuilts/kernel-build-tools/linux-x86/bin"
mkdir -p "$REVIEW/optional-spmi-deps/logs"
export PATH="$TOOLCHAIN:$BUILD_TOOLS:$PATH"
{
    printf 'command: make -C %s M=%s ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- modules\n' "$KSRC" "$SRC"
    printf 'kernel.release: '
    cat "$KSRC/include/config/kernel.release"
    printf 'clang: '
    clang --version | head -n 1
    printf 'host-date-utc: '
    date -u +%Y-%m-%dT%H:%M:%SZ
} | tee "$LOG"
make -C "$KSRC" M="$SRC" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- modules 2>&1 | tee -a "$LOG"
