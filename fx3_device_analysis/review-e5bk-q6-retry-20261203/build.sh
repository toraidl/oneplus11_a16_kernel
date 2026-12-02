#!/usr/bin/env bash
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
platform=$(dirname "$analysis")/oneplus11_a16/kernel_platform
base=$analysis/review-e5bh-kona-audio-20261203
donor=$base/work/vendor-out
out=$review/work/vendor-out
modules=$review/work/q6-build
mkdir -p "$modules" "$review/modules" "$review/logs"
if [[ ! -d $out ]]; then
    cp -a --reflink=auto "$donor" "$out"
fi

cp "$review/src/q6core.c" "$modules/"
cp "$base/work/apr-build/"{q6core.h,q6dsp-errno.h,peer.Module.symvers} "$modules/"
printf 'obj-m := q6core.o\n' > "$modules/Kbuild"
# APR was built beside q6core in E5BH. Supply its unchanged exports as peers.
awk -F '\t' '$3 ~ /\/qcom_apr$/' "$base/work/apr-build/Module.symvers" \
    >> "$modules/peer.Module.symvers"
export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
make -C "$platform/msm-kernel" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
    CROSS_COMPILE=aarch64-linux-gnu- M="$modules" \
    KBUILD_EXTRA_SYMBOLS="$modules/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/module-build.log"
for path in .config Module.symvers include/config/kernel.release include/generated/autoconf.h; do
    cmp "$donor/$path" "$out/$path"
done
cp "$modules/q6core.ko" "$review/modules/"

ndk=/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin
helper_base=$analysis/review-e5bf-fastrpc-start-20261203
helper_flags=(-static -O2 -Wall -Wextra -Werror -I "$analysis")
"$ndk/aarch64-linux-android35-clang" "${helper_flags[@]}" \
    "$helper_base/src/fx3-e5bf-start.c" -o "$review/work/rebuilt-e5bf-helper"
cmp "$review/work/rebuilt-e5bf-helper" "$helper_base/work/fx3-drm-test"
"$ndk/aarch64-linux-android35-clang" "${helper_flags[@]}" \
    "$review/src/fx3-e5bk-start.c" -o "$review/work/fx3-drm-test"
