#!/usr/bin/env bash
# E5C0 input staging. E5C0 changes no kernel module, helper, DTB, Image or
# command line: it adds one ramdisk-root init overlay rc to the E5BV image.
# This script therefore performs no compilation. It verifies the E5BV base
# image hash, reuses the five E5BV module binaries byte-identically, and stages
# the stock vendor service reference used by pack.py for audit.
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
e5bv=$analysis/review-e5bv-audio-qrtr-20261203
base_img=$e5bv/E5BV-kona-audio-qrtr.img
base_sha=cda6e6028f1f520d92b3cd0f2864275f346b86bf38cdd0054c143adb0ea60e35
stock_rc=$analysis/pedm00-3002/vendor-extracted/vendor/etc/init/hw/init.target.rc

mkdir -p "$review/logs" "$review/modules" "$review/work" "$review/work/tmp" "$review/src"

# 1. The E5BV base image must be the reviewed one.
echo "$base_sha  $base_img" | sha256sum -c -

# 2. Module inputs: E5C0 reuses the exact E5BV-built binaries (3 replaced +
#    2 added modules). No rebuild or relink is performed; byte-identity is
#    asserted file by file and again by pack.py against the packed ramdisk.
for name in qcom_glink.ko pdr_interface.ko frpc-adsprpc.ko qrtr.ko qrtr-smd.ko; do
    cmp "$e5bv/modules/$name" "$review/modules/$name"
done

# 3. Module build sources stay pinned to the E5BV inputs.
(cd "$analysis/.." && sha256sum -c "$review/src/build-inputs.sha256")

# 4. Stage the stock vendor rc reference (read-only; never modified).
cp "$stock_rc" "$review/work/stock-init.target.rc"
grep -q '^service vendor.pd_mapper /vendor/bin/pd-mapper$' "$review/work/stock-init.target.rc"
grep -q '^on post-fs$' "$review/work/stock-init.target.rc"

printf 'E5C0 inputs staged: E5BV base %s, 5/5 modules identical, stock rc reference staged.\n' "$base_sha" | tee "$review/logs/build.log"
