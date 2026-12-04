#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMMON="$HERE/common"
OUT="${OUT:-/tmp/e5-ksu-out}"
TOOLCHAIN="${TOOLCHAIN:-/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin}"
EXPECTED_HEAD=5f6c469e916c0443b3336eb8108554c2414e9a31
EXPECTED_BAKASU=1bb23a222b05ee052276c93af33c7fcc4df5e119
EXPECTED_RELEASE=5.15.197-o-g5f6c469e916c-dirty
EXPECTED_DTB_SHA256=82692728441a1a0b0623098960dbb0e0e670b6f588d440feda801b9221651700

[[ "$(git -C "$COMMON" rev-parse HEAD)" == "$EXPECTED_HEAD" ]]
[[ "$(git -C "$HERE/BakaSU" rev-parse HEAD)" == "$EXPECTED_BAKASU" ]]
[[ -x "$TOOLCHAIN/clang" ]]
[[ -f "$HERE/baseline.config" ]]
[[ "$(sha256sum "$HERE/stock-boot-fdt.dtb" | cut -d' ' -f1)" == "$EXPECTED_DTB_SHA256" ]]
diff -qr --exclude=.git "$HERE/BakaSU/kernel" "$COMMON/KernelSU/kernel"
diff -qr "$HERE/BakaSU/uapi" "$COMMON/KernelSU/uapi"

mkdir -p "$OUT"
cp "$HERE/baseline.config" "$OUT/.config"
"$COMMON/scripts/config" --file "$OUT/.config" --enable KSU
export PATH="$TOOLCHAIN:$PATH"
make -C "$COMMON" O="$OUT" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
    CROSS_COMPILE=aarch64-linux-gnu- olddefconfig
grep -qx 'CONFIG_KSU=y' "$OUT/.config"
grep -qx 'CONFIG_KSU_TRACEPOINT_HOOK=y' "$OUT/.config"
grep -qx '# CONFIG_KSU_SUSFS is not set' "$OUT/.config"

make -C "$COMMON" O="$OUT" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
    CROSS_COMPILE=aarch64-linux-gnu- -j12 Image

release="$(cat "$OUT/include/config/kernel.release")"
[[ "$release" == "$EXPECTED_RELEASE" ]]
install -m 0644 "$OUT/arch/arm64/boot/Image" "$HERE/Image-ksu"
printf '%s\n' "Built Image: $HERE/Image-ksu" "Kernel release: $release"
sha256sum "$HERE/Image-ksu"
