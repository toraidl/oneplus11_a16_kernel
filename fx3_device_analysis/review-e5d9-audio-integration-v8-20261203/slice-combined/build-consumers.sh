#!/usr/bin/env bash
# Rebuild the merge tree cohort strictly (no KBUILD_MODPOST_WARN) with the three FX3 stub providers
# declared via their own Module.symvers. max989xx is removed from the top-level Kbuild (see MERGE-SWE-REPORT).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
K=${K:-/tmp/e5d9-v8-kernel-out}
SRC=/tmp/opencode/port-merge-swe
W=${1:-/tmp/e5d9-v8-final-build}
P=${2:-/tmp/e5d9-v8-providers}
"$here/providers/build.sh" "$P"
rm -rf "$W"; mkdir -p "$W"
tar -C "$SRC" --exclude='*.o' --exclude='*.ko' --exclude='*.cmd' --exclude='*.lto.o' --exclude='*.mod' --exclude='*.mod.c' \
    --exclude='build-*.log' --exclude='Module.symvers' --exclude='modules.order' -cf - . | tar -C "$W" -xf -
sed -i 's# oppo/codecs/max989xx/##' "$W/Kbuild"
grep -q max989xx "$W/Kbuild" && { echo "max989xx still in Kbuild"; exit 1; }
# provider symvers: stock-kernel lines for symbols the E5 stubs do not recompute, E5-header CRCs for the MHI stubs
grep -v -e mhi_ "$SRC/e5-provider.symvers" > "$W/e5-provider.symvers"
cat "$P/Module.symvers" | grep -e mhi >> "$W/e5-provider.symvers"
PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
make -C "$K" M="$W" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  CONFIG_ARCH_KONA=y MODNAME=audio AUDIO_ROOT="$W" TARGET_BUILD_VARIANT=user \
  KCFLAGS='-ferror-limit=0 -Werror -DOPLUS_ARCH_EXTENDS' \
  KBUILD_EXTRA_SYMBOLS="$W/e5-provider.symvers" -k -j12 --output-sync=target modules
