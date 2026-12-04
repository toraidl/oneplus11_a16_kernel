#!/system/bin/sh
# FX3 persistent capture, ramdisk edition.
# Started by the /init sampler once /data is mounted. Runs as root (PID 1's
# child), so it needs no KernelSU: the same mechanism that writes the reserve
# diagnostics also keeps a readable log on /data across USB loss and reboots.
D=/data/local/tmp/fx3log
PATH=/system/bin:/system/xbin:/vendor/bin:$PATH

mkdir -p "$D" 2>/dev/null || exit 0

# single instance per boot
if [ -f "$D/pid" ]; then
  p=$(cat "$D/pid" 2>/dev/null)
  [ -n "$p" ] && [ -d "/proc/$p" ] && exit 0
fi
echo $$ > "$D/pid"

stamp() { date -u +%FT%TZ; }

# ---- late module loader -------------------------------------------------
# Non-boot-critical modules live on /data so the 96 MiB boot partition does
# not have to carry them. Best effort: a missing /data, a missing directory or
# a failing insmod must never stop the boot or the capture.
MODDIR=/data/local/tmp/fx3mods
if [ -d "$MODDIR" ]; then
  echo "=== $(stamp) module load begin" >> "$D/modload.log"
  for m in $(ls "$MODDIR"/*.ko 2>/dev/null | sort); do
    /system/bin/insmod "$m" >> "$D/modload.log" 2>&1
    echo "$(stamp) insmod $(basename "$m") rc=$?" >> "$D/modload.log"
  done
  echo "=== $(stamp) module load end" >> "$D/modload.log"
else
  echo "$(stamp) no $MODDIR, skipping late modules" >> "$D/modload.log"
fi


echo "=== start $(stamp) kernel=$(uname -r) uptime=$(cut -d' ' -f1 /proc/uptime) boot=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)" >> "$D/boot.txt"

# logcat owns its file so rotation is atomic; a shell pipe would lose the tail
( while true; do
    /system/bin/logcat -b all -v epoch -f "$D/logcat.txt" -r 4096 -n 6
    echo "$(stamp) logcat_exit_$?" >> "$D/boot.txt"
    sleep 2
  done ) &

# kernel log
( while true; do
    /system/bin/dmesg -w >> "$D/kmsg.txt" 2>/dev/null
    sleep 2
  done ) &

# keep kmsg bounded at 32 MiB
( while true; do
    sleep 30
    if [ -f "$D/kmsg.txt" ]; then
      s=$(stat -c %s "$D/kmsg.txt" 2>/dev/null || echo 0)
      [ "${s:-0}" -gt 33554432 ] && { tail -c 16777216 "$D/kmsg.txt" > "$D/kmsg.tmp"; mv "$D/kmsg.tmp" "$D/kmsg.txt"; }
    fi
    sync
  done ) &

# state snapshot every 5 s: the cross-check when a stream dies
( while true; do
    {
      echo "=== $(stamp) uptime=$(cut -d' ' -f1 /proc/uptime) done=$(getprop sys.boot_completed)"
      echo "cap=$(cat /sys/class/power_supply/battery/capacity 2>/dev/null) st=$(cat /sys/class/power_supply/battery/status 2>/dev/null)"
      echo "wake=$(dumpsys power 2>/dev/null | grep -m1 mWakefulness=) bright=$(cat /sys/class/backlight/panel0-backlight/brightness 2>/dev/null)"
      echo "top=$(dumpsys activity activities 2>/dev/null | grep -m1 topResumedActivity)"
      echo "ss=$(pidof system_server) zygote=$(getprop init.svc.zygote) adbd=$(getprop init.svc.adbd)"
      echo "udc=$(cat /sys/class/udc/*/state 2>/dev/null) load=$(cut -d' ' -f1-3 /proc/loadavg)"
    } >> "$D/state.txt" 2>&1
    s=$(stat -c %s "$D/state.txt" 2>/dev/null || echo 0)
    [ "${s:-0}" -gt 8388608 ] && { tail -c 4194304 "$D/state.txt" > "$D/state.tmp"; mv "$D/state.tmp" "$D/state.txt"; }
    sleep 5
  done ) &

while true; do sleep 30; sync; done
