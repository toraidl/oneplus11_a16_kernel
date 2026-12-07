#!/usr/bin/env bash
# Offline rebuild of qseecom.ko with the modified-command -EPERM fix.
# No adb, fastboot, insmod or flashing is performed here.
set -euo pipefail

ROOT=/home/bruce/kernel_build
OUT="$ROOT/fx3_device_analysis/bringup-20261207/fp-ta-fix"
BASE="$ROOT/fx3_device_analysis/bringup-20261207"
PLATFORM="$ROOT/oneplus11_a16/kernel_platform"
KS="$PLATFORM/msm-kernel"
KOUT="$ROOT/.kernel-sources/e5d9-v8-kernel-out"
CLANG="$PLATFORM/prebuilts/clang/host/linux-x86/clang-r450784e/bin"

export PATH="$CLANG:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

mkdir -p "$OUT/work" "$OUT/out"

test "$(cat "$KOUT/include/config/kernel.release")" = \
	5.15.197-o-g5f6c469e916c-dirty
grep -qx 'CONFIG_CFI_CLANG=y' "$KOUT/.config"
grep -qx 'CONFIG_LTO_CLANG_THIN=y' "$KOUT/.config"
sha256sum "$KOUT/vmlinux" | grep -q '^e301aa127094b0c4'

# Provider CRC set: kernel built-ins first, then every provider module that was
# live on boot-27.  The provider symvers was derived in fp-ion-fix and is
# reproduced here from the same archived inputs.
awk 'NR == FNR { kernel[$2]; next } !($2 in kernel) && !seen[$2]++' \
	"$KOUT/Module.symvers" \
	"$BASE/all-exports.symvers" \
	"$BASE/ramdisk-exports.symvers" \
	> "$OUT/work/providers.symvers"
awk 'NR == FNR { kernel[$2]; next } !($2 in kernel) && !seen[$2]++' \
	"$KOUT/Module.symvers" \
	"$BASE/all-exports.symvers" \
	"$BASE/ramdisk-exports.symvers" \
	"$OUT/inputs/qcom-scm.Module.symvers" \
	> "$OUT/work/providers-qseecom.symvers"

make -C "$KS" O="$KOUT" M="$OUT/src/qseecom" clean \
	> "$OUT/work/qseecom-clean.log" 2>&1
make -C "$KS" O="$KOUT" \
	M="$OUT/src/qseecom" \
	KBUILD_EXTRA_SYMBOLS="$OUT/work/providers-qseecom.symvers" \
	-j8 modules > "$OUT/work/qseecom-build.log" 2>&1

cp -f "$OUT/src/qseecom/qseecom.ko" "$OUT/out/qseecom.ko"

python3 "$OUT/tools/verify_modules.py" \
	--vermagic '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' \
	--symvers "$KOUT/Module.symvers" \
	--symvers "$OUT/work/providers-qseecom.symvers" \
	"$OUT/out/qseecom.ko" | tee "$OUT/work/module-abi-verification.txt"

sha256sum "$OUT/out/qseecom.ko"
