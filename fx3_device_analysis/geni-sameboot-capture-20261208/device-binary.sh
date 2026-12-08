#!/system/bin/sh
# Arm P only. Binary stdout; identity markers on stderr via ADB shell protocol v2.
set -u
kind=$1
boot=$2
slot=$3
check() {
    [ "$(id -u)" = 0 ] &&
    [ "$(getenforce)" = Enforcing ] &&
    [ "$(getprop ro.serialno)" = 7f95dee9 ] &&
    [ "$(getprop ro.boot.slot_suffix)" = "$slot" ] ||
        { [ "$slot" = aonly ] && [ -z "$(getprop ro.boot.slot_suffix)" ]; } &&
    [ "$(cat /proc/sys/kernel/random/boot_id)" = "$boot" ]
}
check || exit 21
printf 'FX3_BINARY_START %s %s %s\n' "$kind" "$boot" "$slot" >&2
case "$kind" in
    fdt)
        dd if=/sys/firmware/fdt bs=4096 count=2048
        rc=$?
        ;;
    reserve5)
        path=$(readlink -f /dev/block/by-name/oplusreserve5) || exit 22
        case "$path" in /dev/block/sdf17) ;; *) exit 22 ;; esac
        [ -b "$path" ] || exit 22
        dd if=/dev/block/sdf17 bs=1048576 count=64
        rc=$?
        ;;
    *) exit 23 ;;
esac
[ "$rc" -eq 0 ] || exit 24
check || exit 25
printf 'FX3_BINARY_END %s %s %s\n' "$kind" "$boot" "$slot" >&2
