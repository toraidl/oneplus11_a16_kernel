#!/system/bin/sh
# FX3 on-device heartbeat for "sleep death" observation.
# Deploy on the 5.15 test boot (started by coordinator as root, or appended
# to the fx3 capture loop):  sh fx3-heartbeat.sh &
# Appends one line every 10 s to /data/local/tmp/fx3log/heartbeat.log.
# The file lives on /data, so it survives soft reboots and can be pulled
# after booting back into stock. Each line carries the boot_id, so soft
# reboots (same boot_id) vs kernel reboots (new boot_id) are separable.
# A gap in `wall=` with `up=` continuing means process/container stall;
# a gap in both wall and up time (uptime excludes suspend) with
# suspend_stats.success unchanged means the SoC never suspended;
# suspend_stats.success jumping on resume means real suspend happened.

D=/data/local/tmp/fx3log
mkdir -p "$D" 2>/dev/null || exit 0
OUT="$D/heartbeat.log"
BID=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)

echo "=== heartbeat start $(date -u +%FT%TZ) boot_id=$BID uptime=$(cut -d' ' -f1 /proc/uptime) ===" >> "$OUT"

n=0
while true; do
  up=$(cut -d' ' -f1 /proc/uptime 2>/dev/null)
  wake=$(dumpsys power 2>/dev/null | grep -m1 "mWakefulness=" | cut -d= -f2)
  dsp=$(dumpsys display 2>/dev/null | grep -m1 "Display State=" | cut -d= -f2 | tr -d ' ')
  foc=$(dumpsys window 2>/dev/null | grep -m1 "mCurrentFocus=" | cut -d= -f2 | cut -c1-60)
  ss=$(cat /sys/power/suspend_stats 2>/dev/null || cat /sys/kernel/debug/suspend_stats 2>/dev/null || cat /d/suspend_stats 2>/dev/null)
  s_ok=$(echo "$ss" | grep -m1 "success:" | awk '{print $2}')
  s_fail=$(echo "$ss" | grep -m1 "fail:" | awk '{print $2}')
  wc_=$(cat /sys/power/wakeup_count 2>/dev/null)
  bl=$(cat /sys/class/backlight/*/brightness 2>/dev/null | head -1)
  tp=$(grep -c "touchpanel" /proc/bus/input/devices 2>/dev/null)
  hans=$(getprop init.svc.hans 2>/dev/null)
  cap=$(cat /sys/class/power_supply/battery/capacity 2>/dev/null)
  echo "hb wall=$(date -u +%FT%TZ) up=$up boot=${BID:0:8} wake=$wake disp=$dsp bl=$bl touch=$tp hans=$hans cap=$cap susp_ok=$s_ok susp_fail=$s_fail wakeup_count=$wc_ focus=$foc" >> "$OUT"
  n=$((n+1))
  [ $((n % 6)) -eq 0 ] && sync
  sleep 10
done
