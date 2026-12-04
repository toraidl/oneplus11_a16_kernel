#!/usr/bin/env bash
# Build the staged Bolero and SoundWire master modules against the pinned E5 tree.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
K=${K:-/tmp/e5d9-v8-kernel-out}
W="$here/work/source"
PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
export PATH
[[ $(sha256sum "$K/vmlinux" | cut -d' ' -f1) == e301aa127094b0c4226f* ]] || { echo "pinned vmlinux drift" >&2; exit 1; }
mkdir -p logs ko
make -C "$K" M="$W" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  CONFIG_ARCH_KONA=y MODNAME=audio AUDIO_ROOT="$W" TARGET_BUILD_VARIANT=user \
  KCFLAGS='-ferror-limit=0 -Werror -DOPLUS_ARCH_EXTENDS' \
  KBUILD_EXTRA_SYMBOLS="$W/e5-provider.symvers.v2" -j12 clean >/dev/null
rm -f "$W/Module.symvers"
make -C "$K" M="$W" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  CONFIG_ARCH_KONA=y MODNAME=audio AUDIO_ROOT="$W" TARGET_BUILD_VARIANT=user \
  KCFLAGS='-ferror-limit=0 -Werror -DOPLUS_ARCH_EXTENDS' \
  KBUILD_EXTRA_SYMBOLS="$W/e5-provider.symvers.v2" -k -j12 --output-sync=target modules \
  2>&1 | tee "$here/logs/strict-modules-build-v213.log"
! rg -q 'ERROR: modpost|undefined!' "$here/logs/strict-modules-build-v213.log"
rg -q 'MODPOST .*Module.symvers' "$here/logs/strict-modules-build-v213.log"
[[ $(modinfo -F vermagic "$W/asoc/codecs/bolero/bolero_cdc_dlkm.ko") == '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' ]]
[[ $(modinfo -F depends "$W/asoc/codecs/bolero/bolero_cdc_dlkm.ko") == 'snd_event_dlkm,q6_dlkm' ]]
[[ $(modinfo -F vermagic "$W/soc/swr_ctrl_dlkm.ko") == '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' ]]
cp "$W/asoc/codecs/bolero/bolero_cdc_dlkm.ko" "$here/ko/bolero_cdc_dlkm.ko"
cp "$W/soc/swr_ctrl_dlkm.ko" "$here/ko/swr_ctrl_dlkm.ko"
echo "v2.13 modules build done; staged ko/bolero_cdc_dlkm.ko and ko/swr_ctrl_dlkm.ko only"
