#!/usr/bin/env bash
set -euo pipefail
ulimit -c 0
cd "$(dirname "$0")"
mkdir -p logs work
{
    printf '$ python3 -B pack-battery-stage4.py --verify\n'
    python3 -B pack-battery-stage4.py --verify
} 2>&1 | tee logs/pack-verify.log
cc -std=gnu11 -O2 -Wall -Wextra -Werror -Wno-unused-function tools/replay-stage4.c -o work/replay-stage4
cc -std=gnu11 -O2 -Wall -Wextra -Werror tools/test-stage4-probe.c -o work/test-stage4-probe
work/test-stage4-probe | tee logs/probe-test.log
work/replay-stage4 ../slice-battery-stage3/run1/reserve5-stage3-log.txt \
    ../slice-battery-stage2/run1/reserve5-v26-log.txt work/replay.tail.bin work/torn.tail.bin \
    | tee logs/replay.log
python3 -B tools/check-replay.py work/replay.tail.bin work/torn.tail.bin | tee logs/replay-readback.log
sha256sum -c SHA256SUMS | tee logs/sha256-check.log
