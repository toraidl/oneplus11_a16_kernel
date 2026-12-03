#!/usr/bin/env bash
set -euo pipefail
D=$(cd -- "$(dirname -- "$0")" && pwd)
"$D/build-module.sh" > "$D/module-build.log" 2>&1
"$D/build-kernel-image.sh" > "$D/image-build-prepared.log" 2>&1
{
    printf '%s\n' '=== display module build ==='
    cat "$D/module-build.log"
    printf '%s\n' '=== kernel Image build using E5D8 prepared output ==='
    cat "$D/image-build-prepared.log"
} > "$D/build.log"
