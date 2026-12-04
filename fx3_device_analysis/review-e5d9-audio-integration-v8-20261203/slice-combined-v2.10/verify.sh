#!/usr/bin/env bash
# v2.10 offline gate: ramdisk /init-only diagnostic over v2.9.
# No device, no flash, no boot, no commit, no push, no delegation.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
K=/tmp/e5d9-v8-kernel-out
CONFIG=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/.config
KERNEL_SRC=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common
VMLINUX_SHA=e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92
INIT_SHA=52d11a3070eca8f44620f640c894d6be816ce7204a715085ce91d8b2ad80b87b
BOOT_SHA=0c220fd4a9d41b1f0ca32a1847c338b0f50189543032455c15dcd69bad29a004
V29=../slice-combined-v2.9
NDK=/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin
export PYTHONDONTWRITEBYTECODE=1
mkdir -p logs

# 1. Pinned kernel identity and the sysctl knobs this /init writes.
[[ $(sha256sum "$K/vmlinux" | cut -c1-64) == "$VMLINUX_SHA" ]]
rg -q '^CONFIG_SMP=y$' "$CONFIG"
rg -q '^CONFIG_SYSCTL=y$' "$CONFIG"
rg -q '^CONFIG_PROC_SYSCTL=y$' "$CONFIG"
rg -q '^CONFIG_LOCKUP_DETECTOR=y$' "$CONFIG"
rg -q '^CONFIG_SOFTLOCKUP_DETECTOR=y$' "$CONFIG"
rg -q '^CONFIG_DETECT_HUNG_TASK=y$' "$CONFIG"
rg -q '^CONFIG_BOOTPARAM_HUNG_TASK_PANIC_VALUE=0$' "$CONFIG"
rg -q '"hung_task_timeout_secs"' "$KERNEL_SRC/kernel/hung_task.c"
rg -q '"hung_task_all_cpu_backtrace"' "$KERNEL_SRC/kernel/hung_task.c"
rg -q '"hung_task_panic"' "$KERNEL_SRC/kernel/hung_task.c"
rg -q '\.procname\s*=\s*"softlockup_all_cpu_backtrace"' "$KERNEL_SRC/kernel/sysctl.c"
vm_strings=$(mktemp)
trap 'rm -f "$vm_strings"' EXIT
strings -n 8 "$K/vmlinux" > "$vm_strings"
for s in hung_task_timeout_secs hung_task_all_cpu_backtrace hung_task_panic softlockup_all_cpu_backtrace; do
  rg -qxF "$s" "$vm_strings"
done
echo "PASS kernel identity and sysctl names"

# 2. /init source: only additive vs v2.9, the exact three writes, no panic write.
removed=$(diff "$V29/tools/init-v27.c" tools/init-v210.c | grep -c '^<' || true)
[[ "$removed" == 0 ]]
rg -q '^#define SYSCTL_HUNG_TIMEOUT_SECS 10UL$' tools/init-v210.c
rg -q '^#define SYSCTL_CPU_BACKTRACE 1UL$' tools/init-v210.c
rg -q 'sysctl_knob\(pfd, "hung_task_timeout_secs", 1, SYSCTL_HUNG_TIMEOUT_SECS,' tools/init-v210.c
rg -q 'sysctl_knob\(pfd, "hung_task_all_cpu_backtrace", 1, SYSCTL_CPU_BACKTRACE,' tools/init-v210.c
rg -q 'sysctl_knob\(pfd, "softlockup_all_cpu_backtrace", 1, SYSCTL_CPU_BACKTRACE,' tools/init-v210.c
rg -q 'sysctl_knob\(pfd, "hung_task_panic", 0, 0,' tools/init-v210.c
! rg -q 'sysctl_knob\(pfd, "hung_task_panic", 1' tools/init-v210.c
rg -q 'sysctl_arm_child\(\);' tools/init-v210.c
rg -q 'SYSCTL_ARM_FORK_FAIL' tools/init-v210.c
rg -q 'kmsg_head_retain\(rbuf, \(u32\)n\);' tools/init-v210.c
echo "PASS init source delta is additive; three writes; no hung_task_panic write"

# 3. Warning-free, reproducible device build of the /init ELF.
$NDK/aarch64-linux-android35-clang -static -O2 -Wall -Wextra -Werror \
  -Wno-unused-command-line-argument -nostdlib -fno-stack-protector -fno-builtin \
  -no-pie -Wl,-z,norelro -o /tmp/init-v210-verify tools/init-v210.c > logs/init-v210-verify-build.log 2>&1
cmp /tmp/init-v210-verify work/init-v210
[[ $(sha256sum work/init-v210 | cut -c1-64) == "$INIT_SHA" ]]
echo "PASS init ELF builds warning-free and reproduces $INIT_SHA"

# 4. Markers that must be present in the ELF.
init_strings=$(mktemp)
strings -n 6 work/init-v210 > "$init_strings"
# Short literals (for example "proc=mounted") are emitted as immediate stores at
# -O2 and never appear as text, so only pointer-passed literals are checked here.
# The branch behaviour is proven by the host test of the same block text.
for s in 'FX3E5D10 sysctl_confirm proc_wait_ms=' 'FX3E5D10 kmsg_head_full' \
  '/fx3-kmsg-after-populate.log' 'hung_task_timeout_secs' 'hung_task_all_cpu_backtrace' \
  'softlockup_all_cpu_backtrace' 'hung_task_panic' 'self/status' ; do
  rg -qF "$s" "$init_strings"
done
rm -f "$init_strings"
echo "PASS ELF markers"

# 5. Host tests on the real /init source (capture channel + sysctl + hung-task latch).
bash tools/run-capture-validation-v210.sh > logs/capture-gate-v210.log 2>&1
rg -q 'CAPTURE RETENTION GATE PASS' logs/capture-gate-v210.log
rg -q 'CAPTURE VALIDATION PASS' logs/capture-gate-v210.log
cmp validation/expected-checkpoints-v27.txt "$V29/validation/expected-checkpoints-v27.txt"
cmp validation/recovered-checkpoints-v27.txt "$V29/validation/recovered-checkpoints-v27.txt"
cmp validation/sim-v27-records.jsonl "$V29/validation/sim-v27-records.jsonl"
echo "PASS v2.7 checkpoint channel unchanged (capture gate, byte-identical to v2.9 baseline)"

python3 tools/gen-hungtask-latch-test-v210.py > /dev/null
gcc -O2 -Wall -Wextra -Wno-unused-parameter -Wno-unused-function \
  -o work/fx3-hungtask-latch-test-v210 tools/fx3-hungtask-latch-test-v210.c > logs/hungtask-latch-test-build.log 2>&1
./work/fx3-hungtask-latch-test-v210 > logs/hungtask-latch-test-run.log 2>&1
rg -q '^HUNGTASK LATCH TEST PASS$' logs/hungtask-latch-test-run.log
echo "PASS hung-task latch, head-keep cap and filters (host test on real /init)"

python3 tools/gen-sysctl-arm-test-v210.py > /dev/null
gcc -O2 -Wall -Wextra -Wno-unused-parameter -Wno-unused-function \
  -o work/fx3-sysctl-arm-test-v210 tools/fx3-sysctl-arm-test-v210.c > logs/sysctl-arm-test-build.log 2>&1
./work/fx3-sysctl-arm-test-v210 > logs/sysctl-arm-test-run.log 2>&1
rg -q '^SYSCTL ARM TEST PASS$' logs/sysctl-arm-test-run.log
echo "PASS sysctl arming: mounted, missing knob, and timeout paths (host test on real block)"

# 6. Packed image: Image, DTB, bootconfig, modules identical; only init changed.
python3 pack-combined-v210.py --verify > logs/verify-pack-v210.log 2>&1
rg -q '^VERIFY PASS$' logs/verify-pack-v210.log
rg -q 'exactly one changed member: \[b.init.\]' logs/verify-pack-v210.log
rg -q 'Image section is 94c4cc16 \(unchanged\)' logs/verify-pack-v210.log
rg -q 'DTB section is 8f5378f8 \(unchanged\)' logs/verify-pack-v210.log
[[ $(sha256sum boot.img | cut -c1-64) == "$BOOT_SHA" ]]
echo "PASS packed image identity ($BOOT_SHA)"

# 7. v2.9 preserved, unchanged.
(cd "$V29" && sha256sum --strict -c SHA256SUMS) > logs/v29-preservation-gate.log 2>&1
rg -q '^boot.img: OK$' logs/v29-preservation-gate.log
echo "PASS v2.9 preserved"

# 8. Deliverable checksums.
sha256sum --strict -c SHA256SUMS
printf '%s\n' 'VERIFY PASS (v2.10 init-only sysctl arming + head-keep, host tests, capture gate, packed identity, SHA256SUMS)'
