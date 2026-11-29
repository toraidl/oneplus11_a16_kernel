#!/usr/bin/env bash
# Offline controlled-tree rebuild of dwc3-no-pullup.ko.
# This script performs no device access of any kind.
set -euo pipefail

OUT=/home/bruce/kernel_build/fx3_device_analysis/dwc3-no-pullup-20261129
K=/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled
CLANG_BIN=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
EXPECTED_RELEASE='5.15.197-o-g5f6c469e916c-dirty'

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

sha256_file() {
    sha256sum "$1" | awk '{print $1}'
}

check_sha256() {
    file=$1
    expected=$2
    actual=$(sha256_file "$file")
    [ "$actual" = "$expected" ] || fail "sha256 mismatch for $file: actual=$actual expected=$expected"
    echo "sha256 OK $file $actual"
}

key_stat() {
    for f in .config Module.symvers System.map vmlinux include/config/kernel.release include/generated/utsrelease.h include/generated/autoconf.h; do
        stat -c '%n %s %Y %y' "$K/$f"
    done
}

[ -d "$K" ] || fail "missing controlled kernel tree: $K"
[ -x "$CLANG_BIN/clang" ] || fail "missing pinned clang: $CLANG_BIN/clang"
[ -f "$OUT/dwc3-no-pullup.c" ] || fail "missing module source"
[ -f "$OUT/Makefile" ] || fail "missing module Makefile"

check_sha256 "$K/.config" 2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a
check_sha256 "$K/Module.symvers" b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f
check_sha256 "$K/System.map" cbfbf10926d07eedb5ac774ca4ab5ccee2f23b21640ceaa6a34f6919a85828bd
check_sha256 "$K/vmlinux" cd94c7d794d75712ef706fa9c57342b4ab0860479421f6866acf811edec2a7dc
check_sha256 "$K/include/config/kernel.release" 9116555098e84eabcd3d962741712b3592b6f54ace72d81ac0724937d8d137e9
check_sha256 "$K/include/generated/utsrelease.h" 1d0f4a303c75a79b3a76a8b0150a9969b46d3c2bf2820582d986bac1fb16509e

release=$(cat "$K/include/config/kernel.release")
[ "$release" = "$EXPECTED_RELEASE" ] || fail "kernel.release mismatch: $release"
grep -q "\"$EXPECTED_RELEASE\"" "$K/include/generated/utsrelease.h" || fail "utsrelease.h mismatch"
grep -q '^CONFIG_KPROBES=y$' "$K/.config" || fail "CONFIG_KPROBES is not enabled"
grep -q '^CONFIG_KALLSYMS_ALL=y$' "$K/.config" || fail "CONFIG_KALLSYMS_ALL is not enabled"
grep -q '^CONFIG_MODVERSIONS=y$' "$K/.config" || fail "CONFIG_MODVERSIONS is not enabled"
awk '$3 == "dwc3_gadget_pullup" && $1 == "ffffffc008b3eb74" { found=1 } END { exit !found }' "$K/System.map" || \
    fail "frozen dwc3_gadget_pullup symbol/address mismatch"
if awk '$3 == "usb_udc_connect_control" { found=1 } END { exit !found }' "$K/System.map"; then
    fail "usb_udc_connect_control unexpectedly present; frozen inline assumption changed"
fi

key_stat > "$OUT/controlled-key-stat.before.txt"

# Keep the outer workspace git revision out of MODULE_INFO(scmversion).
# The kernel release itself is already pinned by the controlled tree.
: > "$OUT/.scmversion"

export PATH="$CLANG_BIN:$PATH"
echo "compiler: $(clang --version | head -n 1)"

make -C "$K" M="$OUT" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- clean >/dev/null 2>&1 || true
set -o pipefail
make -C "$K" M="$OUT" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- -j6 V=1 modules 2>&1 | tee "$OUT/kbuild.log"

[ -f "$OUT/dwc3-no-pullup.ko" ] || fail "build did not produce dwc3-no-pullup.ko"
key_stat > "$OUT/controlled-key-stat.after.txt"
cmp "$OUT/controlled-key-stat.before.txt" "$OUT/controlled-key-stat.after.txt" || \
    fail "controlled kernel key file stat changed during external module build"

sha256sum "$OUT/dwc3-no-pullup.ko"
modinfo "$OUT/dwc3-no-pullup.ko" | grep -E '^(name|license|vermagic):'
