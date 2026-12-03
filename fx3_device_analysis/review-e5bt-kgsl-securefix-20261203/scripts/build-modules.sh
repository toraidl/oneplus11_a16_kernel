#!/usr/bin/env bash
# Rebuild only the two external modules in an isolated copy of E5BS Kbuild.
set -euo pipefail
D=$(cd -- "$(dirname -- "$0")/.." && pwd)
F=$(dirname "$D")
P=$(dirname "$F")/oneplus11_a16/kernel_platform
G=$(dirname "$P")/vendor/qcom/opensource/graphics-kernel
K=$P/msm-kernel
FROZEN_OUT=$F/review-e5av-hwc-first-commit-20261202/work/vendor-out
SYMVERS=$F/review-r47-qseecom-module-20261201
W=$D/work
O=$W/vendor-out
GPU=$W/graphics-kernel
SEC=$W/secure-buffer
export PATH="$P/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
export TMPDIR="$W/tmp"

mkdir -p "$W" "$D/logs" "$TMPDIR"
rm -rf -- "$O" "$GPU" "$SEC"
cp -a --reflink=auto "$FROZEN_OUT" "$O"
cp -a "$G" "$GPU"
mkdir "$SEC"
cp "$K/drivers/soc/qcom/"{secure_buffer.c,trace_secure_buffer.h} "$SEC"
printf 'obj-m += secure_buffer.o\n' > "$SEC/Kbuild"

for patch in "$D"/patches/000[1-4]-*.patch; do
    patch --batch --fuzz=0 -p1 -d "$GPU" < "$patch"
done
patch --batch --fuzz=0 -p1 -d "$SEC" < "$D/patches/0005-secure-buffer-kona-device.patch"

# Use the frozen peers, substituting the packed SCM symbol versions explicitly.
awk -F '\t' '$3 != "drivers/firmware/qcom-scm" && $3 != "drivers/soc/qcom/secure_buffer"' \
    "$SYMVERS/work/peer-only.Module.symvers" > "$W/provider-peers.symvers"
peer="$SYMVERS/qcom-scm.Module.symvers $SYMVERS/qseecom.Module.symvers $W/provider-peers.symvers"
make -C "$K" O="$O" -j12 M="$SEC" KBUILD_EXTRA_SYMBOLS="$peer" modules
make -C "$K" O="$O" -j12 M="$GPU" KBUILD_EXTRA_SYMBOLS="$peer $SEC/Module.symvers" \
    CONFIG_ARCH_KONA=y KERNEL_SRC="$K" modules

for module in "$SEC/secure_buffer.ko" "$GPU/msm_kgsl.ko"; do
    cp "$module" "$W/"
    sha256sum "$module"
    modinfo "$module" | rg '^(name|vermagic|depends|alias|scmversion|parm):'
done
