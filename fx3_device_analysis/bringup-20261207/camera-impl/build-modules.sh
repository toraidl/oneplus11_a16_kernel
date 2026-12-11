#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
work=$PWD
root=$(realpath ../../..)
platform="$root/oneplus11_a16/kernel_platform"
ks="$platform/msm-kernel"
out="$work/kernel-out"
cam="$work/camera-kernel"
export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
mkdir -p "$work/out"
if [[ ! -d "$out" ]]; then
  cp -a --reflink=auto "$root/.kernel-sources/e5d9-v8-kernel-out" "$out"
fi
test "$(cat "$out/include/config/kernel.release")" = 5.15.197-o-g5f6c469e916c-dirty
rg -qx 'CONFIG_CFI_CLANG=y' "$out/.config"
rg -qx 'CONFIG_LTO_CLANG_THIN=y' "$out/.config"
sha256sum "$out/vmlinux" | rg '^e301aa127094b0c4'
clang --version
awk 'NR == FNR { kernel[$2]; next } !($2 in kernel) && !seen[$2]++' \
  "$out/Module.symvers" ../all-exports.symvers ../ramdisk-exports.symvers > "$work/providers.symvers"
make -C "$out" -j"${JOBS:-12}" M="$work/flash-led" KERNEL_ROOT="$ks" \
  KBUILD_EXTRA_SYMBOLS="$work/providers.symvers" modules
make -C "$cam" cam_generated_h
make -C "$out" -j"${JOBS:-12}" M="$cam" CAMERA_KERNEL_ROOT="$cam" KERNEL_ROOT="$ks" \
  MODNAME=camera CONFIG_ARCH_KONA=y BOARD_PLATFORM=kona CAMERA_KONA_E5=1 CAMERA_KONA_FLASH=1 \
  CAMERA_KONA_SYNX=1 SYNX_ROOT="$work/../synx-impl" \
  KBUILD_EXTRA_SYMBOLS="$work/providers.symvers $work/flash-led/Module.symvers $work/../synx-impl/Module.symvers" modules
make -C "$out" -j"${JOBS:-12}" M="$work/camcc" KERNEL_ROOT="$ks" \
  KBUILD_EXTRA_SYMBOLS="$work/providers.symvers" modules
make -C "$out" -j"${JOBS:-12}" M="$work/pm8008" KERNEL_ROOT="$ks" \
  KBUILD_EXTRA_SYMBOLS="$work/providers.symvers" modules

for src in "$work/flash-led/leds-qpnp-flash-v2.ko" "$cam/camera.ko" "$work/camcc/camcc-sm8250.ko" \
  "$work/pm8008/qcom-i2c-pmic.ko" "$work/pm8008/qcom_pm8008-regulator.ko" \
  "$work/pm8008/pm8008-pinctrl-gpio.ko"; do
  llvm-strip --strip-debug -o "$work/out/${src##*/}" "$src"
done
