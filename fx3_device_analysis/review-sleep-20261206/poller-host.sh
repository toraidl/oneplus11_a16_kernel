#!/bin/sh
# Host-side poller for FX3 "sleep death" observation, via the 8T bridge.
# Usage: sh poller-host.sh [polls] [interval_sec]
# Logs one line per poll to stdout (redirect to a file with timestamps).
# A transition ALIVE -> DEAD (phone adb unreachable) brackets the death
# window between the last ALIVE and first DEAD timestamps. On return,
# the first ALIVE line after a DEAD run shows whether boot_id changed
# (kernel reboot) or stayed (suspend resume / framework soft reboot).

ADB=${ADB:-/home/bruce/android-sdk/platform-tools/adb}
D8=${D8:-192.168.144.228:5555}
B=/data/adb/modules/adb-ndk/system/bin
S=7f95dee9
POLLS=${1:-180}
INT=${2:-10}

i=0
while [ $i -lt "$POLLS" ]; do
  ts=$(date -u +%FT%TZ)
  out=$(timeout 20 "$ADB" -s "$D8" shell "su -c '$B/adb -s $S shell \"cat /proc/sys/kernel/random/boot_id; cut -d\\\" \\\" -f1 /proc/uptime; dumpsys power 2>/dev/null | grep -m1 mWakefulness; getprop init.svc.hans\"'" 2>/dev/null | tr -d '\r' | tr '\n' ' ')
  if [ -n "$out" ] && ! echo "$out" | grep -q "not found"; then
    echo "$ts ALIVE $out"
  else
    echo "$ts DEAD"
  fi
  i=$((i+1))
  sleep "$INT"
done
