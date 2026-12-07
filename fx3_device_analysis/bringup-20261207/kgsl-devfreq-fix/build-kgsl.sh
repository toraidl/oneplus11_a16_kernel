#!/usr/bin/env bash
# Offline build of patched msm_kgsl.ko (kgsl_devfreq_target ceil-match fix) for Find X3 (SM8250 / 5.15).
set -euo pipefail

ROOT=/home/bruce/kernel_build
R="$ROOT/fx3_device_analysis"
BASE="$R/bringup-20261207"
OUT="$BASE/kgsl-devfreq-fix"
PLATFORM="$ROOT/oneplus11_a16/kernel_platform"
GPU_SOURCE="$ROOT/oneplus11_a16/vendor/qcom/opensource/graphics-kernel"
KERNEL="$PLATFORM/msm-kernel"
KOUT="$ROOT/.kernel-sources/e5d9-v8-kernel-out"
E5BT="$R/review-e5bt-kgsl-securefix-20261203"
E5D9="$R/review-e5d9-display-apriv-bracket-20261203"
LAUNCHER_FIX="$R/review-launcher-20261205/kgsl-fix"
WORK="$OUT/work"
GPU="$WORK/graphics-kernel"

export PATH="$PLATFORM/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

mkdir -p "$WORK" "$OUT/out"
rm -rf -- "$GPU"
cp -a "$GPU_SOURCE" "$GPU"

test "$(cat "$KOUT/include/config/kernel.release")" = \
	5.15.197-o-g5f6c469e916c-dirty
grep -qx 'CONFIG_CFI_CLANG=y' "$KOUT/.config"
grep -qx 'CONFIG_LTO_CLANG_THIN=y' "$KOUT/.config"

# 1. Apply existing Find X3 E5BT + E5D9 + 0012 patch stack with hard marker assertions.
#    Initialize an isolated .git inside $GPU so `git -C "$GPU" apply` treats $GPU as
#    toplevel (preventing silent skips caused by parent git repo /home/bruce/kernel_build),
#    then remove $GPU/.git before Kbuild. Every patch is verified with a hard grep assertion.
for patch_file in "$E5BT"/patches/000[1-4]-*.patch; do
	patch --batch -p1 -d "$GPU" < "$patch_file" \
		> "$WORK/$(basename "$patch_file").apply.log" 2>&1
done

git init -q "$GPU"

git -C "$GPU" apply -p1 --whitespace=nowarn < "$E5D9/patches/0006-kgsl-e5d0-stop0.patch"
grep -q 'E5D0 staged probe: 0=run all' "$GPU/adreno_a6xx_gmu.c" || { echo FAIL_0006_NOT_APPLIED; exit 1; }

git -C "$GPU" apply -p1 --whitespace=nowarn < "$E5D9/patches/0007-kgsl-e5d6-apriv-removal.patch"
grep -q 'ADRENO_LM | ADRENO_L3_VOTE,' "$GPU/adreno-gpulist.h" || { echo FAIL_0007_NOT_APPLIED; exit 1; }

git -C "$GPU" apply -p1 --whitespace=nowarn < "$E5D9/patches/0008-kgsl-e5d8-preempt-removal.patch"
grep -q 'ADRENO_IFPC | ADRENO_ACD |' "$GPU/adreno-gpulist.h" || { echo FAIL_0008_NOT_APPLIED; exit 1; }

git -C "$GPU" apply -p1 --whitespace=nowarn < "$E5D9/patches/0009-kgsl-e5d9-apriv-restore.patch"
grep -q 'ADRENO_LM | ADRENO_APRIV | ADRENO_L3_VOTE,' "$GPU/adreno-gpulist.h" || { echo FAIL_0009_NOT_APPLIED; exit 1; }

git -C "$GPU" apply -p1 --whitespace=nowarn < "$E5D9/patches/0010-kgsl-e5d9-protected-bracket.patch"
grep -q 'E5D9: on Kona A650v2' "$GPU/adreno_a6xx_ringbuffer.c" || { echo FAIL_0010_NOT_APPLIED; exit 1; }

git -C "$GPU" apply -p1 --whitespace=nowarn < "$E5D9/patches/0011-kgsl-e5d9-telemetry.patch"
grep -q 'fx3_e5d9_stage8_logged' "$GPU/adreno_a6xx_gmu.c" || { echo FAIL_0011_GMU_NOT_APPLIED; exit 1; }
grep -q 'fx3_e5d9_afirst_logged' "$GPU/kgsl_iommu.c" || { echo FAIL_0011_IOMMU_NOT_APPLIED; exit 1; }

git -C "$GPU" apply -p1 --whitespace=nowarn < "$LAUNCHER_FIX/patches/0012-kgsl-pedm00-gpu-command-aggregate-list.patch"
grep -q 'PEDM00_KGSL_GPU_COMMAND_AGGREGATE_LIST_COMPAT=1' "$GPU/Kbuild" || { echo FAIL_0012_KBUILD_NOT_APPLIED; exit 1; }
grep -q 'PEDM00 stock Adreno userspace advertises' "$GPU/kgsl.c" || { echo FAIL_0012_KGSL_NOT_APPLIED; exit 1; }

rm -rf -- "$GPU/.git"

# 2. Apply our kgsl_devfreq_target ceil-match fix using GNU patch --fuzz=0 + hard assertion
patch --batch -p1 --fuzz=0 -d "$GPU" < "$OUT/patches/0013-kgsl-devfreq-target-ceil-match.patch" \
	> "$WORK/0013.apply.log" 2>&1
grep -q 'gpu_freq >= rec_freq' "$GPU/kgsl_pwrscale.c" || { echo FAIL_0013_NOT_APPLIED; exit 1; }

# 2b. Enable out-of-tree Qualcomm provider module configs that are '# is not set'
# in the GKI-only e5d9-v8-kernel-out/.config (they were =m in the original vendor-out
# build that produced the shipping msm_kgsl.ko).
cat >> "$GPU/fx3_e5b_kgsl.h" <<'EOF'

/* Out-of-tree provider module configs (present in vendor-out, unset in GKI KOUT) */
#ifndef CONFIG_ARM_SMMU_MODULE
#define CONFIG_ARM_SMMU_MODULE 1
#endif
#ifndef CONFIG_QCOM_COMMAND_DB_MODULE
#define CONFIG_QCOM_COMMAND_DB_MODULE 1
#endif
#ifndef CONFIG_QCOM_SOCINFO_MODULE
#define CONFIG_QCOM_SOCINFO_MODULE 1
#endif
#ifndef CONFIG_QCOM_MDT_LOADER_MODULE
#define CONFIG_QCOM_MDT_LOADER_MODULE 1
#endif
#ifndef CONFIG_QCOM_SECURE_BUFFER_MODULE
#define CONFIG_QCOM_SECURE_BUFFER_MODULE 1
#endif
#ifndef CONFIG_QCOM_MEM_BUF_MODULE
#define CONFIG_QCOM_MEM_BUF_MODULE 1
#endif
#ifndef CONFIG_COMMON_CLK_QCOM_MODULE
#define CONFIG_COMMON_CLK_QCOM_MODULE 1
#endif
EOF

printf -- "-g061cc52c27d3\n" > "$GPU/.scmversion"

# 3. Merge provider symvers (vmlinux built-ins excluded so Kbuild uses vmlinux CRCs)
awk 'NR == FNR { kernel[$2]; next } !($2 in kernel) && !seen[$2]++' \
	"$KOUT/Module.symvers" \
	"$BASE/all-exports.symvers" \
	> "$WORK/providers.symvers"

# 4. Build msm_kgsl.ko (pass CONFIG_ARM_SMMU=m so Kbuild includes kgsl_iommu.o)
make -C "$KERNEL" O="$KOUT" -j12 M="$GPU" \
	KBUILD_EXTRA_SYMBOLS="$WORK/providers.symvers" \
	CONFIG_ARCH_KONA=y CONFIG_ARM_SMMU=m KERNEL_SRC="$KERNEL" modules \
	> "$WORK/build.log" 2>&1

test -s "$GPU/msm_kgsl.ko"
cp -f "$GPU/msm_kgsl.ko" "$OUT/out/msm_kgsl.ko"

# 5. Verify vermagic, CFI, undefined symbols, CRCs
python3 "$BASE/fp-ta-fix/tools/verify_modules.py" \
	--vermagic '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' \
	--symvers "$KOUT/Module.symvers" \
	--symvers "$WORK/providers.symvers" \
	"$OUT/out/msm_kgsl.ko" | tee "$WORK/module-abi-verification.txt"

cd "$OUT"
sha256sum out/msm_kgsl.ko patches/0013-kgsl-devfreq-target-ceil-match.patch build-kgsl.sh > SHA256SUMS
sha256sum -c SHA256SUMS
cat SHA256SUMS
