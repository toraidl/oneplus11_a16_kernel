#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
ndk=${NDK:-/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin}
mkdir -p work logs
"$ndk/aarch64-linux-android35-clang" -static -O2 -Wall -Wextra -Werror \
  -Wno-unused-command-line-argument -nostdlib -fno-stack-protector -fno-builtin \
  -no-pie -Wl,-z,norelro -o "${1:-work/init-v215}" tools/init-v215.c
