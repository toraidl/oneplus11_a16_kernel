#!/usr/bin/env bash
# Build msm_kgsl.ko (graphics-kernel, a650, CONFIG_ARCH_KONA) against the
# E5BH/E5AV vendor Kbuild env (UTS_RELEASE 5.15.197-g8b939bbf6d30-dirty) with:
#   0001-kgsl-e5b-provider-stubs.patch
#   0002-kgsl-e5bm-stage-probe.patch
set -euo pipefail
D=$(cd -- "$(dirname -- "$0")/.." && pwd)
F=$(dirname "$D")
B=$F/review-r47-qseecom-module-20261201
P=$(dirname "$F")/oneplus11_a16/kernel_platform
G=$(dirname "$F")/oneplus11_a16/vendor/qcom/opensource/graphics-kernel
O=$F/review-e5av-hwc-first-commit-20261202/work/vendor-out
K=$P/msm-kernel
S=$D/work/graphics-kernel

export PATH="$P/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

mkdir -p "$D/work" "$D/logs" "$D/patches"
rm -rf "$S"
cp -a "$G" "$S"
patch -p1 -d "$S" < "$D/patches/0001-kgsl-e5b-provider-stubs.patch"
patch -p1 -d "$S" < "$D/patches/0002-kgsl-e5bm-stage-probe.patch"

peer="$B/qcom-scm.Module.symvers $B/qseecom.Module.symvers $B/work/peer-only.Module.symvers"
make -C "$K" O="$O" -j12 M="$S" KBUILD_EXTRA_SYMBOLS="$peer" \
     CONFIG_ARCH_KONA=y KERNEL_SRC="$K" modules

cp "$S/msm_kgsl.ko" "$D/work/msm_kgsl.ko"
sha256sum "$D/work/msm_kgsl.ko"
modinfo "$D/work/msm_kgsl.ko" | grep -E "^(name|vermagic|depends|alias|scmversion|parm):"
