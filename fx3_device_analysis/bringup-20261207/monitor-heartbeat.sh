#!/usr/bin/env bash
LOG="/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/monitor-heartbeat.log"
DEV="192.168.144.247:5555"
echo "=== Heartbeat monitor started at $(date '+%F %T %z') ===" >> "$LOG"
while true; do
  TS=$(date '+%F %T')
  OUT=$(timeout 6 adb -s "$DEV" shell 'su -c "
    UP=\$(cut -d\" \" -f1 /proc/uptime)
    BAT=\$(cat /sys/class/power_supply/battery/capacity 2>/dev/null)
    STS=\$(cat /sys/class/power_supply/battery/status 2>/dev/null)
    CUR=\$(cat /sys/class/power_supply/battery/current_now 2>/dev/null)
    TMP=\$(cat /sys/class/power_supply/battery/temp 2>/dev/null)
    MEM=\$(awk \"/MemAvailable/{print \\\$2}\" /proc/meminfo)
    WL=\$(cat /sys/power/wake_lock 2>/dev/null | tr \"\n\" \",\")
    echo \"up=\${UP}s bat=\${BAT}%(\${STS},cur=\${CUR},tmp=\${TMP}) mem=\${MEM}kB wl=[\${WL}]\"
  "' 2>/dev/null | tr -d '\r')
  if [ -n "$OUT" ]; then
    echo "[$TS] ALIVE $OUT" >> "$LOG"
  else
    echo "[$TS] OFFLINE (adb timeout/unreachable)" >> "$LOG"
  fi
  sleep 15
done
