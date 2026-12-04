#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
K=${K:-/tmp/e5d9-v8-kernel-out}
W="$here/work/source"
PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
export PATH

# Force the external-module MODPOST pass without rebuilding the pinned kernel.
rm -f "$W/Module.symvers"
make -C "$K" M="$W" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
	CONFIG_ARCH_KONA=y MODNAME=audio AUDIO_ROOT="$W" TARGET_BUILD_VARIANT=user \
	KCFLAGS='-ferror-limit=0 -Werror -DOPLUS_ARCH_EXTENDS' \
	KBUILD_EXTRA_SYMBOLS="$W/e5-provider.symvers.v2" -k -j12 --output-sync=target modules \
	2>&1 | tee "$here/logs/strict-modules-build.log"
! rg -q 'ERROR: modpost|undefined!' "$here/logs/strict-modules-build.log"
rg -q 'MODPOST .*Module.symvers' "$here/logs/strict-modules-build.log"
[[ $(modinfo -F vermagic "$W/dsp/q6_dlkm.ko") == \
	'5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' ]]
cp "$W/dsp/q6_dlkm.ko" "$here/ko/q6_dlkm.ko"
printf '%s\n' 'Q6 module rebuild PASS; only ko/q6_dlkm.ko copied into package.'
