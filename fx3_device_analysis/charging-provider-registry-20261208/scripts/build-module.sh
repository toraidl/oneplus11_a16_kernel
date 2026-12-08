#!/usr/bin/env bash
# Strict external Kbuild for the Phase 4.1 registry.  The authoritative
# kernel source/output are mounted read-only with bubblewrap; only this
# delivery directory is writable.  No device, insertion, packaging, key copy,
# or shared-tree edit is performed.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
src=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/e5-src
out=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu
clangbin=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
scratch="$here/artifacts/module-scratch"

printf '%s  %s\n' \
  6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5 "$out/arch/arm64/boot/Image" \
  b845bd3f76719b789027cbc75c4044914adc1ed0c684841c66c52982823f6d01 "$out/.config" \
  88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3 "$out/Module.symvers" | sha256sum -c -

test "$(cat "$out/include/config/kernel.release")" = 5.15.197-o-g5f6c469e916c-dirty
rm -rf "$scratch"
mkdir -p "$scratch"
cp -p "$here/module/Makefile" "$here/module/fx3_provider_registry.c" \
  "$here/module/fx3_provider_registry.h" "$scratch/"

export PATH="$clangbin:$PATH"
printf '+ clang --version\n'
clang --version | sed -n '1,2p'
printf '+ ld.lld --version\n'
ld.lld --version | sed -n '1,2p'
printf '+ make -C %s O=%s M=%s ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- V=1 -j12 modules\n' "$src" "$out" "$scratch"
bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp \
  --bind "$here" "$here" \
  --setenv PATH "$PATH" \
  /usr/bin/make -C "$src" O="$out" M="$scratch" \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  V=1 -j12 modules
