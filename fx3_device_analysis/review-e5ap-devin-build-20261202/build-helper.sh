#!/usr/bin/env bash
# Gate 4: static AArch64 helper, -O2 -Wall -Wextra -Werror (NDK r28c, API 35).
set -euo pipefail
R=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$R")
CC=/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang
U=$F/review-e5af-drm-vblank-20261202   # drm/drm.h, drm_fourcc.h, drm_mode.h (same headers as E5al/E5ao)
out=${1:-$R/work/fx3-drm-test}
echo "+ $CC -static -O2 -Wall -Wextra -Werror -I$U patches/fx3-drm-test.c -o $out"
"$CC" --version | head -1
rc=0
"$CC" -static -O2 -Wall -Wextra -Werror -I"$U" "$R/patches/fx3-drm-test.c" -o "$out" 2>&1 || rc=$?
echo "rc=$rc"
file "$out"
sha256sum "$out"
exit "$rc"
