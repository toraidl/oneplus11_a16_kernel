#!/usr/bin/env bash
# Read-only preflight for a scheduled s2idle window on the Find X3.
#
# Run this immediately BEFORE the capture, while the window is still yours.
# It performs no writes at all: no tracefs, no RTC, no /sys/power, no kmsg.
# Exit 0 means "go"; any other exit names the failing precondition.
#
# Usage:
#   preflight.sh [serial]
set -uo pipefail

SERIAL=${1:-7f95dee9}
fail=0
note() { printf '%-28s %s\n' "$1" "$2"; }
bad() { printf '%-28s FAIL  %s\n' "$1" "$2"; fail=1; }

command -v adb >/dev/null || { bad adb "adb not on PATH"; exit 1; }
adb() { command timeout 20 adb "$@"; }

state=$(adb -s "$SERIAL" get-state 2>/dev/null | tr -d '\r')
if [ "$state" = device ]; then note adb "device"; else bad adb "state=${state:-none}"; fi

rows=$(adb devices | grep -c '^'"$SERIAL"'\s')
if [ "$rows" -ge 1 ]; then note adb_rows "$rows"; else bad adb_rows "device not listed"; fi

get() { adb -s "$SERIAL" shell "$1" 2>/dev/null | tr -d '\r'; }
rootget() { adb -s "$SERIAL" shell "su -c '$1'" 2>/dev/null | tr -d '\r'; }

boot=$(get 'getprop sys.boot_completed')
if [ "$boot" = 1 ]; then note boot_completed 1; else bad boot_completed "${boot:-none}"; fi

model=$(get 'getprop ro.product.model')
devname=$(get 'getprop ro.product.device')
serial=$(get 'getprop ro.serialno')
if [ "$model" = PEDM00 ] && [ "$devname" = OP4E5D ] && [ "$serial" = "$SERIAL" ]; then
    note identity "$model/$devname/$serial"
else
    bad identity "$model/$devname/$serial"
fi

enforce=$(get getenforce)
if [ "$enforce" = Enforcing ]; then note selinux "$enforce"; else bad selinux "${enforce:-none}"; fi

boot_id=$(get 'cat /proc/sys/kernel/random/boot_id')
if [ -n "$boot_id" ]; then note boot_id "$boot_id"; else bad boot_id none; fi

up=$(get 'cat /proc/uptime' | awk '{print int($1)}')
if [ -n "${up:-}" ] && [ "$up" -gt 90 ]; then
    note uptime "${up}s"
else
    bad uptime "${up:-0}s (too fresh; another boot may still be settling)"
fi

firmware=$(get 'getprop ro.boot.bootloader')
note bootloader "${firmware:-unknown}"

# No residue from an earlier trace session (third-party or ours).
tracing=$(rootget 'cat /sys/kernel/debug/tracing/tracing_on')
if [ "$tracing" = 0 ]; then note tracing_on 0; else bad tracing_on "${tracing:-unreadable}"; fi

active=$(rootget 'grep -l . /sys/kernel/debug/tracing/events/*/*/enable 2>/dev/null | wc -l')
if [ "${active:-0}" -eq 0 ]; then
    note enabled_event_files 0
else
    note enabled_event_files "$active (inspect before running; not fatal)"
fi

powers=$(rootget 'cat /sys/power/state')
case "$powers" in *freeze*) note power_states "freeze available" ;; *) bad power_states "${powers:-none}" ;; esac

rtc=0
rootget 'test -e /sys/class/rtc/rtc0/wakealarm' >/dev/null 2>&1 && rtc=1
if [ "$rtc" = 1 ]; then note rtc_wakealarm present; else bad rtc_wakealarm absent; fi

wc=$(rootget 'cat /sys/power/wakeup_count')
note wakeup_count "${wc:-unreadable}"

# Region we must not disturb.
res=$(rootget 'test -b /dev/block/sdf17 && echo block || echo missing')
note reserve5 "$res"

# Host side.
du=$(df --output=avail -m /tmp 2>/dev/null | tail -1 | tr -d ' ')
if [ -n "${du:-}" ] && [ "$du" -gt 200 ]; then
    note host_tmp_free "${du} MB"
else
    bad host_tmp_free "${du:-?} MB (need > 200 MB for trace.txt)"
fi

if [ "$fail" = 0 ]; then
    cat <<EOF

GO. Run the capture with a fresh output directory:

  fx3_device_analysis/charging-s2idle-20261208/capture-s2idle-once.sh \\
    $SERIAL <new-out-dir> --arm=12 --dwell=20 --marker=FX3_S2IDLE_PROBE

Post-run: confirm tracing_on=0 and every events/*/enable is 0 before handing
the device back.
EOF
    exit 0
fi
echo
echo "NO-GO: fix the FAIL lines, then rerun this preflight. Do not spend the window."
exit 1
