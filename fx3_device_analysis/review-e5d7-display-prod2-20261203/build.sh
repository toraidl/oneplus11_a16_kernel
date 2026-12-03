#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"

mkdir -p logs work
./build-modules.sh > logs/build-modules.log 2>&1
kernel_src="$(dirname "$(dirname "$PWD")")/oneplus11_a16/kernel_platform/msm-kernel"
cc -O2 -Wall -I"$kernel_src/tools/bootconfig/include" \
    "$kernel_src/tools/bootconfig/main.c" "$kernel_src/lib/bootconfig.c" \
    -o work/bootconfig
python3 -B pack.py > logs/pack.log 2>&1
python3 -B verify.py > logs/verify.log 2>&1
sha256sum -c SHA256SUMS
