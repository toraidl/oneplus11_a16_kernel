#!/usr/bin/env bash
set -euo pipefail

TASK=$(cd -- "$(dirname -- "$0")" && pwd -P)
BASE=/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/builds/src-baseline
FROZEN=/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/frozen/critical-artifacts
PEER=/home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-r1-20261129/source/kernel/peer-Module.symvers
CLANG_BIN=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin

mkdir -p "$TASK/logs" "$TASK/tmp" "$TASK/out" "$TASK/evidence"
export TMPDIR="$TASK/tmp" PYTHONDONTWRITEBYTECODE=1 CCACHE_DISABLE=1

printf '%s  %s\n' \
  b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f "$BASE/Module.symvers" \
  2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a "$BASE/.config" \
  8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0 "$FROZEN/vmlinux" \
  1d0f4a303c75a79b3a76a8b0150a9969b46d3c2bf2820582d986bac1fb16509e "$FROZEN/include_generated_utsrelease.h" \
  925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae "$PEER" \
  | sha256sum -c | tee "$TASK/logs/input-hash-verify.log"

if [ ! -e "$TASK/kernel/.tbu-vote-copy-complete" ]; then
  if [ -e "$TASK/kernel" ] && [ -n "$(find "$TASK/kernel" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]; then
    echo "refusing to reuse incomplete/non-empty kernel copy: $TASK/kernel" >&2
    exit 2
  fi
  mkdir -p "$TASK/kernel"
  rsync -a --safe-links \
    --exclude=/.git \
    --exclude=/certs/signing_key.pem \
    --exclude=/vmlinux \
    "$BASE/" "$TASK/kernel/" >"$TASK/logs/kernel-copy.log" 2>&1
  cp "$FROZEN/vmlinux" "$TASK/kernel/vmlinux"
  cmp "$FROZEN/Module.symvers" "$TASK/kernel/Module.symvers"
  cmp "$FROZEN/include_generated_utsrelease.h" "$TASK/kernel/include/generated/utsrelease.h"
  test ! -e "$TASK/kernel/certs/signing_key.pem"
  touch "$TASK/kernel/.tbu-vote-copy-complete"
  echo "controlled copy complete" > "$TASK/logs/copy-status.txt"
else
  cmp "$FROZEN/Module.symvers" "$TASK/kernel/Module.symvers"
  cmp "$FROZEN/include_generated_utsrelease.h" "$TASK/kernel/include/generated/utsrelease.h"
  test ! -e "$TASK/kernel/certs/signing_key.pem"
  echo "controlled copy reused after input recheck" > "$TASK/logs/copy-status.txt"
fi

export PATH="$CLANG_BIN:$PATH"
make -C "$TASK/kernel" \
  M="$TASK/modules" \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  -j6 V=1 modules 2>&1 | tee "$TASK/logs/kbuild.log"

test -s "$TASK/modules/tbu-gdsc-vote.ko"
cp "$TASK/modules/tbu-gdsc-vote.ko" "$TASK/out/tbu-gdsc-vote.ko"
cp "$TASK/modules/tbu-gdsc-vote.ko" "$TASK/tbu-gdsc-vote.ko"
sha256sum \
  "$TASK/modules/tbu-gdsc-vote.c" \
  "$TASK/modules/Makefile" \
  "$TASK/out/tbu-gdsc-vote.ko" \
  "$TASK/tbu-gdsc-vote.ko" \
  | tee "$TASK/evidence/build-artifacts.sha256"
