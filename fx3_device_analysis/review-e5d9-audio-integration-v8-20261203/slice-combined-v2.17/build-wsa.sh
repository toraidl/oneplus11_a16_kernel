#!/usr/bin/env bash
# Build the staged v2.17 wsa_macro_dlkm.ko against the pinned E5 tree.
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
  2>&1 | tee "$here/logs/strict-modules-build-v217.log"
! rg -q 'ERROR: modpost|undefined!' "$here/logs/strict-modules-build-v217.log"
rg -q 'MODPOST .*Module.symvers' "$here/logs/strict-modules-build-v217.log"

EXPECTED_VM='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
[[ $(modinfo -F vermagic "$W/asoc/codecs/bolero/wsa_macro_dlkm.ko") == "$EXPECTED_VM" ]]
[[ $(modinfo -F depends "$W/asoc/codecs/bolero/wsa_macro_dlkm.ko") == 'bolero_cdc_dlkm,swr_ctrl_dlkm,wcd_core_dlkm' ]]
cp "$W/asoc/codecs/bolero/wsa_macro_dlkm.ko" "$here/ko/wsa_macro_dlkm.ko"
echo "v2.17 wsa_macro_dlkm.ko build done; staged ko/wsa_macro_dlkm.ko only"
