#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
export PYTHONDONTWRITEBYTECODE=1
kdir=/tmp/e5d9-v8-kernel-out
base=../slice-combined-v2.17
v215=../slice-combined-v2.15
v214=../slice-combined-v2.14
v213=../slice-combined-v2.13
v212=../slice-combined-v2.12
v211=../slice-combined-v2.11
v210=../slice-combined-v2.10
offline_gate=../../review-r47-qseecom-module-20261201/tools/offline-gate.py

[[ $(sha256sum "$kdir/vmlinux" | cut -d ' ' -f 1) == e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92 ]]
(cd "$base" && sha256sum --strict -c SHA256SUMS) > logs/base-preservation.log
rg -q 'MODPOST .*Module.symvers' logs/strict-modules-build-v218.log
if rg -q 'ERROR:|error:|WARNING:|warning:|undefined!' logs/strict-modules-build-v218.log; then
    printf '%s\n' 'Strict build emitted diagnostics' >&2
    exit 1
fi
./build-init.sh work/verify-init-v218 > logs/init-rebuild.log 2>&1
cmp work/init-v218 work/verify-init-v218
gcc -O2 -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-parameter \
    -o work/capture-replay tools/capture-replay.c
./work/capture-replay "$v210/run2/parsed/reserve5-v26-log.txt" work/replay-tail.bin \
    | tee logs/capture-replay.log
python3 tools/verify-capture.py work/replay-tail.bin \
    "$v211/run1/oplusreserve5.raw" "$v212/run1/oplusreserve5.raw" \
    "$v213/run1/oplusreserve5.raw" "$v214/run1/oplusreserve5.raw" \
    "$v215/run1/oplusreserve5.raw" "$base/run1/oplusreserve5.raw" \
    | tee logs/capture-gate.log
python3 tools/parse_reserve5_v26.py work/replay-tail.bin \
    --outdir work/replay-parse --stem replay \
    | tee logs/parser-replay.log
python3 pack-combined-v218.py --verify | tee logs/packed-readback.log
python3 tools/verify-elf.py | tee logs/abi-and-probe-gate.log
python3 "$offline_gate" "$kdir/vmlinux" "$kdir/modules.builtin" work/readback.cpio.gz \
    | tee logs/offline-gate.log
rg -q 'RESULT PASS' logs/offline-gate.log
if [[ -f SHA256SUMS ]]; then
    sha256sum --strict -c SHA256SUMS
fi
printf '%s\n' 'VERIFY PASS'
