#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
base=../slice-combined-v2.15
pin=/tmp/e5d9-v8-kernel-out
ndk=${NDK:-/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin}
mkdir -p work logs
[[ $(sha256sum "$pin/vmlinux" | cut -d ' ' -f 1) == e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92 ]]
(cd "$base" && sha256sum --strict -c SHA256SUMS) > logs/base-preservation.log
cmp "$base/tools/phase-capture.inc" tools/phase-capture.inc
./build-init.sh work/verify
for elf in init-v216 fx3-drm-test; do
    if [[ -f work/$elf ]]; then
        cmp "work/$elf" "work/verify/$elf"
    else
        cp "work/verify/$elf" "work/$elf"
    fi
done
"$ndk/aarch64-linux-android35-clang" -static -O2 -Wall -Wextra -Werror -I ../.. \
    ../slice-combined-v2.9/src/fx3-drm-test-v2.2.c -o work/legacy-helper
python3 pack-combined-v216.py --verify | tee logs/packed-readback.log
python3 tools/verify-reset-path.py "$ndk/llvm-objdump" work/readback-init > logs/reset-path.log
head -n 1 logs/reset-path.log
gcc -O2 -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-parameter \
    -o work/capture-replay tools/capture-replay.c
work/capture-replay ../slice-combined-v2.10/run2/parsed/reserve5-v26-log.txt \
    work/replay-tail.bin | tee logs/capture-replay.log
v215_reserve="$base/run1/oplusreserve5.raw"
if [[ ! -f $v215_reserve ]]; then
    v215_reserve=work/v215-reserve.raw
    gzip -dc "$base/run1/oplusreserve5.raw.gz" > "$v215_reserve"
fi
python3 tools/verify-capture.py work/replay-tail.bin \
    ../slice-combined-v2.11/run1/oplusreserve5.raw \
    ../slice-combined-v2.12/run1/oplusreserve5.raw \
    ../slice-combined-v2.13/run1/oplusreserve5.raw \
    ../slice-combined-v2.14/run1/oplusreserve5.raw \
    "$v215_reserve" | tee logs/capture-gate.log
python3 tools/parse_reserve5_v26.py work/replay-tail.bin \
    --outdir work/replay-parse --stem replay | tee logs/parser-replay.log
python3 ../../review-r47-qseecom-module-20261201/tools/offline-gate.py \
    "$pin/vmlinux" "$pin/modules.builtin" work/readback.cpio.gz | tee logs/offline-gate.log
rg -q 'RESULT PASS' logs/offline-gate.log
if [[ -f SHA256SUMS ]]; then
    sha256sum --strict -c SHA256SUMS
fi
printf '%s\n' 'VERIFY PASS'
