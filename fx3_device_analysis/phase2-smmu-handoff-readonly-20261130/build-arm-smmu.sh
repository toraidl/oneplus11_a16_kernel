#!/bin/sh
# Offline merged handoff+read-only arm_smmu.ko rebuild; no device access.
set -eu

OUT=/home/bruce/kernel_build/fx3_device_analysis/phase2-smmu-handoff-readonly-20261130
KERNEL="$OUT/build/kernel"
ARM_SMMU_DIR="$KERNEL/drivers/iommu/arm/arm-smmu"
CLANG_BIN=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
EXPECTED_RELEASE='5.15.197-o-g5f6c469e916c-dirty'
EXPECTED_MERGED_ARM_SMMU='5757523a2b6e6780ade150ee28dbc15ac5a9ed160baa371072e152c5646949b1'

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
[ -f "$OUT/source/merged/arm-smmu.c" ] || fail "missing merged arm-smmu.c"

check_sha256 "$KERNEL/Module.symvers" b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f
check_sha256 "$OUT/evidence/peer-Module.symvers" 925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae
check_sha256 "$OUT/evidence/peer-modules-only.symvers" e44e857e5ab4f6969929b347e9b32d3bd4fc1a2323a645387b7e20c6fcdb098c
check_sha256 "$KERNEL/.config" e06e62fb8721f23e60822d3d1b0a5c5ae9854066ef4bd43fa9ead04b8a027b2c
check_sha256 "$OUT/source/merged/arm-smmu.c" "$EXPECTED_MERGED_ARM_SMMU"

release=$(cat "$KERNEL/include/config/kernel.release")
[ "$release" = "$EXPECTED_RELEASE" ] || fail "kernel.release mismatch: $release"
grep -q "\"$EXPECTED_RELEASE\"" "$KERNEL/include/generated/utsrelease.h" || fail "utsrelease.h mismatch"
echo "kernel release OK $release"

cp -f "$OUT/source/merged/arm-smmu.c" "$ARM_SMMU_DIR/arm-smmu.c"
check_sha256 "$ARM_SMMU_DIR/arm-smmu.c" "$EXPECTED_MERGED_ARM_SMMU"

# Isolate the module build from the outer workspace git metadata.
: > "$ARM_SMMU_DIR/.scmversion"
echo "module scmversion isolated: empty .scmversion"

export PATH="$CLANG_BIN:$PATH"
export TMPDIR="$OUT/tmp"
mkdir -p "$TMPDIR"
echo "compiler: $(clang --version | head -n 1)"

make -C "$KERNEL" \
    M="$ARM_SMMU_DIR" \
    ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
    KBUILD_EXTRA_SYMBOLS="$OUT/evidence/peer-modules-only.symvers" \
    -j6 V=1 modules

[ -f "$ARM_SMMU_DIR/arm_smmu.ko" ] || fail "build did not produce arm_smmu.ko"
cp -f "$ARM_SMMU_DIR/arm_smmu.ko" "$OUT/module/arm_smmu.handoff-readonly.ko"
cp -f "$ARM_SMMU_DIR/arm_smmu.ko" "$OUT/module/arm_smmu.ko"
sha256sum "$ARM_SMMU_DIR/arm_smmu.ko" "$OUT/module/arm_smmu.handoff-readonly.ko" "$OUT/module/arm_smmu.ko"
