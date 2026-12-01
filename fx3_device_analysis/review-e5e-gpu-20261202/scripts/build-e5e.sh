#!/usr/bin/env bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
E=$(cd -- "$(dirname -- "$0")/.." && pwd)
F=$(dirname "$E")
B=$F/review-e5b-20261202
G=$F/review-r47-qseecom-module-20261201
K=$F/review-r47m-qseecomd-20261202/Image-r47m
D=$F/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb
C=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
P=$F/phase2-ufs-e4-20261130/tools/pack_boot.py
R=$B/initramfs-e5b.cpio.gz
sha256sum -c <<EOF_HASH
84acfd0a42b2009b5d9a69a05606d3b07b1669ec9e513e43831564b5b48d3f5e  $B/e5b.img
0a6e6df33fd597e6e2d0431ab3e999c58b94037c437e370032e810f680717590  $R
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $K
f7686af17a972b6d91ce7e6ef84457fe879d3985b72184067c2c1f7e4ef05786  $D
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  $C
97aba566d3174a32a45e58e4d5db127d359407b5dc6e3ca7f9845058181e7b9a  $P
fbcedf1e877f70e28f37ae0593a659b89d1c7cf42409e89840571031f0c62dc0  $G/kernel/vmlinux
faa710a5f2c8115e6924944728c84027f52c07466ec5e2d4202e75529f26cb94  $G/kernel/modules.builtin
EOF_HASH
python3 "$E/scripts/make-dtb-e5e.py" "$D" "$E/dtb-e5e-gpu.dtb"
python3 "$P" "$E/E5e-gpu.img" "$K" "$R" "$E/dtb-e5e-gpu.dtb" "$(cat "$C")"
python3 "$B/scripts/verify-e5b.py" "$E/E5e-gpu.img" "$K" "$R" "$E/dtb-e5e-gpu.dtb" "$C" "$B/e5b.img" "$R" > "$E/payload-readback.txt"
python3 "$E/scripts/verify-dtb.py" "$B/e5b.img" "$E/E5e-gpu.img"
python3 "$G/tools/offline-gate.py" "$G/kernel/vmlinux" "$G/kernel/modules.builtin" "$E/E5e-gpu.img" > "$E/offline-gate.txt"
cat "$E/payload-readback.txt" "$E/offline-gate.txt"
