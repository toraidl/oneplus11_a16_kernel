#!/bin/sh
set -eu
STAGE=/home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261204/stage1
cd "$STAGE"
{
echo '== kernel identity =='
cat /tmp/e5-wifi-out/include/config/kernel.release
cat /tmp/e5-wifi-out/include/generated/utsrelease.h
stat -c 'Image bytes %s' /tmp/e5-wifi-out/arch/arm64/boot/Image
sha256sum /tmp/e5-wifi-out/arch/arm64/boot/Image

echo '== required export proof =='
for s in cfg80211_get_bss cfg80211_roamed cfg80211_ch_switch_notify wiphy_register ieee80211_hdrlen mhi_register_controller qmi_handle_init qrtr_endpoint_register; do
  printf '%s: ' "$s"
  grep -m1 "	$s	" /tmp/e5-wifi-out/Module.symvers || echo MISSING
 done

echo '== collect stripped modules =='
python3 collect-modules.py
cat ko/modules.order.fragment
cat ko/modules.dep.fragment

echo '== vermagic evidence =='
cat ko/modinfo.txt

echo '== unresolved symbol check =='
python3 check-unresolved.py

echo '== pack boot image =='
python3 pack-wifi-stage1.py build
stat -c 'boot.img bytes %s' boot.img
sha256sum boot.img
if [ "$(stat -c%s boot.img)" -gt 100663296 ]; then echo 'ERROR: boot.img exceeds 96 MiB partition' >&2; exit 1; fi

echo '== deliverable hashes =='
{
 sha256sum config.diff wifi-stage1-source.patch wlan-platform.patch FIRST-BOOT-CHECKLIST.md WIFI-STAGE1-REPORT.md boot.img
 sha256sum ko/*.ko
} | tee SHA256SUMS
} 2>&1 | tee verify-transcript.txt
