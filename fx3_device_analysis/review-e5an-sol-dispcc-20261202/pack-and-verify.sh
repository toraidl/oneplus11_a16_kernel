#!/usr/bin/env bash
set -euo pipefail
D=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$D")
A=$F/review-e5am-opus-takeover-20261202
E=$F/review-e5t-dsi-build-20261202
B=$F/review-r47-qseecom-module-20261201
K=$F/review-r47m-qseecomd-20261202
BASE_IMAGE=$A/E5am-takeover.img
BASE_RAMDISK=$A/work/initramfs-e5am.cpio.gz
RAMDISK=$D/work/initramfs-e5an.cpio.gz
IMAGE=$D/E5an-dispcc-takeover.img
DTB=$E/dtb-e5s-display.dtb
CMDLINE=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
TOOLS=$B/tools
export TMPDIR="$D/work/tmp"
export PYTHONDONTWRITEBYTECODE=1

sha256sum -c <<HASH
ce08366fd11d937b061d29bfec1a6386e039b43545ff945cc08ab488223eccc4  $BASE_IMAGE
9866e8bad91767c6c6b99afdcc49d831d91cb7bfe9eb674f01e6c95d9646d62a  $BASE_RAMDISK
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $K/Image-r47m
8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66  $DTB
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  $CMDLINE
9386bddf95c2055df25f612036ec5c1db1a55c67eb5dfbb71aa9a06163420000  $A/fx3-drm-test
HASH

python3 "$E/scripts/verify-boot.py" "$BASE_IMAGE" "$K/Image-r47m" "$BASE_RAMDISK" \
  "$DTB" "$CMDLINE" "$K/r47m-sg.img" >"$D/baseline-readback.txt"

python3 - "$D" <<'PY'
import json
from pathlib import Path
import sys

d = Path(sys.argv[1])
(d / "work/initramfs-spec.json").write_text(json.dumps({
    "replace": {"lib/modules/5.15/dispcc-sm8250.ko": str(d / "dispcc-sm8250.ko")},
    "add_template": "fx3-early-adb",
}, indent=2) + "\n")
PY
python3 "$TOOLS/edit-initramfs.py" "$BASE_RAMDISK" "$RAMDISK" "$D/work/initramfs-spec.json" >"$D/initramfs-edit.log"
python3 "$F/phase2-ufs-e4-20261130/tools/pack_boot.py" "$IMAGE" "$K/Image-r47m" \
  "$RAMDISK" "$DTB" "$(cat "$CMDLINE")" >"$D/pack.log"

{
  python3 "$E/scripts/verify-boot.py" "$IMAGE" "$K/Image-r47m" "$RAMDISK" \
    "$DTB" "$CMDLINE" "$BASE_IMAGE"
  echo 'verify-boot PASS'
} >"$D/payload-readback.txt"

python3 "$D/verify-members.py" "$BASE_IMAGE" "$IMAGE" "$TOOLS" >"$D/member-readback.txt"
python3 "$D/verify-module.py" "$IMAGE" "$TOOLS" "$B/kernel/vmlinux" >"$D/module-abi.txt"
python3 "$TOOLS/offline-gate.py" "$B/kernel/vmlinux" "$B/kernel/modules.builtin" "$IMAGE" >"$D/offline-gate.txt"
rg -qx 'RESULT PASS' "$D/offline-gate.txt"

cd "$D"
sha256sum E5an-dispcc-takeover.img dispcc-sm8250.ko \
  work/initramfs-e5an.cpio.gz dispcc-kona-release-dsi0-handoff-votes.patch >SHA256SUMS
cat member-readback.txt
tail -1 module-abi.txt
tail -1 offline-gate.txt
