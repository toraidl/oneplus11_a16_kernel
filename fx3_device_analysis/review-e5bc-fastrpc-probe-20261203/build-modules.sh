#!/usr/bin/env bash
set -euo pipefail
C=$(cd "$(dirname "$0")" && pwd)
R=$(dirname "$C")
P=$(dirname "$R")/oneplus11_a16/kernel_platform
K=$R/review-e5aw-dmaheap-20261202/kernel
A=$R/review-e5ba-fastrpc-20261203
AY=$R/review-e5ay-fastrpc-bright-20261203
DONOR=$R/review-e5at-cold-post-on-20261202/work/vendor-out
SRC=$R/reserve5-writer-offline/build/msm-kernel-source
OUT=$C/work/vendor-out
MOD=$C/work/mod-build
mkdir -p "$MOD" "$C/modules" "$C/logs"
if [[ ! -d $OUT ]]; then cp -a --reflink=auto "$DONOR" "$OUT"; fi
cp "$SRC/drivers/remoteproc/"{qcom_q6v5_pas,qcom_q6v5}.c "$MOD/"
cp "$C/src/Kbuild" "$C/src/fx3-probe-diag.h" "$MOD/"
patch -d "$MOD" --fuzz=0 -p1 < "$A/src/qcom_q6v5_pas.c.patch"
for file in "$C/src/"*.patch; do patch -d "$MOD" --fuzz=0 -p1 < "$file"; done
cp "$K/Module.symvers" "$OUT/Module.symvers"
awk -F '\t' 'NR==FNR { seen[$2]=1; next }
     !seen[$2]++ && $3 !~ /^(qcom_q6v5|qcom_q6v5_pas)$/ {
         if (NF == 4) print $0 "\t"; else print
     }' \
    "$OUT/Module.symvers" "$AY/modules/extra.symvers" > "$MOD/peer.Module.symvers"
export PATH="$P/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
make -C "$P/msm-kernel" O="$OUT" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
    CROSS_COMPILE=aarch64-linux-gnu- M="$MOD" \
    KBUILD_EXTRA_SYMBOLS="$MOD/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$C/logs/module-build.log"
cp "$MOD/qcom_q6v5_pas.ko" "$MOD/qcom_q6v5.ko" "$C/modules/"
