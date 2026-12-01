#!/usr/bin/env bash
# Read-only same-boot identity capture for the Find X3 reserve5 target.
# Never writes the device, never reboots, never clears STOP.
set -euo pipefail

SERIAL="${1:-7f95dee9}"
ROOT=$(cd "$(dirname "$0")" && pwd)
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
OUT="$ROOT/capture-$STAMP"
mkdir -p "$OUT/raw" "$OUT/sysfs"

command -v adb >/dev/null || { echo "adb missing" >&2; exit 1; }
adb -s "$SERIAL" get-state >/dev/null 2>&1 || {
	echo "adb device $SERIAL not available; plug in USB and authorize" >&2
	exit 1
}

# Identity and same-boot marker.
adb -s "$SERIAL" shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.board.platform; getprop ro.build.version.incremental; uname -r; uname -v; cat /proc/sys/kernel/random/boot_id; getprop ro.boot.slot_suffix' > "$OUT/identity.txt"
adb -s "$SERIAL" shell 'cat /proc/sys/kernel/random/boot_id' > "$OUT/boot-id-before.txt"

# Partition table and every block uevent (small).
adb -s "$SERIAL" shell su -c 'cat /proc/partitions' > "$OUT/raw/proc-partitions.txt"
adb -s "$SERIAL" shell su -c 'cat /sys/class/block/sd*/uevent' > "$OUT/sysfs/all-block-uevent.txt"

# sdf17 and parent geometry (sysfs block attrs need root on stock SELinux).
: > "$OUT/sysfs/sdf17-and-parent.txt"
for f in dev start size ro queue/logical_block_size queue/physical_block_size diskseq; do
	echo "### $f" >> "$OUT/sysfs/sdf17-and-parent.txt"
	adb -s "$SERIAL" shell su -c "cat /sys/class/block/sdf17/$f" >> "$OUT/sysfs/sdf17-and-parent.txt" 2>&1 || true
done
{
	echo "### canonical"
	adb -s "$SERIAL" shell su -c 'readlink -f /sys/class/block/sdf17'
	echo "### parent"
	adb -s "$SERIAL" shell su -c 'readlink -f /sys/class/block/sdf17/..'
	echo "### parent-uevent"
	adb -s "$SERIAL" shell su -c 'cat /sys/class/block/sdf/uevent'
	echo "### parent-size"
	adb -s "$SERIAL" shell su -c 'cat /sys/class/block/sdf/size'
	echo "### parent-dev"
	adb -s "$SERIAL" shell su -c 'cat /sys/class/block/sdf/dev'
	echo "### parent-logical-block-size"
	adb -s "$SERIAL" shell su -c 'cat /sys/class/block/sdf/queue/logical_block_size'
} >> "$OUT/sysfs/sdf17-and-parent.txt"

# Fresh full live preimage (read-only).
adb -s "$SERIAL" exec-out su -c 'cat /dev/block/sdf17' > "$OUT/raw/oplusreserve5-live.img"
test "$(stat -c %s "$OUT/raw/oplusreserve5-live.img")" = 67108864 || {
	echo "reserve5 size mismatch" >&2; exit 1
}

# GPT primary and backup from the whole parent disk (read-only).
PARENT_SIZE=$(adb -s "$SERIAL" shell su -c 'cat /sys/class/block/sdf/size' | tr -d '\r')
LOGICAL=$(adb -s "$SERIAL" shell su -c 'cat /sys/class/block/sdf/queue/logical_block_size' | tr -d '\r')
test -n "$PARENT_SIZE"; test -n "$LOGICAL"; test "$LOGICAL" -ge 512
PARENT_LOGICAL=$((PARENT_SIZE / (LOGICAL / 512)))
test "$PARENT_LOGICAL" -gt 34
BACKUP_SKIP=$((PARENT_LOGICAL - 34))
adb -s "$SERIAL" exec-out su -c "dd if=/dev/block/sdf bs=$LOGICAL count=34 2>/dev/null" > "$OUT/raw/gpt-primary.bin"
adb -s "$SERIAL" exec-out su -c "dd if=/dev/block/sdf bs=$LOGICAL skip=$BACKUP_SKIP count=34 2>/dev/null" > "$OUT/raw/gpt-backup.bin"
test "$(stat -c %s "$OUT/raw/gpt-primary.bin")" = $((34 * LOGICAL))
test "$(stat -c %s "$OUT/raw/gpt-backup.bin")" = $((34 * LOGICAL))

# Same boot at the end.
adb -s "$SERIAL" shell 'cat /proc/sys/kernel/random/boot_id' > "$OUT/boot-id-after.txt"
cmp -s "$OUT/boot-id-before.txt" "$OUT/boot-id-after.txt" || {
	echo "boot_id changed during capture" >&2; exit 1
}

python3 "$ROOT/parse_gpt.py" "$OUT" | tee "$OUT/gpt-analysis.txt"

{ find "$OUT" -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum; } > "$OUT/SHA256SUMS"
echo "CAPTURE_DIR=$OUT"
