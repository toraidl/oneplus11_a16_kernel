#!/usr/bin/env bash
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
platform=$(dirname "$analysis")/oneplus11_a16/kernel_platform
kernel=$platform/msm-kernel
base=$analysis/review-e5bf-fastrpc-start-20261203
out=$review/work/vendor-out
modules=$review/work/apr-build
mkdir -p "$modules" "$review/modules" "$review/logs"
if [[ ! -d $out ]]; then
    cp -a --reflink=auto "$base/work/vendor-out" "$out"
fi
cp "$kernel/drivers/soc/qcom/apr.c" "$modules/"
cp "$kernel/sound/soc/qcom/qdsp6/"{q6core,q6dsp-common,q6afe,q6adm,q6asm}.{h,c} "$modules/"
cp "$kernel/sound/soc/qcom/qdsp6/q6dsp-errno.h" "$modules/"
cp "$review/src/Kbuild" "$modules/"
patch --fuzz=0 -d "$modules" -p1 < "$review/src/apr-q6core.patch"
awk -F '\t' 'NR==FNR { seen[$2]=1; next }
    !seen[$2]++ && NF>=4 { if (NF==4) print $0 "\t"; else print }' \
    "$out/Module.symvers" "$analysis/review-e5ay-fastrpc-bright-20261203/modules/extra.symvers" \
    > "$modules/peer.Module.symvers"
export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
make -C "$kernel" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
    CROSS_COMPILE=aarch64-linux-gnu- M="$modules" \
    KBUILD_EXTRA_SYMBOLS="$modules/peer.Module.symvers" -j6 modules \
    2>&1 | tee "$review/logs/module-build.log"
cp "$modules/"{qcom_apr,q6core,q6dsp-common,q6afe,q6adm,q6asm}.ko "$review/modules/"
