#!/bin/sh
set -eu
TASK=/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129
TREE=$1
LOG=$2
CLANG=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
DTC=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/build/kernel/build-tools/path/linux-x86/dtc
cp "$TASK/evidence/exact-vmlinux-ikconfig.txt" "$TREE/.config"
sha256sum "$TREE/.config" > "$TASK/evidence/config-pre-olddefconfig.sha256"
cd "$TREE"
export PATH="$CLANG:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- DEPMOD=depmod DTC="$DTC"
export KBUILD_BUILD_TIMESTAMP='Sat Nov 28 11:19:39 CST 2026'
export KBUILD_BUILD_USER=bruce
export KBUILD_BUILD_HOST=bruce-GEM12
{
 echo "olddefconfig_start_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
 echo "pwd=$TREE"
 echo "config_sha256=$(sha256sum .config | awk '{print $1}')"
 echo "env: ARCH=$ARCH LLVM=$LLVM LLVM_IAS=$LLVM_IAS CROSS_COMPILE=$CROSS_COMPILE DEPMOD=$DEPMOD DTC=$DTC"
} > "$LOG"
make olddefconfig >> "$LOG" 2>&1
rc=$?
echo "olddefconfig_end_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ) rc=$rc" >> "$LOG"
sha256sum "$TREE/.config" > "$TASK/evidence/config-post-olddefconfig.sha256"
if cmp -s "$TASK/evidence/exact-vmlinux-ikconfig.txt" "$TREE/.config"; then
 echo config_cmp=identical > "$TASK/evidence/config-drift.txt"
else
 echo config_cmp=DIFFERENT > "$TASK/evidence/config-drift.txt"
fi
diff -u "$TASK/evidence/exact-vmlinux-ikconfig.txt" "$TREE/.config" > "$TASK/evidence/config-olddefconfig.diff" || true
exit $rc
