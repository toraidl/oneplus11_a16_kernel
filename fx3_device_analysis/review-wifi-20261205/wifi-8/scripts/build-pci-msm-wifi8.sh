#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/bruce/kernel_build
W=$ROOT/fx3_device_analysis/review-wifi-20261205
N=$W/wifi-8
S515=$ROOT/.kernel-sources/e5-src
O=$W/wifi-5/work/kernel-out
M=$N/work/pci-msm
CLANG=$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
C=$M/drivers/pci/controller/pci-msm.c
EXPECTED_SOURCE=e5f32f4ce9012fdfc4932b64781cc9bd9adca3df75a15d573e7c955adc0fc846

cd "$ROOT"
sha256sum -c <<HASHES
31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2  $ROOT/fx3_device_analysis/review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img
6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5  $ROOT/fx3_device_analysis/review-ksu-20261205/impl/Image-ksu-v3.2.2
a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b  $W/wifi-5/work/msm_kgsl.ko
b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f  $O/Module.symvers
88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3  $S515/vmlinux.symvers
HASHES
test "$(sha256sum "$C" | cut -d' ' -f1)" = "$EXPECTED_SOURCE"
export PATH="$CLANG:$PATH"
clang --version > "$N/logs/compiler-version.txt"
rm -f "$M/pci-msm-drv.ko" "$N/wifi-modules/00-pci-msm-drv.ko"
make -C "$S515" O="$O" M="$M" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
  CROSS_COMPILE=aarch64-linux-gnu- CONFIG_PCI_MSM=m \
  KCFLAGS=-DCONFIG_PCI_MSM_MODULE=1 modules 2>&1 | tee "$N/work/host-build.log"
cp "$M/pci-msm-drv.ko" "$N/wifi-modules/00-pci-msm-drv.ko"
test "$(modinfo -F vermagic "$N/wifi-modules/00-pci-msm-drv.ko")" = \
  '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
modprobe --show-modversions "$N/wifi-modules/00-pci-msm-drv.ko" | \
  grep -E '^0x0222dd63[[:space:]]+module_layout$'
modprobe --show-exports "$N/wifi-modules/00-pci-msm-drv.ko" | \
  grep -E '^0x83a5a53a[[:space:]]+msm_pcie_enumerate$' > \
  "$N/logs/host-msm-pcie-enumerate-export.txt"
