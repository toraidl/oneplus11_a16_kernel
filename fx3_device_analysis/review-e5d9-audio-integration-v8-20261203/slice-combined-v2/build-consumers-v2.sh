#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
K=${K:-/tmp/e5d9-v8-kernel-out}
W="$here/work/source"
P="$here/work/providers-build"
mkdir -p "$here/logs" "$P"
! grep -q max989xx "$W/Kbuild"
sha256sum "$K/vmlinux" | tee "$here/logs/vmlinux-pin.txt"
[ "$(sha256sum "$K/vmlinux" | cut -d' ' -f1)" = e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92 ]
"$here/providers/build.sh" "$P" 2>&1 | tee "$here/logs/providers-build.log"
grep -v -e mhi_ "$W/e5-provider.symvers" > "$W/e5-provider.symvers.v2"
grep -e mhi "$P/Module.symvers" >> "$W/e5-provider.symvers.v2"
PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
make -C "$K" M="$W" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  CONFIG_ARCH_KONA=y MODNAME=audio AUDIO_ROOT="$W" TARGET_BUILD_VARIANT=user \
  KCFLAGS='-ferror-limit=0 -Werror -DOPLUS_ARCH_EXTENDS' \
  KBUILD_EXTRA_SYMBOLS="$W/e5-provider.symvers.v2" -k -j12 --output-sync=target modules \
  2>&1 | tee "$here/logs/strict-modules-build.log"
set -o pipefail
while IFS= read -r name; do
  case "$name" in mhi.ko|boot_mode.ko|touchpanel_common_driver.ko) continue ;; esac
  src=$(find "$W" -type f -name "$name" -print -quit)
  [ -n "$src" ] || { echo "missing rebuilt $name" >&2; exit 1; }
  cp "$src" "$here/ko/$name"
done < <(find "$here/ko" -maxdepth 1 -name '*.ko' -printf '%f\n' | sort)
cp "$P/mhi.ko" "$P/boot_mode.ko" "$P/touchpanel_common_driver.ko" "$here/ko/"
