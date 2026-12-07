#!/usr/bin/env bash
set -euo pipefail

out=$(cd "$(dirname "$0")" && pwd)/live
prefix=${1:?supply a new log prefix}
adb=(adb -s 7f95dee9)
test "$("${adb[@]}" shell getprop ro.product.device)" = OP4E5D
test ! -e "$out/$prefix-state.txt"

"${adb[@]}" shell 'date; cat /proc/sys/kernel/random/boot_id; uname -r; getenforce; getprop sys.boot_completed; dumpsys activity users; dumpsys battery' > "$out/$prefix-state.txt"
"${adb[@]}" shell 'su -c sh' > "$out/$prefix-root.txt" <<'DEVICE'
echo '=== Identity and partition readback ==='
getprop ro.product.model
getprop ro.product.device
getprop ro.board.platform
getprop ro.boot.slot_suffix
cat /proc/sys/kernel/random/boot_id
cat /proc/cmdline
blockdev --getsize64 /dev/block/mapper/vendor
sha256sum /dev/block/mapper/vendor
dd if=/dev/block/by-name/boot bs=4096 count=22166 status=none | sha256sum
echo '=== Module labels and loaded cohort ==='
ls -lZ /vendor/lib/modules/5.15
cat /proc/modules
echo '=== Input and devices ==='
cat /proc/bus/input/devices
ls -lZ /dev/input /dev/ttyHS0 /dev/goodix_fp /dev/dma_heap/qcom,secure-cdsp
cat /proc/fp_id
ip link show wlan0
echo '=== Battery supply labels and values ==='
for p in /sys/class/power_supply/*; do
    target=$(readlink -f "$p")
    ls -ldZ "$target"
    ls -lZ "$target/type"
done
ls -lZ /sys/class/power_supply/battery/{capacity,status,voltage_now,temp}
cat /sys/class/power_supply/battery/uevent
dumpsys battery
echo '=== DSP, audio and display ==='
for p in /sys/class/remoteproc/remoteproc*; do
    echo "$p"
    cat "$p/name" "$p/state"
done
cat /proc/asound/cards
for b in /sys/class/backlight/*/brightness; do echo "$b"; cat "$b"; done
DEVICE

"${adb[@]}" shell 'su -c dmesg' | grep -iE 'avc:|modprobe|module_layout|unknown symbol|opp(o|lus)|synaptics|goodix|cnss|qca_cld|battery|reboot_mode' > "$out/$prefix-kernel.txt" || true
"${adb[@]}" logcat -b all -d | grep -iE 'vendor_modprobe|modprobe|health@2.1|healthd|batteryservice|avc:.*(health|charger)|fingerprint|restorecon.*power_supply' > "$out/$prefix-logcat.txt" || true
