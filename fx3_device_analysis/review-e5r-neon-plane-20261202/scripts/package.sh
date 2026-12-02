#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
D=$PWD
F=${D%/*}
B=$F/review-r47-qseecom-module-20261201
K=$F/review-r47m-qseecomd-20261202
RD=$F/review-r47msg-display-stagec-20261202/initramfs-e5c-display.cpio.gz
DT=$F/review-r47msg-display-stagec1-20261202/dt/dtb-e5d-display.dtb
CMD=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
sha256sum -c - <<EOS
7d14ed96ddb3fd359f74c4c6ac024f1db40990f286e83393dff438291e95dca7  $RD
4477aa2e3845611be581ccb42041b3873edbd74ef51e37e97615858dcbefcb10  $DT
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  $CMD
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $K/Image-r47m
EOS
cp src/display-drivers/msm/msm_drm.ko msm_drm.ko
python3 - <<PY > work/initramfs-spec.json
import json
print(json.dumps({
  "replace": {
    "lib/modules/5.15/msm_drm.ko": "$D/msm_drm.ko",
    "lib/modules/5.15/arm_smmu.ko": "$D/arm_smmu.ko",
  },
  "add": {},
  "add_template": "lib/modules/5.15/msm_drm.ko",
}))
PY
cat work/initramfs-spec.json
python3 "$B/tools/edit-initramfs.py" "$RD" work/initramfs-e5r.cpio.gz work/initramfs-spec.json
python3 "$F/phase2-ufs-e4-20261130/tools/pack_boot.py" E5r-neon-plane.img \
    "$K/Image-r47m" work/initramfs-e5r.cpio.gz "$DT" "$(cat "$CMD")"
python3 scripts/verify-boot.py E5r-neon-plane.img "$K/Image-r47m" work/initramfs-e5r.cpio.gz \
    "$DT" "$CMD" "$K/r47m-sg.img" > payload-readback.txt
python3 "$B/tools/offline-gate.py" "$B/kernel/vmlinux" "$B/kernel/modules.builtin" E5r-neon-plane.img > offline-gate.txt
grep -qx 'RESULT PASS' offline-gate.txt
