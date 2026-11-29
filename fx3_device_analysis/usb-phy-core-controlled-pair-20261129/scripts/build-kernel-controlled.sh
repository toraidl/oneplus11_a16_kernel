#!/bin/sh
set -eu
TREE=$1
LOG=$2
KIND=$3
CLANG=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
DTC=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/build/kernel/build-tools/path/linux-x86/dtc
cd "$TREE"
# Controlled metadata pin: every independent final link starts at 3 so mkcompile_h emits version #4.
printf '3\n' > .version
export PATH="$CLANG:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- DEPMOD=depmod DTC="$DTC"
export KBUILD_BUILD_TIMESTAMP='Sat Nov 28 11:19:39 CST 2026'
export KBUILD_BUILD_USER=bruce
export KBUILD_BUILD_HOST=bruce-GEM12
{
  echo "build_kind=$KIND"
  echo "build_start_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "pwd=$TREE"
  echo "clang=$(command -v clang)"
  clang --version | head -1
  echo "lld=$(command -v ld.lld)"
  ld.lld --version | head -1
  echo "make argv: make -j12 Image modules"
  echo "env: ARCH=$ARCH LLVM=$LLVM LLVM_IAS=$LLVM_IAS CROSS_COMPILE=$CROSS_COMPILE DEPMOD=$DEPMOD DTC=$DTC"
  echo "metadata: KBUILD_BUILD_TIMESTAMP=$KBUILD_BUILD_TIMESTAMP KBUILD_BUILD_USER=$KBUILD_BUILD_USER KBUILD_BUILD_HOST=$KBUILD_BUILD_HOST prelink_version=3 scmversion=$(cat .scmversion)"
  echo "config_sha256=$(sha256sum .config | awk '{print $1}')"
  echo "phy_c_sha256=$(sha256sum drivers/usb/phy/phy.c | awk '{print $1}')"
} > "$LOG"
make -j12 Image modules >> "$LOG" 2>&1
rc=$?
echo "build_end_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ) rc=$rc" >> "$LOG"
exit $rc
