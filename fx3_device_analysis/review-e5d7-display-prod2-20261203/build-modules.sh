#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"

D=$(pwd)
R=$(dirname "$D")
ROOT=$(dirname "$R")
PLATFORM="$ROOT/oneplus11_a16/kernel_platform"
GPU_SOURCE="$(dirname "$PLATFORM")/vendor/qcom/opensource/graphics-kernel"
KERNEL="$PLATFORM/msm-kernel"
FROZEN_OUT="$R/review-e5av-hwc-first-commit-20261202/work/vendor-out"
SYMVERS_ROOT="$R/review-r47-qseecom-module-20261201"
E5BT="$R/review-e5bt-kgsl-securefix-20261203"
WORK="$D/work"
OUTPUT="$WORK/vendor-out"
GPU="$WORK/graphics-kernel"
TMP="$WORK/tmp"

export PATH="$PLATFORM/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
export TMPDIR="$TMP"

mkdir -p "$TMP" "$D/logs"
rm -rf -- "$OUTPUT" "$GPU"
cp -a --reflink=auto "$FROZEN_OUT" "$OUTPUT"
cp -a "$GPU_SOURCE" "$GPU"

printf -- "-g061cc52c27d3\n" > "$GPU/.scmversion"

for patch_file in "$E5BT"/patches/000[1-4]-*.patch; do
    patch --batch --fuzz=0 -p1 -d "$GPU" < "$patch_file"
done
patch --batch --fuzz=0 -p1 -d "$GPU" < "$D/patches/0006-kgsl-e5d0-stop0.patch"
patch --batch --fuzz=0 -p1 -d "$GPU" < "$D/patches/0007-kgsl-e5d6-apriv-removal.patch"
patch --batch --fuzz=0 -p1 -d "$GPU" < "$D/patches/0008-kgsl-e5d7-postamble-protect.patch"

awk -F '\t' '$3 != "drivers/firmware/qcom-scm" && $3 != "drivers/soc/qcom/secure_buffer"' \
    "$SYMVERS_ROOT/work/peer-only.Module.symvers" > "$WORK/provider-peers.symvers"
peer="$SYMVERS_ROOT/qcom-scm.Module.symvers $SYMVERS_ROOT/qseecom.Module.symvers $WORK/provider-peers.symvers"
secure_buffer_symvers="$E5BT/work/secure-buffer/Module.symvers"

make -C "$KERNEL" O="$OUTPUT" -j12 M="$GPU" \
    KBUILD_EXTRA_SYMBOLS="$peer $secure_buffer_symvers" \
    CONFIG_ARCH_KONA=y KERNEL_SRC="$KERNEL" modules

cp "$GPU/msm_kgsl.ko" "$WORK/msm_kgsl.ko"
sha256sum "$WORK/msm_kgsl.ko"
modinfo "$WORK/msm_kgsl.ko" | rg '^(name|vermagic|depends|alias|scmversion|parm):'
