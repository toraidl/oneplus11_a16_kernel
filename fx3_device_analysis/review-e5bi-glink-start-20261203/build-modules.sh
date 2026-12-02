#!/usr/bin/env bash
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
platform=$(cd "$review/../../oneplus11_a16/kernel_platform" && pwd)
kernel=$platform/msm-kernel
kona=$platform/out/kona-thinlto
donor=$kona/msm-kernel
out=$review/work/kona-module-out
mixed=$review/work/peer-symbols
mkdir -p "$review/modules" "$review/logs" "$mixed"

# The in-tree single-target build rewrites modules.order and Module.symvers.
# Run it in an isolated copy of the prepared out tree.
if [[ ! -d $out ]]; then
    cp -a --reflink=auto "$donor" "$out"
fi
awk -F '\t' '$3 != "drivers/rpmsg/qcom_glink" &&
            $3 != "drivers/soc/qcom/glink_probe"' \
    "$donor/Module.symvers" > "$mixed/vmlinux.symvers"
ln -sfn "$kona/gki_kernel/dist/System.map" "$mixed/System.map"
ln -sfn "$kona/gki_kernel/dist/vmlinux" "$mixed/vmlinux"

export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$platform/prebuilts/kernel-build-tools/linux-x86/bin:$PATH"
sysroot=$platform/prebuilts/ndk-r23/toolchains/llvm/prebuilt/linux-x86_64/sysroot
export USERCFLAGS="--target=aarch64-linux-android31 --sysroot=$sysroot -Wno-unused-function "
export USERLDFLAGS="-fuse-ld=lld --rtlib=compiler-rt --target=aarch64-linux-android31 "
# Single .ko goals alone can reuse an old ThinLTO prelink in this Kbuild.
make -C "$kernel" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
    CROSS_COMPILE=aarch64-linux-gnu- KBUILD_MIXED_TREE="$mixed" V=1 -j4 \
    drivers/soc/qcom/glink_probe.lto.o drivers/rpmsg/qcom_glink.lto.o \
    drivers/soc/qcom/glink_probe.ko drivers/rpmsg/qcom_glink.ko \
    2>&1 | tee "$review/logs/module-build.log"

for path in .config include/config/auto.conf include/config/kernel.release \
        include/generated/autoconf.h include/generated/utsrelease.h; do
    cmp "$donor/$path" "$out/$path"
done
cp "$out/drivers/soc/qcom/glink_probe.ko" "$out/drivers/rpmsg/qcom_glink.ko" "$review/modules/"
