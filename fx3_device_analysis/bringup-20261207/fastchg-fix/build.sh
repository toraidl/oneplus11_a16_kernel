#!/usr/bin/env bash
set -euo pipefail

ROOT=/home/bruce/kernel_build
IMPL="$ROOT/fx3_device_analysis/bringup-20261207/fastchg-fix"
SRC="$IMPL/src"
USBPD_SRC="$IMPL/usbpd-src"
OUT="$IMPL/out"
WORK="$IMPL/work"
KERNEL_SRC="$ROOT/oneplus11_a16/kernel_platform/msm-kernel"
KERNEL_OUT="$ROOT/.kernel-sources/e5d9-v8-kernel-out"
EXTRA_SYMVERS="$ROOT/fx3_device_analysis/bringup-20261207/all-exports.symvers"
CLANG_BIN="$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"

mkdir -p "$OUT" "$WORK"

export PATH="$CLANG_BIN:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

# 1. Build primary vendor module: fx3_fastchg.ko (zero peer module dependencies)
rm -f "$SRC"/*.ko "$SRC"/*.o "$SRC"/*.mod "$SRC"/*.mod.c "$SRC"/.*.cmd \
      "$SRC"/modules.order "$SRC"/Module.symvers "$SRC"/*.usyms

make -C "$KERNEL_SRC" -j4 V=1 M="$SRC" \
    O="$KERNEL_OUT" \
    CONFIG_ARCH_KONA=y CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y \
    modules 2>&1 | tee "$WORK/build-fx3-fastchg.log"

cp "$SRC/fx3_fastchg.ko" "$OUT/fx3_fastchg.ko"
llvm-strip --strip-debug "$OUT/fx3_fastchg.ko"
echo "built: $OUT/fx3_fastchg.ko"

# 2. Build optional boot-ramdisk USB-PD bounded-current upgrade: usbpd.ko
rm -f "$USBPD_SRC"/*.ko "$USBPD_SRC"/*.o "$USBPD_SRC"/*.mod "$USBPD_SRC"/*.mod.c \
      "$USBPD_SRC"/.*.cmd "$USBPD_SRC"/modules.order "$USBPD_SRC"/Module.symvers \
      "$USBPD_SRC"/*.usyms

make -C "$KERNEL_SRC" -j4 V=1 M="$USBPD_SRC" \
    O="$KERNEL_OUT" \
    KBUILD_EXTRA_SYMBOLS="$EXTRA_SYMVERS" \
    CONFIG_ARCH_KONA=y CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y \
    modules 2>&1 | tee "$WORK/build-usbpd.log"

cp "$USBPD_SRC/usbpd.ko" "$OUT/usbpd.ko"
llvm-strip --strip-debug "$OUT/usbpd.ko"
echo "built: $OUT/usbpd.ko"
