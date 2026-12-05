#!/usr/bin/env bash
set -euo pipefail

ROOT=/home/bruce/kernel_build
FIX="$ROOT/fx3_device_analysis/review-aw8697-20261205/fix-20261205"
KSRC="$ROOT/.kernel-sources/e5-src"
SRC="$FIX/src"
LOG="$FIX/logs/build.log"
TOOLCHAIN="$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"

export PATH="$TOOLCHAIN:$PATH"

{
    printf 'command: make -C %s M=%s ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- modules\n' "$KSRC" "$SRC"
    printf 'kernel.release: '
    cat "$KSRC/include/config/kernel.release"
    printf 'kernel.Module.symvers.sha256: '
    sha256sum "$KSRC/Module.symvers" | cut -d' ' -f1
    printf 'clang: '
    clang --version | head -n 1
    printf 'host-date-utc: '
    date -u +%Y-%m-%dT%H:%M:%SZ
} > "$LOG"

make -C "$KSRC" M="$SRC" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- modules 2>&1 | tee -a "$LOG"
