#!/system/bin/sh
# FX3 persistent capture. Runs as root (KSU) and keeps writing to /data, so a
# USB death, a system_server restart or a hard freeze no longer loses the log:
# everything stays readable from stock after the next boot.
#
# Install (once, with root):
#   mkdir -p /data/adb/fx3log
#   cp fx3-persist-capture.sh /data/adb/fx3log/capture.sh
#   chmod 755 /data/adb/fx3log/capture.sh
#   nohup /data/adb/fx3log/capture.sh >/dev/null 2>&1 &
# Or ship it as a KSU module: service.sh calls this script.
#
# Layout under $D:
#   logcat.txt (+ .1..N rotated by logcat itself)
#   kmsg.txt   (dmesg -w, rotates at 32 MiB)
#   state.txt  (5 s snapshots: uptime, battery, power, top activity, usb, wlan)
#   boot.txt   (one line per capture start: boot_id, kernel, uptime)
D=/data/adb/fx3log
mkdir -p "$D"
PATH=/system/bin:/system/xbin:/vendor/bin:$PATH

stamp() { date -u +%FT%TZ; }
{
  echo "=== start $(stamp) kernel=$(uname -r) boot_id=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null) uptime=$(cut -d' ' -f1 /proc/uptime)"
} >> "$D/boot.txt" 2>&1

# 1) logcat: let logcat own the file so rotation is atomic and nothing is lost
#    in a shell pipe. -r 8 MiB per file, -n 6 files => 48 MiB cap.
( while true; do
    logcat -b all -v epoch -f "$D/logcat.txt" -r 8192 -n 6
    echo "$(stamp) logcat exited rc=$?" >> "$D/boot.txt"
    sleep 2
  done ) &

# 2) kmsg: dmesg -w needs root; rotate by size with a simple tail guard
( while true; do
    dmesg -w >> "$D/kmsg.txt" 2>/dev/null
    echo "$(stamp) dmesg -w exited rc=$?" >> "$D/boot.txt"
    sleep 2
  done ) &

# 3) kmsg size guard: keep the last 32 MiB, checked every 30 s
( while true; do
    sleep 30
    if [ -f "$D/kmsg.txt" ]; then
      sz=$(stat -c %s "$D/kmsg.txt" 2>/dev/null || echo 0)
      if [ "${sz:-0}" -gt 33554432 ]; then
        tail -c 16777216 "$D/kmsg.txt" > "$D/kmsg.txt.tmp" && mv "$D/kmsg.txt.tmp" "$D/kmsg.txt"
      fi
    fi
    sync
  done ) &

# 4) periodic state snapshot: the cheap cross-check when a stream dies
( while true; do
    {
      echo "=== $(stamp) uptime=$(cut -d' ' -f1 /proc/uptime) boot_completed=$(getprop sys.boot_completed)"
      echo "cap=$(cat /sys/class/power_supply/battery/capacity 2>/dev/null) status=$(cat /sys/class/power_supply/battery/status 2>/dev/null) volt=$(cat /sys/class/power_supply/battery/voltage_now 2>/dev/null)"
      echo "wake=$(dumpsys power 2>/dev/null | grep -m1 mWakefulness=) bright=$(cat /sys/class/backlight/panel0-backlight/brightness 2>/dev/null)"
      echo "top=$(dumpsys activity activities 2>/dev/null | grep -m1 topResumedActivity)"
      echo "ss_pid=$(pidof system_server) zygote=$(getprop init.svc.zygote) adbd=$(getprop init.svc.adbd)"
      echo "udc=$(cat /sys/class/udc/*/state 2>/dev/null) wlan=$(ip -4 -o addr show wlan0 2>/dev/null | awk '{print $4}')"
      echo "load=$(cut -d' ' -f1-3 /proc/loadavg)"
    } >> "$D/state.txt" 2>&1
    # keep state.txt bounded too
    sz=$(stat -c %s "$D/state.txt" 2>/dev/null || echo 0)
    if [ "${sz:-0}" -gt 8388608 ]; then
      tail -c 4194304 "$D/state.txt" > "$D/state.txt.tmp" && mv "$D/state.txt.tmp" "$D/state.txt"
    fi
    sleep 5
  done ) &

# 5) flush what we can, as often as is safe
( while true; do sleep 10; sync; done ) &

wait
