#!/usr/bin/env bash
set -euo pipefail

ROOT=/home/bruce/kernel_build
OUT="$ROOT/fx3_device_analysis/bringup-20261207/fp-ion-fix"
PLATFORM="$ROOT/oneplus11_a16/kernel_platform"
KS="$PLATFORM/msm-kernel"
KOUT="$ROOT/.kernel-sources/e5d9-v8-kernel-out"
CLANG="$PLATFORM/prebuilts/clang/host/linux-x86/clang-r450784e/bin"

export PATH="$CLANG:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

mkdir -p "$OUT/work" "$OUT/artifacts"
rm -f "$OUT/artifacts/qcom_dma_heaps.ko"

test "$(cat "$KOUT/include/config/kernel.release")" = \
	5.15.197-o-g5f6c469e916c-dirty
grep -qx 'CONFIG_CFI_CLANG=y' "$KOUT/.config"
grep -qx 'CONFIG_LTO_CLANG_THIN=y' "$KOUT/.config"
sha256sum "$KOUT/vmlinux" | grep -q '^e301aa127094b0c4'
cmp -s "$KS/drivers/dma-buf/heaps/qcom_sg_ops.h" \
	"$OUT/src/qcom_dma_heap_probe/qcom_sg_ops.h"
cmp -s "$KS/drivers/dma-buf/heaps/deferred-free-helper.h" \
	"$OUT/src/qcom_dma_heap_probe/deferred-free-helper.h"
awk '$2 == "qcom_sg_buf_ops" && tolower($1) == "0x6238fa85" { found = 1 }
	END { exit !found }' \
	"$ROOT/fx3_device_analysis/bringup-20261207/ramdisk-exports.symvers"

awk 'NR == FNR { kernel[$2]; next } !($2 in kernel) && !seen[$2]++' \
	"$KOUT/Module.symvers" \
	"$ROOT/fx3_device_analysis/bringup-20261207/all-exports.symvers" \
	"$ROOT/fx3_device_analysis/bringup-20261207/ramdisk-exports.symvers" \
	> "$OUT/work/providers.symvers"

awk 'NR == FNR { kernel[$2]; next } !($2 in kernel) && !seen[$2]++' \
	"$KOUT/Module.symvers" \
	"$ROOT/fx3_device_analysis/bringup-20261207/all-exports.symvers" \
	"$ROOT/fx3_device_analysis/bringup-20261207/ramdisk-exports.symvers" \
	"$OUT/inputs/qcom-scm.Module.symvers" \
	> "$OUT/work/providers-qseecom.symvers"

make -C "$KS" O="$KOUT" M="$OUT/src/qcom_dma_heap_probe" clean \
	> "$OUT/work/module-clean.log" 2>&1
make -C "$KS" O="$KOUT" M="$OUT/src/qseecom" clean \
	>> "$OUT/work/module-clean.log" 2>&1

make -C "$KS" O="$KOUT" \
	M="$OUT/src/qcom_dma_heap_probe" \
	KBUILD_EXTRA_SYMBOLS="$OUT/work/providers.symvers" \
	-j8 modules > "$OUT/work/qcom-dma-heap-probe-build.log" 2>&1
cp -f "$OUT/src/qcom_dma_heap_probe/qcom_dma_heap_probe.ko" \
	"$OUT/artifacts/qcom_dma_heap_probe.ko"
for symbol in qcom_sg_buf_ops dma_heap_add mem_buf_dma_buf_export \
	mem_buf_vmperm_alloc_staticvm hyp_assign_phys msm_secure_get_vmid_perms; do
	if ! nm -u "$OUT/artifacts/qcom_dma_heap_probe.ko" | \
		awk -v symbol="$symbol" '$NF == symbol { found = 1 }
			END { exit !found }'; then
		echo "missing required external import: $symbol" >&2
		exit 1
	fi
done
probe_deps="$(modinfo -F depends "$OUT/artifacts/qcom_dma_heap_probe.ko")"
case "$probe_deps" in
	*qcom_dma_heaps*mem_buf_dev*secure_buffer*) ;;
	*) echo "unexpected probe module dependencies: $probe_deps" >&2; exit 1 ;;
esac

make -C "$KS" O="$KOUT" \
	M="$OUT/src/qseecom" \
	KBUILD_EXTRA_SYMBOLS="$OUT/work/providers-qseecom.symvers" \
	-j8 modules > "$OUT/work/qseecom-build.log" 2>&1
cp -f "$OUT/src/qseecom/qseecom.ko" "$OUT/artifacts/qseecom.ko"

python3 "$OUT/tools/verify_modules.py" \
	--vermagic '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' \
	--symvers "$KOUT/Module.symvers" \
	--symvers "$OUT/work/providers.symvers" \
	"$OUT/artifacts/qcom_dma_heap_probe.ko" \
	> "$OUT/work/module-abi-verification.txt"
python3 "$OUT/tools/verify_modules.py" \
	--vermagic '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' \
	--symvers "$KOUT/Module.symvers" \
	--symvers "$OUT/work/providers-qseecom.symvers" \
	"$OUT/artifacts/qseecom.ko" \
	>> "$OUT/work/module-abi-verification.txt"

cat "$OUT/work/module-abi-verification.txt"
tail -20 "$OUT/work/qcom-dma-heap-probe-build.log"
tail -20 "$OUT/work/qseecom-build.log"
