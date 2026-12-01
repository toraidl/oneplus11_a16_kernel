#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
R15="$ROOT/fx3_device_analysis/e4f-r15-qnoc-before-ufs-20261201/candidate"
BASE="$ROOT/fx3_device_analysis/phase2-ufs-e4-20261130/candidate"
CLANG="$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang"

"$CLANG" --target=aarch64-linux-android21 -nostdlib -static -fuse-ld=lld \
  -Wl,-e,_start -Wl,--build-id=none -Wl,-z,max-page-size=4096 \
  -fno-builtin -fno-stack-protector -fno-pic -fno-PIE -O2 \
  "$HERE/source/init_e4f.c" -o "$HERE/candidate/init"
python3 "$HERE/tools/build_r16.py" \
  "$R15/initramfs-stock-e4f-r15.cpio.gz" "$HERE/candidate/init" \
  "$BASE/kernel.Image" "$BASE/dtb-v3e-clockfix.dtb" "$BASE/cmdline.txt" \
  "$HERE/candidate/initramfs-stock-e4f-r16.cpio" \
  "$HERE/candidate/initramfs-stock-e4f-r16.cpio.gz" \
  "$HERE/candidate/phase2-ufs-e4f-r16.img"
