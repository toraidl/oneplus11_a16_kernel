#!/usr/bin/env bash
# Build the boot-38 msm_drm.ko from the preserved E5AT source + ADFR/cont-splash
# patches + the boot-38 brightness and pre-switch fixes.
set -euo pipefail

ROOT=/home/bruce/kernel_build
IMPL="$ROOT/fx3_device_analysis/bringup-20261207/boot38-brightness"
WORK="$IMPL/work"
REF_BASE="$ROOT/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/work/ref-baseline"
ADFR_PATCHES="$ROOT/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/patches"
LOCAL_PATCHES="$IMPL/patches"
KERNEL_SRC="$ROOT/oneplus11_a16/kernel_platform/msm-kernel"
KERNEL_OUT="$ROOT/.kernel-sources/e5d9-v8-kernel-out"
CLANG_BIN="$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"
EXPORTS="$ROOT/fx3_device_analysis/bringup-20261207/all-exports.symvers"
BUILD_SRC="$WORK/build-source/display-drivers"
MOD_SRC="$BUILD_SRC/msm"

mkdir -p "$WORK" "$IMPL/out"

rm -rf "$WORK/build-source"
mkdir -p "$WORK/build-source"
cp -a "$REF_BASE" "$BUILD_SRC"

(
  cd "$BUILD_SRC"
  patch --fuzz=0 -p1 < "$ADFR_PATCHES/0004-display-oplus-adfr-config.patch"
  patch --fuzz=0 -p1 < "$ADFR_PATCHES/0005-kona-5.15-adfr-build-and-pinctrl-fixes.patch"
  patch --fuzz=0 -p1 < "$LOCAL_PATCHES/0006-brightness-fallback.patch"
  patch --fuzz=0 -p1 < "$LOCAL_PATCHES/0007-adfr-pre-switch-dms.patch"
)

export PATH="$CLANG_BIN:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

set +e
make -C "$KERNEL_SRC" -j8 V=1 M="$MOD_SRC" \
  KBUILD_EXTRA_SYMBOLS="$EXPORTS" CONFIG_ARCH_KONA=y \
  CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y \
  DISPLAY_ROOT="$BUILD_SRC" KERNEL_SRC="$KERNEL_SRC" \
  O="$KERNEL_OUT" modules > "$WORK/build.log" 2>&1
rc=$?
set -e
if [ "$rc" -ne 0 ]; then
  echo "build failed rc=$rc" >&2
  tail -60 "$WORK/build.log" >&2
  exit "$rc"
fi

cp "$MOD_SRC/msm_drm.ko" "$WORK/msm_drm.unstripped.ko"
cp "$MOD_SRC/Module.symvers" "$WORK/candidate.Module.symvers"
cp "$WORK/build.log" "$IMPL/build.log"
cp "$MOD_SRC/msm_drm.ko" "$IMPL/out/msm_drm.ko"
llvm-strip --strip-debug "$IMPL/out/msm_drm.ko"

# Keep a byte-exact copy of the boot-37 module for ABI comparison.
cp "$ROOT/fx3_device_analysis/bringup-20261207/boot37-adfr/work/readback/msm_drm.ko" \
   "$WORK/boot37-msm_drm-reference.ko"

python3 "$IMPL/verify-module.py"
