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

# NOTE: the environment's GNU patch 2.8 rejects even exact hunks with
# --fuzz=0 (verified with a trivial exact patch), while git apply rejects
# the E5BT patches' `diff -ruN` headers. So: E5BT legacy patches go through
# GNU patch (default fuzz; identical to the E5D8-proven result), and the
# E5D9 stack (plain ---/+++ headers) goes through git apply (strict,
# exact-match, no fuzz).
for patch_file in "$E5BT"/patches/000[1-4]-*.patch; do
    patch --batch -p1 -d "$GPU" < "$patch_file"
done
for patch_file in "$D"/patches/000[6-9]-*.patch "$D"/patches/001[0-1]-*.patch; do
    git -C "$GPU" apply -p1 --whitespace=nowarn < "$patch_file"
done

# provider-peers.symvers was derived in E5D8 by filtering
# review-r47-qseecom-module-20261201/work/peer-only.Module.symvers
# (ramdisk peer modules minus scm/secure_buffer). That work/ dir has since
# been reclaimed; the committed r47 top-level symvers are unchanged, so copy
# E5D8's byte-identical derived output instead of regenerating it.
cp "$R/review-e5d8-display-no-preempt-20261203/work/provider-peers.symvers" \
    "$WORK/provider-peers.symvers"
peer="$SYMVERS_ROOT/qcom-scm.Module.symvers $SYMVERS_ROOT/qseecom.Module.symvers $WORK/provider-peers.symvers"
secure_buffer_symvers="$E5BT/work/secure-buffer/Module.symvers"

make -C "$KERNEL" O="$OUTPUT" -j12 M="$GPU" \
    KBUILD_EXTRA_SYMBOLS="$peer $secure_buffer_symvers" \
    CONFIG_ARCH_KONA=y KERNEL_SRC="$KERNEL" modules

cp "$GPU/msm_kgsl.ko" "$WORK/msm_kgsl.ko"
sha256sum "$WORK/msm_kgsl.ko"
modinfo "$WORK/msm_kgsl.ko" | rg '^(name|vermagic|depends|alias|scmversion|parm):'
