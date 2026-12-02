#!/usr/bin/env bash
set -euo pipefail
A=$(cd "$(dirname "$0")" && pwd)
R=$(dirname "$A")
P=$(dirname "$R")/oneplus11_a16/kernel_platform
K=$R/review-e5aw-dmaheap-20261202/kernel
DONOR=$R/review-e5at-cold-post-on-20261202/work/vendor-out
AY=$R/review-e5ay-fastrpc-bright-20261203
SRC=$R/reserve5-writer-offline/build/msm-kernel-source
OUT=$A/work/vendor-out
MOD=$A/work/mod-build
mkdir -p "$MOD" "$A/modules" "$A/logs"
if [[ ! -d $OUT ]]; then cp -a --reflink=auto "$DONOR" "$OUT"; fi
cp "$SRC/drivers/remoteproc/qcom_q6v5_pas.c" "$SRC/drivers/char/"adsprpc{,_rpmsg,_compat}.c "$MOD/"
cp "$A/src/Kbuild" "$MOD/"
for file in "$A/src/"*.patch; do patch -d "$MOD" --fuzz=0 -p1 < "$file"; done
cp "$K/Module.symvers" "$OUT/Module.symvers"
awk -F '\t' 'NR==FNR { seen[$2]=1; next }
     !seen[$2]++ && $3 !~ /^(frpc_adsprpc|qcom_q6v5_pas)$/ {print $0 (NF==4 ? "\t" : "")}' \
    "$OUT/Module.symvers" "$AY/modules/extra.symvers" > "$MOD/peer.Module.symvers"
export PATH="$P/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
make -C "$P/msm-kernel" O="$OUT" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
    CROSS_COMPILE=aarch64-linux-gnu- M="$MOD" \
    KBUILD_EXTRA_SYMBOLS="$MOD/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$A/logs/module-build.log"
cp "$MOD/qcom_q6v5_pas.ko" "$MOD/frpc-adsprpc.ko" "$A/modules/"
