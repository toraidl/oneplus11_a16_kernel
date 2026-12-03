#!/usr/bin/env bash
set -euo pipefail
d=$(cd -- "$(dirname -- "$0")/.." && pwd)
analysis=$(dirname "$d")
platform=$(dirname "$analysis")/oneplus11_a16/kernel_platform
source_dir=$(dirname "$analysis")/oneplus11_a16/vendor/qcom/opensource/graphics-kernel
out="$analysis/review-e5av-hwc-first-commit-20261202/work/vendor-out"
tee="$analysis/review-r47-qseecom-module-20261201"

export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

mkdir -p "$d/work"
build=$(mktemp -d "$d/work/kgsl-build.XXXXXX")
cp -a "$source_dir/." "$build/"
for patch_file in "$d"/patches/*.patch; do
    patch --batch --fuzz=0 -p1 -d "$build" < "$patch_file"
done

peer="$tee/qcom-scm.Module.symvers $tee/qseecom.Module.symvers $tee/work/peer-only.Module.symvers"
make -C "$platform/msm-kernel" O="$out" -j12 M="$build" KBUILD_EXTRA_SYMBOLS="$peer" \
    CONFIG_ARCH_KONA=y KERNEL_SRC="$platform/msm-kernel" modules
cp "$build/msm_kgsl.ko" "$d/work/msm_kgsl.ko"
