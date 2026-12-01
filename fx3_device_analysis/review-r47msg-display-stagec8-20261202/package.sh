#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
D=$PWD
F=${D%/*}
B=$F/review-r47-qseecom-module-20261201
SG=$F/review-r47m-qseecomd-20261202
SD=$F/review-r47msg-display-stagec1-20261202
CMDLINE=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
sha256sum -c - <<EOS
7d14ed96ddb3fd359f74c4c6ac024f1db40990f286e83393dff438291e95dca7  $SD/initramfs-e5d-display.cpio.gz
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $SG/Image-r47m
$(sha256sum "$D/msm_drm.ko" | cut -d' ' -f1)  $D/msm_drm.ko
EOS
cat > work/initramfs-spec.json <<EOS
{"replace": {"lib/modules/5.15/msm_drm.ko": "$D/msm_drm.ko"}, "add": {},
 "add_template": "lib/modules/5.15/msm_drm.ko"}
EOS
python3 "$B/tools/edit-initramfs.py" "$SD/initramfs-e5d-display.cpio.gz" "$D/initramfs-e5l-display.cpio.gz" "$D/work/initramfs-spec.json"
python3 "$F/phase2-ufs-e4-20261130/tools/pack_boot.py" "$D/E5l-display.img" \
    "$SG/Image-r47m" "$D/initramfs-e5l-display.cpio.gz" "$D/dtb-e5l-display.dtb" "$(cat "$CMDLINE")"
python3 tools/verify-boot.py "$D/E5l-display.img" "$SG/Image-r47m" "$D/initramfs-e5l-display.cpio.gz" \
    "$D/dtb-e5l-display.dtb" "$CMDLINE" "$SG/r47m-sg.img" > payload-readback.txt
python3 "$B/tools/offline-gate.py" "$B/kernel/vmlinux" "$B/kernel/modules.builtin" "$D/E5l-display.img" > offline-gate.txt
