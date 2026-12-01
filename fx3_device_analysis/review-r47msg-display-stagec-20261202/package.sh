#!/usr/bin/env bash
# Repackage E5c: r47m Image + Stage B 69-module initramfs (msm_drm.ko replaced)
# + display-patched base DTB + r38 cmdline.  Offline only.
set -euo pipefail
cd -- "$(dirname -- "$0")"
D=$PWD
F=${D%/*}
B=$F/review-r47-qseecom-module-20261201
SG=$F/review-r47m-qseecomd-20261202
SB=$F/review-r47msg-display-stageb-20261202
CMDLINE=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
sha256sum -c - <<EOF
aff94d92175c20d66a5b4501424e8feebb84079815c1f883ef4fa0e603b92b4c  $SB/initramfs-e5c.cpio.gz
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $SG/Image-r47m
EOF
rm -f initramfs-e5c-display.cpio.gz E5c-display-dt.img payload-readback.txt
./tools/build-dtb.sh > logs/build-dtb.log 2>&1
cat > work/initramfs-spec.json <<EOF
{"replace": {"lib/modules/5.15/msm_drm.ko": "$D/msm_drm.ko"}, "add": {},
 "add_template": "lib/modules/5.15/msm_drm.ko"}
EOF
python3 "$B/tools/edit-initramfs.py" "$SB/initramfs-e5c.cpio.gz" "$D/initramfs-e5c-display.cpio.gz" \
    "$D/work/initramfs-spec.json"
python3 "$F/phase2-ufs-e4-20261130/tools/pack_boot.py" "$D/E5c-display-dt.img" \
    "$SG/Image-r47m" "$D/initramfs-e5c-display.cpio.gz" "$D/dt/dtb-e5c-display.dtb" "$(cat "$CMDLINE")"
python3 tools/verify-boot.py "$D/E5c-display-dt.img" "$SG/Image-r47m" \
    "$D/initramfs-e5c-display.cpio.gz" "$D/dt/dtb-e5c-display.dtb" "$CMDLINE" "$SG/r47m-sg.img" \
    > payload-readback.txt
python3 tools/ramdisk-readback.py >> payload-readback.txt
python3 "$B/tools/offline-gate.py" "$B/kernel/vmlinux" "$B/kernel/modules.builtin" \
    "$D/E5c-display-dt.img" > logs/offline-gate.log
python3 tools/dt-gate.py "$D/work/rd/lib/modules/5.15" > logs/dt-gate.log
