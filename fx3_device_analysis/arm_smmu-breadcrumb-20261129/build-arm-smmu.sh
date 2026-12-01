#!/bin/sh
# Offline controlled-tree rebuild of the breadcrumb-instrumented arm_smmu.ko.
# This script performs no device access of any kind.
set -eu

OUT=/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129
KERNEL="$OUT/kernel"
ARM_SMMU_DIR="$KERNEL/drivers/iommu/arm/arm-smmu"
CLANG_BIN=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
EXPECTED_RELEASE='5.15.197-o-g5f6c469e916c-dirty'

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

check_sha256() {
    file=$1
    expected=$2
    actual=$(sha256sum "$file" | awk '{print $1}')
    if [ "$actual" != "$expected" ]; then
        fail "sha256 mismatch for $file: actual=$actual expected=$expected"
    fi
    echo "sha256 OK $file $actual"
}

[ -d "$KERNEL" ] || fail "missing controlled kernel copy: $KERNEL"
[ -x "$CLANG_BIN/clang" ] || fail "missing clang r450784e"

check_sha256 "$KERNEL/Module.symvers" b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f
check_sha256 "$OUT/evidence/peer-Module.symvers" 925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae
check_sha256 "$OUT/evidence/peer-modules-only.symvers" e44e857e5ab4f6969929b347e9b32d3bd4fc1a2323a645387b7e20c6fcdb098c
check_sha256 "$KERNEL/.config" e06e62fb8721f23e60822d3d1b0a5c5ae9854066ef4bd43fa9ead04b8a027b2c
check_sha256 "$ARM_SMMU_DIR/arm-smmu.c" 4d2862af5acbf2d255d250291b56e9ba7e75951c59a12679b01093a099351d5c
check_sha256 "$ARM_SMMU_DIR/arm-smmu-impl.c" 00e5399f2f09206b63aa54addbcc2fa728634033dc8d33725e3d03c82fb5f99b
check_sha256 "$ARM_SMMU_DIR/arm-smmu-qcom.c" 1c4d5d18fcb5bdafffc9983c93bb7b17cdcf765272bb7132e6a4dcdc931ab391

release=$(cat "$KERNEL/include/config/kernel.release")
[ "$release" = "$EXPECTED_RELEASE" ] || fail "kernel.release mismatch: $release"
grep -q "\"$EXPECTED_RELEASE\"" "$KERNEL/include/generated/utsrelease.h" || fail "utsrelease.h mismatch"
echo "kernel release OK $release"

# The controlled reference build predates the outer workspace git repository.
# Keep an empty module-local .scmversion so scripts/setlocalversion cannot
# inherit unrelated scmversion metadata from /home/bruce/kernel_build/.git.
: > "$ARM_SMMU_DIR/.scmversion"
echo "module scmversion isolated: empty .scmversion"

export PATH="$CLANG_BIN:$PATH"
echo "compiler: $(clang --version | head -n 1)"

make -C "$KERNEL" \
    M="$ARM_SMMU_DIR" \
    ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
    KBUILD_EXTRA_SYMBOLS="$OUT/evidence/peer-modules-only.symvers" \
    -j6 V=1 modules

[ -f "$ARM_SMMU_DIR/arm_smmu.ko" ] || fail "build did not produce arm_smmu.ko"
cp -f "$ARM_SMMU_DIR/arm_smmu.ko" "$OUT/arm_smmu.ko"
sha256sum "$ARM_SMMU_DIR/arm_smmu.ko" "$OUT/arm_smmu.ko"
