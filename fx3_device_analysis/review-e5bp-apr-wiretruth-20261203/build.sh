#!/usr/bin/env bash
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
platform=$(dirname "$analysis")/oneplus11_a16/kernel_platform
bn=$analysis/review-e5bn-fastrpc-pd-20261203
bh=$analysis/review-e5bh-kona-audio-20261203
ba=$analysis/review-e5ba-fastrpc-20261203
out=$review/work/vendor-out
modules=$review/work/module-build
mkdir -p "$modules" "$review/modules" "$review/logs"
if [[ ! -d $out ]]; then
    cp -a --reflink=auto "$ba/vendor-out" "$out"
fi

# Start from the exact post-E5BN diagnostic module sources and E5BH APR source.
cp "$bn/work/module-build/"{adsprpc,adsprpc_rpmsg,adsprpc_compat}.c "$modules/"
cp "$bn/work/module-build/q6core.c" "$bn/work/module-build/q6core.h" \
   "$bn/work/module-build/q6dsp-errno.h" "$modules/"
cp "$bh/work/apr-build/apr.c" "$modules/"
for name in apr q6core adsprpc; do
    patch --fuzz=0 -d "$modules" -p1 < "$review/src/$name-e5bp.patch"
done
cp "$bn/work/module-build/peer.Module.symvers" "$modules/"
cat > "$modules/Kbuild" <<'KBUILD'
obj-m += qcom_apr.o frpc-adsprpc.o q6core.o
qcom_apr-y := apr.o
frpc-adsprpc-y := adsprpc.o adsprpc_rpmsg.o
frpc-adsprpc-$(CONFIG_COMPAT) += adsprpc_compat.o
ccflags-y += -I$(srctree)/drivers/remoteproc -I$(srctree)/drivers/char
KBUILD
export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
make -C "$platform/msm-kernel" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
    CROSS_COMPILE=aarch64-linux-gnu- M="$modules" \
    KBUILD_EXTRA_SYMBOLS="$modules/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/module-build.log"
for path in .config Module.symvers include/config/kernel.release include/generated/autoconf.h; do
    cmp "$ba/work/vendor-out/$path" "$out/$path"
    cmp "$bh/work/vendor-out/$path" "$out/$path"
done
cp "$modules/"{qcom_apr,frpc-adsprpc,q6core}.ko "$review/modules/"
