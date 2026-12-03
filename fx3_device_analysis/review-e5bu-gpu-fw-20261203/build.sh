#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"

kernel=../review-e5aw-dmaheap-20261202/kernel
bootconfig_source="$kernel/tools/bootconfig"
mkdir -p work
"${CC:-cc}" -O2 -Wall -I"$bootconfig_source/include" \
    "$bootconfig_source/main.c" "$kernel/lib/bootconfig.c" -o work/bootconfig
python3 -B pack.py
sha256sum -c SHA256SUMS
