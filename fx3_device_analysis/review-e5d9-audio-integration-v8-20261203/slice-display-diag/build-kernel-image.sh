#!/usr/bin/env bash
set -euo pipefail
D=$(cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(cd -- "$D/../../.." && pwd)
FX3="$ROOT/fx3_device_analysis"
PLATFORM="$ROOT/oneplus11_a16/kernel_platform"
KERNEL_SOURCE="$FX3/review-e5aw-dmaheap-20261202/kernel"
OUTPUT="$D/work/vendor-out"
PREPARED="$FX3/review-e5d8-display-no-preempt-20261203/work/vendor-out"
DTB="$FX3/usb-phy-core-private-build-20261129/frozen/stock-boot-fdt.dtb"
MISSING="$FX3/exp-boot1/out/stock-boot-fdt.dtb"
export PATH="$PLATFORM/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PLATFORM/prebuilts/kernel-build-tools/linux-x86/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
export LC_ALL=C
export KBUILD_BUILD_VERSION=8
export KBUILD_BUILD_TIMESTAMP='Tue Dec  1 23:40:48 CST 2026'
export KBUILD_BUILD_USER=bruce KBUILD_BUILD_HOST=bruce-GEM12

expected=82692728441a1a0b0623098960dbb0e0e670b6f588d440feda801b9221651700
actual=$(sha256sum "$DTB" | awk '{print $1}')
[[ "$actual" == "$expected" ]]
# Start from the exact E5D8 prepared config and symbol table in this private
# output copy.  Kbuild may normalize generated config capability symbols.
cp "$PREPARED/.config" "$OUTPUT/.config"
cp "$PREPARED/Module.symvers" "$OUTPUT/Module.symvers"
created_exp=0
created_out=0
created_link=0
KERNEL=$(mktemp -d /tmp/e5d9-display-kernel.XXXXXX)
cleanup() {
    if [[ "$created_link" == 1 ]]; then rm -f "$MISSING"; fi
    if [[ "$created_out" == 1 ]]; then rmdir "$FX3/exp-boot1/out"; fi
    if [[ "$created_exp" == 1 ]]; then rmdir "$FX3/exp-boot1"; fi
    rm -rf "$KERNEL"
}
trap cleanup EXIT
cp -a --reflink=auto "$KERNEL_SOURCE/." "$KERNEL/"
make -C "$KERNEL" mrproper
if [[ ! -e "$MISSING" ]]; then
    if [[ ! -d "$FX3/exp-boot1" ]]; then mkdir "$FX3/exp-boot1"; created_exp=1; fi
    if [[ ! -d "$FX3/exp-boot1/out" ]]; then mkdir "$FX3/exp-boot1/out"; created_out=1; fi
    ln -s "$DTB" "$MISSING"
    created_link=1
fi
make -C "$KERNEL" O="$OUTPUT" -j12 Image
IMAGE="$OUTPUT/arch/arm64/boot/Image"
sha256sum "$IMAGE"
if strings "$IMAGE" | rg -q 'fx3_disp_state'; then
    echo 'unexpected: fx3_disp_state found in kernel Image'
    exit 1
fi
echo 'expected: fx3_disp_state absent from kernel Image; display driver is msm_drm.ko'
