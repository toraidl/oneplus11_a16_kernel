#!/usr/bin/env bash
set -euo pipefail

ROOT=/home/bruce/kernel_build
IMPL="$ROOT/fx3_device_analysis/bringup-20261207/enforcing-fix/cdsp-boot"
SRC="$IMPL/src"
OUT="$IMPL/out"
WORK="$IMPL/work"
KERNEL_SRC="$ROOT/oneplus11_a16/kernel_platform/msm-kernel"
KERNEL_OUT="$ROOT/.kernel-sources/e5d9-v8-kernel-out"
CLANG_BIN="$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"

mkdir -p "$OUT" "$WORK"
rm -f "$SRC"/*.ko "$SRC"/*.o "$SRC"/*.mod "$SRC"/*.mod.c "$SRC"/.*.cmd \
      "$SRC"/modules.order "$SRC"/Module.symvers

export PATH="$CLANG_BIN:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

make -C "$KERNEL_SRC" -j8 V=1 M="$SRC" \
    O="$KERNEL_OUT" \
    CONFIG_ARCH_KONA=y CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y \
    modules 2>&1 | tee "$WORK/build.log"

cp "$SRC/fx3_cdsp_boot.ko" "$OUT/fx3_cdsp_boot.ko"
llvm-strip --strip-debug "$OUT/fx3_cdsp_boot.ko"

echo "built: $OUT/fx3_cdsp_boot.ko"
