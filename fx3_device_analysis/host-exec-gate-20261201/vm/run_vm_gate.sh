#!/usr/bin/env bash
# Run the E4f wrapper inside the real E4 kernel on QEMU virt (AArch64).
# This is the H0/H1 execution gate; it does not touch the phone.
set -u

HERE=$(cd "$(dirname "$0")" && pwd)
GATE=$(dirname "$HERE")
ROOT=$(cd "$GATE/../.." && pwd)
OUT=${VM_GATE_OUT:-$HERE/logs}
KERNEL=${E4_KERNEL:-$ROOT/fx3_device_analysis/phase2-ufs-e4-20261130/candidate/kernel.Image}
QEMU=${QEMU_SYSTEM_AARCH64:-$(command -v qemu-system-aarch64 || true)}
CLANG=${CLANG:-$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang}
BOOT_TIMEOUT=${GATE_TIMEOUT_SECONDS:-15}

if [ -z "$QEMU" ] || [ ! -x "$QEMU" ]; then
	echo "GATE_NOT_RUN: qemu-system-aarch64 not found (set QEMU_SYSTEM_AARCH64)" >&2
	exit 77
fi
if [ ! -f "$KERNEL" ]; then
	echo "GATE_NOT_RUN: E4 kernel not found at $KERNEL (set E4_KERNEL)" >&2
	exit 77
fi
if [ ! -x "$CLANG" ]; then
	echo "GATE_NOT_RUN: clang not found at $CLANG (set CLANG)" >&2
	exit 77
fi
for f in build/boot-init build/fixed-init.from-boot-image build/old-init; do
	if [ ! -f "$GATE/$f" ]; then
		echo "GATE_NOT_RUN: missing $GATE/$f; run build_gate.sh first" >&2
		exit 77
	fi
done

mkdir -p "$OUT"
"$CLANG" --target=aarch64-linux-android21 -nostdlib -static -fuse-ld=lld -O2 \
	-o "$OUT/vm_fake_stock_init" "$HERE/vm_fake_stock_init.c" || exit 1
: > "$OUT/empty.stock"

run_case() {
	local name=$1 wrap=$2 stock=$3 fd=$4 kmsg=$5 null=$6 ack=$7 tmo=$8
	python3 "$GATE/build_initramfs.py" \
		--wrapper "$wrap" --fake-stock "$stock" --boot-init "$GATE/build/boot-init" \
		--fd-mode "$fd" --kmsg "$kmsg" --null "$null" --ack-mode "$ack" \
		--output "$OUT/$name.cpio.gz" >/dev/null || return 1
	timeout "$tmo" "$QEMU" -M virt -cpu cortex-a57 -m 1024 -smp 1 \
		-nodefaults -serial stdio -display none -no-reboot \
		-kernel "$KERNEL" -initrd "$OUT/$name.cpio.gz" \
		-append "console=ttyAMA0 rdinit=/init panic=-1" \
		>"$OUT/$name.log" 2>&1
	echo $? > "$OUT/$name.rc"
}

run_case normal "$GATE/build/fixed-init.from-boot-image" "$OUT/vm_fake_stock_init" \
	open absent real none "$BOOT_TIMEOUT"
run_case red-old "$GATE/build/old-init" "$OUT/vm_fake_stock_init" \
	open absent real none 8
run_case kmsg-unopenable "$GATE/build/fixed-init.from-boot-image" "$OUT/vm_fake_stock_init" \
	open unopenable real none "$BOOT_TIMEOUT"
run_case execfail "$GATE/build/fixed-init.from-boot-image" "$OUT/empty.stock" \
	open absent real none 8
run_case null-unopenable "$GATE/build/fixed-init.from-boot-image" "$OUT/vm_fake_stock_init" \
	open absent unopenable none 8
run_case partial "$GATE/build/fixed-init.from-boot-image" "$OUT/vm_fake_stock_init" \
	partial absent real none "$BOOT_TIMEOUT"
run_case closed "$GATE/build/fixed-init.from-boot-image" "$OUT/vm_fake_stock_init" \
	closed absent real none "$BOOT_TIMEOUT"
run_case ack-delay "$GATE/build/fixed-init.from-boot-image" "$OUT/vm_fake_stock_init" \
	open absent real delay "$BOOT_TIMEOUT"
run_case ack-drop "$GATE/build/fixed-init.from-boot-image" "$OUT/vm_fake_stock_init" \
	open absent real drop "$BOOT_TIMEOUT"
run_case ack-eintr "$GATE/build/fixed-init.from-boot-image" "$OUT/vm_fake_stock_init" \
	open absent real eintr "$BOOT_TIMEOUT"
run_case ack-dup3 "$GATE/build/fixed-init.from-boot-image" "$OUT/vm_fake_stock_init" \
	open absent real dup3 8
run_case ack-clock "$GATE/build/fixed-init.from-boot-image" "$OUT/vm_fake_stock_init" \
	open absent real clock-hold "$BOOT_TIMEOUT"
run_case ack-fcntl "$GATE/build/fixed-init.from-boot-image" "$OUT/vm_fake_stock_init" \
	open absent real hold-fcntl "$BOOT_TIMEOUT"

python3 "$HERE/verify_vm_logs.py" "$OUT"
