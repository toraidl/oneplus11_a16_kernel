#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="$ROOT/fx3_device_analysis/host-exec-gate-20261201"
QEMU="${QEMU_SYSTEM_AARCH64:-$(command -v qemu-system-aarch64 || true)}"
KERNEL="${AARCH64_GUEST_KERNEL:-}"
LIMIT="${GATE_TIMEOUT_SECONDS:-10}"

missing=()
[[ -x "$QEMU" ]] || missing+=("qemu-system-aarch64 (set QEMU_SYSTEM_AARCH64 if outside PATH)")
[[ -n "$KERNEL" && -r "$KERNEL" ]] || missing+=("generic AArch64 Linux kernel for QEMU machine virt (set AARCH64_GUEST_KERNEL)")
[[ -x "$OUT/build/fixed-init.from-boot-image" ]] || missing+=("run ./build_gate.sh first")
[[ -x "$OUT/build/seccomp_exec" ]] || missing+=("run ./build_gate.sh to build host seccomp launcher")
if ((${#missing[@]})); then
  printf 'GATE_NOT_RUN: missing prerequisites\n' | tee "$OUT/logs/run-prerequisite-check.txt"
  printf '  - %s\n' "${missing[@]}" | tee -a "$OUT/logs/run-prerequisite-check.txt"
  exit 77
fi

if ! "$QEMU" --version > "$OUT/logs/qemu-version.txt" 2>&1; then
  echo "GATE_NOT_RUN: qemu version probe failed" | tee "$OUT/logs/run-prerequisite-check.txt"
  exit 77
fi

run_case() {
  local label="$1" archive="$2" log="$OUT/logs/$1.serial.log" rc
  local -a cmd=(timeout --signal=TERM --kill-after=1s "${LIMIT}s"
    "$OUT/build/seccomp_exec" "$QEMU"
    -machine virt -cpu cortex-a57 -m 256M -accel tcg,thread=single
    -kernel "$KERNEL" -initrd "$archive"
    -append 'console=ttyAMA0,115200 printk.time=1 panic=-1'
    -nographic -monitor none -net none -no-reboot
    -sandbox on,obsolete=deny,elevateprivileges=deny,spawn=deny,resourcecontrol=deny)
  {
    printf 'CASE=%s\nQEMU=%s\nKERNEL=%s\nTIMEOUT=%ss\nCOMMAND=' "$label" "$QEMU" "$KERNEL" "$LIMIT"
    printf '%q ' "${cmd[@]}"
    printf '\n'
  } > "$OUT/logs/$label.command.txt"
  set +e
  "${cmd[@]}" > "$log" 2>&1
  rc=$?
  set -e
  printf 'qemu_rc=%s\n' "$rc" >> "$OUT/logs/$label.command.txt"
}

for mode in open closed partial; do
  run_case "fixed-$mode" "$OUT/build/fixed-$mode.cpio.gz"
done
run_case fixed-kmsg-absent "$OUT/build/fixed-kmsg-absent.cpio.gz"
run_case fixed-kmsg-unopenable "$OUT/build/fixed-kmsg-unopenable.cpio.gz"
run_case fixed-null-unopenable "$OUT/build/fixed-null-unopenable.cpio.gz"
run_case fixed-ack-delay "$OUT/build/fixed-ack-delay.cpio.gz"
run_case fixed-ack-drop "$OUT/build/fixed-ack-drop.cpio.gz"
run_case fixed-ack-hold-fcntl "$OUT/build/fixed-ack-hold-fcntl.cpio.gz"
run_case fixed-ack-eintr "$OUT/build/fixed-ack-eintr.cpio.gz"
run_case fixed-ack-dup3 "$OUT/build/fixed-ack-dup3.cpio.gz"
run_case fixed-ack-clock-hold "$OUT/build/fixed-ack-clock-hold.cpio.gz"
run_case red-open "$OUT/build/red-open.cpio.gz"
run_case red-closed "$OUT/build/red-closed.cpio.gz"

python3 "$OUT/verify_run_logs.py" --logs "$OUT/logs" --timeout "$LIMIT" \
  | tee "$OUT/logs/assertions.txt"
