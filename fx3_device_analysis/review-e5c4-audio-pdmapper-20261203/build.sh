#!/usr/bin/env bash
# E5C4 input staging + helper build. E5C4 changes no kernel module, DTB,
# Image, command line, fstab, vendor or system file: it replaces the
# ramdisk helper `fx3-drm-test` with an E5C4 build that keeps the E5BQ ADSP
# start logic (6 s floor, 8 s observe, checkpoints, +130 s watchdog) and
# additionally spawns stock /vendor/bin/pd-mapper from the helper path.
# No compilation of kernel modules is performed; the five E5BV module
# binaries are reused byte-identically.
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
e5bv=$analysis/review-e5bv-audio-qrtr-20261203
base_img=$e5bv/E5BV-kona-audio-qrtr.img
base_sha=cda6e6028f1f520d92b3cd0f2864275f346b86bf38cdd0054c143adb0ea60e35
stock_rc=$analysis/pedm00-3002/vendor-extracted/vendor/etc/init/hw/init.target.rc
ndk=/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin

mkdir -p "$review/logs" "$review/modules" "$review/work" "$review/work/tmp" "$review/src"

# 1. The E5BV base image must be the reviewed one.
echo "$base_sha  $base_img" | sha256sum -c -

# 2. Module inputs: E5C4 reuses the exact E5BV-built binaries (3 replaced +
#    2 added modules). No rebuild or relink is performed; byte-identity is
#    asserted file by file and again by pack.py against the packed ramdisk.
for name in qcom_glink.ko pdr_interface.ko frpc-adsprpc.ko qrtr.ko qrtr-smd.ko; do
    cmp "$e5bv/modules/$name" "$review/modules/$name"
done

# 3. Module build sources stay pinned to the E5BV inputs.
(cd "$analysis/.." && sha256sum -c "$review/src/build-inputs.sha256")

# 4. Stage the stock vendor rc reference (read-only; never modified). The
#    stock service definition is the audit anchor for the helper-spawned
#    mapper (user/group/class unchanged, only the starter changes).
cp "$stock_rc" "$review/work/stock-init.target.rc"
grep -q '^service vendor.pd_mapper /vendor/bin/pd-mapper$' "$review/work/stock-init.target.rc"
grep -q '^on post-fs$' "$review/work/stock-init.target.rc"

# 5. Build the E5C4 helper (static, same flags as E5BQ).
grep -q '#define START_FLOOR 6000' "$review/src/fx3-e5c4-start.c"
grep -q 'spawn_pd_mapper' "$review/src/fx3-e5c4-start.c"
grep -q 'MAPPER_PATH "/vendor/bin/pd-mapper"' "$review/src/fx3-e5c4-start.c"
"$ndk/aarch64-linux-android35-clang" -static -O2 -Wall -Wextra -Werror \
    -I "$analysis" "$review/src/fx3-e5c4-start.c" -o "$review/work/fx3-drm-test"
hs="$review/work/fx3-drm-test"
for marker in 'FX3E5C4 pd_mapper spawn' '/vendor/bin/pd-mapper' 'pd_mapper exec_enter' \
    'fx3-e5bq-diag.txt' 'FX3E5C4 watchdog reboot=RB_AUTOBOOT'; do
    grep -qaF "$marker" "$hs" || { printf 'helper missing marker: %s\n' "$marker" >&2; exit 1; }
done
# The helper must carry the new spawn logic (pack.py audits the exact
# one-record CPIO delta against E5BV).

printf 'E5C4 inputs staged: E5BV base %s, 5/5 modules identical, helper built %s bytes.\n' \
    "$base_sha" "$(stat -c%s "$hs")" | tee "$review/logs/build.log"
sha256sum "$review/work/fx3-drm-test" | tee -a "$review/logs/build.log"
