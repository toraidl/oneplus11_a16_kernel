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
    cp -a --reflink=auto "$analysis/review-e5bp-apr-wiretruth-20261203/work/vendor-out" "$out"
fi

# Start from the exact post-E5BN diagnostic module sources and E5BH APR source.
cp "$bn/work/module-build/"{adsprpc,adsprpc_rpmsg,adsprpc_compat}.c "$modules/"
cp "$bn/work/module-build/q6core.c" "$bn/work/module-build/q6core.h" \
   "$bn/work/module-build/q6dsp-errno.h" "$modules/"
cp "$bh/work/apr-build/apr.c" "$modules/"
for name in apr q6core adsprpc; do
    patch --fuzz=0 -d "$modules" -p1 < "$review/src/$name-e5bp.patch"
done
patch --fuzz=0 -d "$modules" -p1 < "$review/src/adsprpc-e5bq.patch"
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
cp "$modules/frpc-adsprpc.ko" "$review/modules/"
cp "$analysis/review-e5bp-apr-wiretruth-20261203/modules/qcom_apr.ko" "$review/modules/"
cp "$analysis/review-e5bp-apr-wiretruth-20261203/modules/q6core.ko" "$review/modules/"


ndk=/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin
helper_base=$analysis/review-e5bf-fastrpc-start-20261203
helper_flags=(-static -O2 -Wall -Wextra -Werror -I "$analysis")
"$ndk/aarch64-linux-android35-clang" "${helper_flags[@]}" \
    "$helper_base/src/fx3-e5bf-start.c" -o "$review/work/rebuilt-e5bf-helper"
helper_bk=$analysis/review-e5bk-q6-retry-20261203
"$ndk/aarch64-linux-android35-clang" "${helper_flags[@]}" \
    "$helper_bk/src/fx3-e5bk-start.c" -o "$review/work/rebuilt-e5bk-helper"
cmp "$review/work/rebuilt-e5bk-helper" "$helper_bk/work/fx3-drm-test"
"$ndk/aarch64-linux-android35-clang" "${helper_flags[@]}" \
    "$review/src/fx3-e5bq-start.c" -o "$review/work/fx3-drm-test"
sha256sum "$review/modules/qcom_apr.ko" "$review/modules/q6core.ko" "$review/modules/frpc-adsprpc.ko" "$review/work/fx3-drm-test" | tee "$review/logs/build-hashes.txt"
