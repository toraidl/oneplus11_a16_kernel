#!/usr/bin/env bash
# Run on the host as soon as the already-authorized boot's target ADB is up.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
transport=${1:-}
case $transport in
    bridge|direct) ;;
    *) printf 'Usage: %s bridge|direct [duration_seconds]\n' "$0" >&2; exit 2 ;;
esac
run_target() {
    local limit=$1 command=$2
    if [[ $transport == bridge ]]; then
        # Quote for the bridge shell so its adb receives one target command.
        local escaped=${command//\'/\'\\\'\'}
        timeout "$limit" adb -s 192.168.144.228:5555 exec-out \
            "/data/adb/modules/adb-ndk/system/bin/adb -s 7f95dee9 exec-out '$escaped'"
    else
        timeout "$limit" adb -s 192.168.144.247:5555 exec-out "$command"
    fi
}
duration=${2:-170}
[[ $duration =~ ^[1-9][0-9]{0,2}$ ]] || exit 2
touch_node=${TOUCH_NODE:-}
[[ -z $touch_node || $touch_node =~ ^/dev/input/event[0-9]+$ ]] || exit 2

out=$(mktemp -d "$here/capture.XXXXXXXX")
printf 'Capture directory %s\n' "$out"
clock_identity='
    printf "model="; getprop ro.product.model
    printf "board="; getprop ro.board.platform
    printf "soc="; getprop ro.soc.model
    printf "slot="; getprop ro.boot.slot_suffix
    printf "fingerprint="; getprop ro.build.fingerprint
    printf "boot_reason="; getprop ro.boot.bootreason
    printf "boot_completed="; getprop sys.boot_completed
    printf "kernel="; uname -r
    printf "boot_id="; cat /proc/sys/kernel/random/boot_id
    printf "device_epoch="; date +%s.%N
    printf "uptime="; cat /proc/uptime
'
identity() {
    date -u +host_before=%s.%N
    local rc=0
    run_target 8 "$clock_identity" || rc=$?
    date -u +host_after=%s.%N
    return "$rc"
}
identity >"$out/identity-start.txt" 2>"$out/identity-start.err" || {
    printf 'Target unavailable. See %s/identity-start.err\n' "$out" >&2; exit 1;
}
if ! grep -qx 'model=PEDM00' "$out/identity-start.txt" ||
   ! grep -Eq '^(board=(kona|sm8250)|soc=SM8250)$' "$out/identity-start.txt" ||
   ! grep -Eq '^boot_id=[0-9a-f-]{36}$' "$out/identity-start.txt"; then
    printf 'Target identity check failed. See %s/identity-start.txt\n' "$out" >&2
    exit 1
fi

record() {
    local limit=$1 name=$2 command=$3 rc=0
    run_target "$limit" "$command" >"$out/$name.txt" 2>"$out/$name.err" || rc=$?
    printf '%s %s\n' "$name" "$rc" >>"$out/status.txt"
}

record "$duration" logcat 'logcat -b all -v threadtime -v epoch -v usec' &
log_pid=$!
record 15 kernel-early 'dmesg' &
early_pid=$!
# shellcheck disable=SC2016
record 15 capabilities '
    perfetto --query
    atrace --list_categories
    for t in /sys/kernel/tracing /sys/kernel/debug/tracing; do
        if [ -r "$t/available_events" ]; then cat "$t/available_events"; break; fi
    done
    logcat -g -b all
    getevent -lp
' &
cap_pid=$!
input_pid=
if [[ -n $touch_node ]]; then
    record "$duration" touch "getevent -lt $touch_node" &
    input_pid=$!
fi
# shellcheck disable=SC2016
record "$duration" kernel-counters '
    while :; do
        printf "\n=== boot "; cat /proc/sys/kernel/random/boot_id
        date +%s.%N
        cat /proc/uptime /proc/stat /proc/diskstats
        for f in /proc/pressure/cpu /proc/pressure/io /proc/pressure/memory                  /sys/devices/system/cpu/online                  /sys/devices/system/cpu/cpufreq/policy*/scaling_cur_freq                  /sys/devices/system/cpu/cpufreq/policy*/scaling_max_freq                  /sys/class/backlight/*/actual_brightness; do
            [ -r "$f" ] && { printf "%s " "$f"; cat "$f"; }
        done
        grep -Ei "sde|mdss|dsi|te_irq|touch|synaptics|goodix|ufs" /proc/interrupts
        sleep 5
    done
' &
counters_pid=$!

wait "$log_pid" "$early_pid" "$cap_pid" "$counters_pid"
if [[ -n $input_pid ]]; then wait "$input_pid"; fi
identity >"$out/identity-end.txt" 2>"$out/identity-end.err" || {
    printf 'Target lost before end snapshots. Preserve %s\n' "$out" >&2; exit 1;
}
if [[ $(grep '^boot_id=' "$out/identity-start.txt") != "$(grep '^boot_id=' "$out/identity-end.txt")" ]]; then
    printf 'Boot ID changed during capture. Preserve %s\n' "$out" >&2
    exit 1
fi

record 20 kernel-end 'dmesg'
record 15 boot-markers 'cat /data/local/tmp/fx3log/boot.txt'
record 15 input 'dumpsys -t 10 input'
record 15 window 'dumpsys -t 10 window'
record 15 gfx 'dumpsys -t 10 gfxinfo com.android.launcher framestats'
record 15 sf 'dumpsys -t 10 SurfaceFlinger'
record 15 display 'dumpsys -t 10 display'
record 15 power 'dumpsys -t 10 power'
record 15 state 'cat /proc/interrupts /proc/modules; dumpsys -t 8 thermalservice'
identity >"$out/identity-post.txt" 2>"$out/identity-post.err"
if [[ $(grep '^boot_id=' "$out/identity-start.txt") != "$(grep '^boot_id=' "$out/identity-post.txt")" ]]; then
    printf 'Boot ID changed during snapshots. Preserve %s\n' "$out" >&2
    exit 1
fi
printf 'Capture complete in %s. Inspect status.txt and *.err.\n' "$out"
