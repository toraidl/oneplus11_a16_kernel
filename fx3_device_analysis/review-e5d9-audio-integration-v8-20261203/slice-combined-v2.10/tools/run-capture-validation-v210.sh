#!/usr/bin/env bash
# Offline proof that the v2.7 /init checkpoint channel:
#   * replays the recorded 69k-line flood + sscrpcd dev_open storm;
#   * freezes the 445-page main ring;
#   * recovers the full post-populate_enter sequence (11 child enters,
#     10 exits, non-FX3 WARN/oops/register dump) from the 64-slot FX3CKP01
#     ring while sscrpcd dev_open lines are filtered;
#   * recovers all earlier valid records around an interrupted tail write;
#   * preserves boot-ID/CRC binding and the independent heartbeat.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")
cd "$root"
v25=../slice-combined-v2.5
mkdir -p validation logs
NDK=${NDK:-/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin}

$NDK/aarch64-linux-android35-clang -static -O2 -Wall -Wextra \
	-Wno-unused-command-line-argument -nostdlib -fno-stack-protector \
	-fno-builtin -no-pie -Wl,-z,norelro \
	-o work/init-v210 tools/init-v210.c 2>&1 | tee logs/init-v210-build.log

gcc -O2 -Wall -Wextra -Wno-unused-parameter -Wno-unused-function \
	-o work/fx3-logger-host-test-v210 tools/fx3-logger-host-test-v210.c \
	2>&1 | tee logs/host-test-v210-build.log

./work/fx3-logger-host-test-v210 "$v25/run2/logcat-all.txt" \
	"$v25/run5/dmesg-s2.txt" validation/oplusreserve5-v27-sim.raw \
	validation/expected-checkpoints-v27.txt 2>&1 | tee logs/host-test-run-v27.log

python3 tools/parse_reserve5_v26.py validation/oplusreserve5-v27-sim.raw \
	--outdir validation --stem sim-v27 > logs/parse-sim-v27.log 2>&1
python3 tools/check-capture-validation-v27.py validation/sim-v27-report.json \
	validation/expected-checkpoints-v27.txt 2>&1 | tee validation/capture-validation-v27.log

gzip -9 -n -k -f validation/oplusreserve5-v27-sim.raw
sha256sum validation/oplusreserve5-v27-sim.raw \
	validation/oplusreserve5-v27-sim.raw.gz \
	validation/sim-v27-report.json validation/sim-v27-records.jsonl \
	validation/expected-checkpoints-v27.txt \
	validation/expected-checkpoints-v27.txt.meta \
	validation/recovered-checkpoints-v27.txt \
	> validation/SHA256SUMS
printf '%s\n' 'CAPTURE RETENTION GATE PASS (v2.7 latch + replay + torn-write recovery)'
