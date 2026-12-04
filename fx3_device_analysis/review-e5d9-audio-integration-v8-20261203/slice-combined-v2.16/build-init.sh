#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
ndk=${NDK:-/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin}
out=${1:-work}
mkdir -p "$out" logs
cc="$ndk/aarch64-linux-android35-clang"
"$cc" -static -O2 -Wall -Wextra -Werror     -Wno-unused-command-line-argument -nostdlib -fno-stack-protector -fno-builtin     -no-pie -Wl,-z,norelro -o "$out/init-v216" tools/init-v216.c
"$cc" -static -O2 -Wall -Wextra -Werror -I ../..     -o "$out/fx3-drm-test" tools/fx3-drm-test.c
