#!/usr/bin/env bash
set -euo pipefail
if [ "$#" -ne 1 ]; then echo "usage: $0 BUILD_DIR" >&2; exit 2; fi
R=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
BD=$(cd -- "$1" && pwd -P)
K="$R/work/kernel-controlled"
P="$R/work/peer-Module.symvers.filtered"
KP=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e
export PATH="$KP/bin:$PATH"
export TMPDIR="$R/tmp" PYTHONDONTWRITEBYTECODE=1 CCACHE_DISABLE=1
mkdir -p "$TMPDIR"
{
  echo "build_dir=$BD"
  echo "kernel_tree=$K"
  echo "start_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  clang --version | head -2
  ld.lld --version | head -1
  sha256sum "$K/.config" "$K/Module.symvers" "$K/include/generated/utsrelease.h" "$P"
  make -C "$K" M="$BD" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- KBUILD_EXTRA_SYMBOLS="$P" -j6 V=1 modules
  rc=$?
  echo "make_rc=$rc"
  echo "end_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  exit "$rc"
} 2>&1 | tee "$BD/build.log"
