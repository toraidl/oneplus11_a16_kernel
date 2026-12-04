#!/usr/bin/env bash
# Offline proof that the v2.6 /init checkpoint channel survives main-log
# saturation and a torn checkpoint write.  Replays the recorded sscrpcd storm
# from run2/logcat-all.txt + run5/dmesg-s2.txt through the real logger TU.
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
	-o work/init-v26 tools/init-v26.c 2>&1 | tee logs/init-build.log

gcc -O2 -Wall -Wextra -Wno-unused-parameter -Wno-unused-function \
	-o work/fx3-logger-host-test tools/fx3-logger-host-test.c \
	2>&1 | tee logs/host-test-build.log

./work/fx3-logger-host-test "$v25/run2/logcat-all.txt" \
	"$v25/run5/dmesg-s2.txt" validation/oplusreserve5-v26-sim.raw \
	validation/expected-checkpoints.txt 2>&1 | tee logs/host-test-run.log

python3 tools/parse_reserve5_v26.py validation/oplusreserve5-v26-sim.raw \
	--outdir validation --stem sim > logs/parse-sim.log 2>&1
python3 tools/check-capture-validation.py validation/sim-report.json \
	validation/expected-checkpoints.txt 2>&1 | tee validation/capture-validation.log

gzip -9 -n -k -f validation/oplusreserve5-v26-sim.raw
sha256sum validation/oplusreserve5-v26-sim.raw \
	validation/oplusreserve5-v26-sim.raw.gz \
	validation/sim-report.json validation/sim-records.jsonl \
	> validation/SHA256SUMS
printf '%s\n' 'CAPTURE RETENTION GATE PASS (offline replay + torn-write recovery)'
