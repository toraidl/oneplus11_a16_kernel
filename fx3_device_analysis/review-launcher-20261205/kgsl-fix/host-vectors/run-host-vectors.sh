#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
CC=${CC:-gcc}
mkdir -p host-vectors/build
"$CC" -O2 -Wall -Wextra -Werror \
    -I"$PWD/work/graphics-kernel/include/uapi" \
    host-vectors/kgsl_gpu_command_vectors.c \
    -o host-vectors/build/kgsl_gpu_command_vectors
host-vectors/build/kgsl_gpu_command_vectors > host-vectors/vectors.raw.txt
python3 host-vectors/evaluate_vectors.py \
    host-vectors/vectors.raw.txt host-vectors/results.json
cat host-vectors/results.json
