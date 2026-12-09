#!/bin/bash
# Rebuild qca_cld3_wlan.ko (Find X3 / PEDM00, SM8250, QCA6390) with
# WLAN_CTRL_NAME=wlan so the real /dev/wlan state-control node is compiled in.
# Offline; sources are copies under build/wlan (original trees untouched).
#
# Recipe follows the proven prior RouteB recipe
# (fx3_device_analysis/review-wifi-20261205/wifi-2-routeB/scripts/build-routeB.sh
# step 5) with two changes required by this brief:
#   * WLAN_CTRL_NAME=wlan is added (the fix);
#   * CONFIG_CNSS_GENL/CONFIG_CNSS_UTILS are NOT passed for qcacld: the
#     defconfig converts =m to _MODULE=y, which enables CNSS_GENL/CNSS_UTILS
#     and pulls cnss_nl/cnss_utils imports the shipped module does not have
#     (verified: first build attempt imports diff showed this).
#   * platform/cfg80211 symbols come from Module.symvers lines extracted from
#     the SHIPPED .ko files (extract_symvers.py) instead of rebuilding cnss2.
#
# Kernel build tree: /home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out
# (utsrelease 5.15.197-o-g5f6c469e916c-dirty, ThinLTO+CFI clang r450784e;
#  its Module.symvers matches all 379 vmlinux imports of the shipped module.
#  The brief-named msm-kernel out tree does NOT match: vermagic
#  5.15.197-g8b939bbf6d30-dirty and 37 cfg80211 CRC mismatches vs shipped,
#  plus its cfg80211.h adds tx_addr shifting mld_addr offsets.)
set -uo pipefail
R=/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209
KDIR=/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out
CLANG=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
MSM=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel
M=$R/build/wlan/qcacld-3.0
export PATH=$CLANG:$PATH
# RouteB step 5: __ANDROID_COMMON_KERNEL__ + msm-kernel/include as fallback
# include path (kernel -I paths come first, so common cfg80211.h etc. win;
# only headers missing from the common tree, e.g. linux/qcom-iommu-util.h,
# are picked up from msm-kernel/include).
# -UOPLUS_FEATURE_CONN_POWER_MONITOR: Kbuild adds -DOPLUS_FEATURE_CONN_POWER_MONITOR
# unconditionally, but the shipped module has no oplusLpmUeventInit/misc_register
# code (verified in shipped imports). KCFLAGS comes after KBUILD_CPPFLAGS in the
# compile command, so this -U restores the shipped configuration without source edits.
export KCFLAGS="-D__ANDROID_COMMON_KERNEL__ -UOPLUS_FEATURE_CONN_POWER_MONITOR -I$MSM/include"
cd $R
start=$(date +%s)
make -C $KDIR ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- M=$M modules -j16 \
  WLAN_ROOT=$M \
  WLAN_COMMON_ROOT=cmn \
  WLAN_COMMON_INC=$M/cmn \
  WLAN_FW_API=$R/build/wlan/fw-api \
  WLAN_PROFILE=qca6390 \
  CONFIG_QCA_CLD_WLAN_PROFILE=qca6390 \
  MODNAME=qca_cld3_wlan \
  DEVNAME=wlan \
  CONFIG_QCA_WIFI_ISOC=0 \
  CONFIG_QCA_WIFI_2_0=1 \
  CONFIG_QCA_CLD_WLAN=m \
  CONFIG_CNSS_QCA6390=y \
  CONFIG_CNSS2=m \
  CONFIG_CNSS_OUT_OF_TREE=y \
  WLAN_PLATFORM_INC=$R/build/wlan/platform/inc \
  WLAN_CTRL_NAME=wlan \
  KBUILD_EXTRA_SYMBOLS="$R/platform-Module.symvers" \
  2>&1 | tee logs/build.log
rc=${PIPESTATUS[0]}
end=$(date +%s)
echo "build rc=$rc duration=$((end-start))s" | tee -a logs/build.log
exit $rc
