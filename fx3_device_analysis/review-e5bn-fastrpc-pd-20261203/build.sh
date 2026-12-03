#!/usr/bin/env bash
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
platform=$(dirname "$analysis")/oneplus11_a16/kernel_platform
ba=$analysis/review-e5ba-fastrpc-20261203/work
bh=$analysis/review-e5bh-kona-audio-20261203/work
bk=$analysis/review-e5bk-q6-retry-20261203
out=$review/work/vendor-out
modules=$review/work/module-build
mkdir -p "$modules" "$review/modules" "$review/logs"
if [[ ! -d $out ]]; then
    cp -a --reflink=auto "$ba/vendor-out" "$out"
fi

cp "$ba/mod-build/"{adsprpc,adsprpc_rpmsg,adsprpc_compat}.c "$modules/"
cp "$bk/src/q6core.c" "$bh/apr-build/"{q6core.h,q6dsp-errno.h} "$modules/"
for name in adsprpc q6core; do
    patch --fuzz=0 -d "$modules" -p1 < "$review/src/$name.patch"
done
cp "$ba/mod-build/peer.Module.symvers" "$modules/"
awk -F '\t' '$3 ~ /\/qcom_apr$/' "$bh/apr-build/Module.symvers" \
    >> "$modules/peer.Module.symvers"
cat > "$modules/Kbuild" <<'EOF'
obj-m += frpc-adsprpc.o q6core.o
frpc-adsprpc-y := adsprpc.o adsprpc_rpmsg.o
frpc-adsprpc-$(CONFIG_COMPAT) += adsprpc_compat.o
ccflags-y += -I$(srctree)/drivers/remoteproc -I$(srctree)/drivers/char
EOF
export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
make -C "$platform/msm-kernel" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
    CROSS_COMPILE=aarch64-linux-gnu- M="$modules" \
    KBUILD_EXTRA_SYMBOLS="$modules/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/module-build.log"
for path in .config Module.symvers include/config/kernel.release include/generated/autoconf.h; do
    cmp "$ba/vendor-out/$path" "$out/$path"
    cmp "$bh/vendor-out/$path" "$out/$path"
done
cp "$modules/"{frpc-adsprpc,q6core}.ko "$review/modules/"
