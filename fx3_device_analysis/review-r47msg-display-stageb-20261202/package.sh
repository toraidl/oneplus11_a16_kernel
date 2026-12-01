#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
D=$PWD
F=${D%/*}
A=$F/review-r47msg-display-stagea-20261202
B=$F/review-r47-qseecom-module-20261201
SG=$F/review-r47m-qseecomd-20261202
DTB=$F/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb
CMDLINE=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
python3 prepare-ramdisk.py
python3 "$B/tools/edit-initramfs.py" "$SG/initramfs-r47m-sg.cpio.gz" \
    "$D/initramfs-e5c.cpio.gz" "$D/work/initramfs-spec.json"
python3 "$F/phase2-ufs-e4-20261130/tools/pack_boot.py" "$D/E5c-original-dtb.img" \
    "$SG/Image-r47m" "$D/initramfs-e5c.cpio.gz" "$DTB" "$(cat "$CMDLINE")"
python3 "$B/tools/verify-boot.py" "$D/E5c-original-dtb.img" "$SG/Image-r47m" \
    "$D/initramfs-e5c.cpio.gz" "$DTB" "$CMDLINE" "$SG/r47m-sg.img" > payload-readback.txt
python3 "$B/tools/offline-gate.py" "$B/kernel/vmlinux" "$B/kernel/modules.builtin" \
    "$D/E5c-original-dtb.img" > verification.txt
python3 prepare-ramdisk.py --readback >> payload-readback.txt
