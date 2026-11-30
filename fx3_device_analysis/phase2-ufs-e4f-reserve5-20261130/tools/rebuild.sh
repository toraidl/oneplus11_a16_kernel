#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
E4="$ROOT/fx3_device_analysis/phase2-ufs-e4-20261130/candidate"
CLANG="$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang"

"$CLANG" --target=aarch64-linux-android21 -nostdlib -static -fuse-ld=lld \
  -Wl,-e,_start -Wl,--build-id=none -Wl,-z,max-page-size=4096 \
  -fno-builtin -fno-stack-protector -fno-pic -fno-PIE -O2 \
  "$HERE/source/init_e4f.c" -o "$HERE/candidate/init"
python3 "$HERE/tools/build_initramfs.py" \
  "$E4/initramfs-stock-e4.cpio" "$HERE/candidate/init" \
  "$HERE/candidate/initramfs-stock-e4f.cpio" \
  "$HERE/candidate/initramfs-stock-e4f.cpio.gz" \
  --json "$HERE/candidate/build-initramfs.json"
python3 "$HERE/tools/pack_boot.py" \
  "$HERE/candidate/phase2-ufs-e4f.img" "$E4/kernel.Image" \
  "$HERE/candidate/initramfs-stock-e4f.cpio.gz" \
  "$E4/dtb-v3e-clockfix.dtb" "$(cat "$E4/cmdline.txt")"
