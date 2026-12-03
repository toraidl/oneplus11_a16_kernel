#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"

mkdir -p logs
./build-modules.sh > logs/build-modules.log 2>&1
kernel_dir="$(dirname "$(dirname "$PWD")")/oneplus11_a16/kernel_platform/msm-kernel"
cc -O2 -Wall -I"$kernel_dir/tools/bootconfig/include" \
    "$kernel_dir/tools/bootconfig/main.c" "$kernel_dir/lib/bootconfig.c" \
    -o work/bootconfig
python3 -B pack.py > logs/pack.log 2>&1
python3 -B verify.py > logs/verify.log 2>&1
sha256sum -c SHA256SUMS
