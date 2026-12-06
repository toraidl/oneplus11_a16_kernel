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

# ---- temporary workaround: disable dwc3 runtime suspend to prevent USB replug freeze ----
for d in /sys/bus/platform/devices/a600000.ssusb /sys/bus/platform/devices/a600000.dwc3; do [ -e "$d/power/control" ] && echo on > "$d/power/control" 2>/dev/null; done
echo "$(stamp) stage=dwc3_pm_off usb_online=$(cat /sys/class/power_supply/usb/online 2>/dev/null) cap=$(cat /sys/class/power_supply/battery/capacity 2>/dev/null)" >> "$D/boot.txt"

# ---- late module loader -------------------------------------------------
# Non-boot-critical modules live on /data so the 96 MiB boot partition does
# not have to carry them. Best effort: a missing /data, a missing directory or
# a failing insmod must never stop the boot or the capture.

# ---- force-bind the QUP wrappers ---------------------------------------
# The built-in geni_se_qup driver only matches "qcom,geni-se-qup", while this
# board's DT uses "qcom,qupv3-geni-se". Writing to /sys/.../bind bypasses the
# of_match check, so the wrapper probes and its SE children become usable.
BOUND=0
for d in /sys/bus/platform/devices/*qupv3*_geni_se /sys/bus/platform/devices/*qupv3*_geni_se@*; do
  [ -e "$d" ] || continue
  n=$(basename "$d")
  [ -e "$d/driver" ] && continue
  echo "$n" > /sys/bus/platform/drivers/geni_se_qup/bind 2>>"$D/qupbind.log"
  echo "$(stamp) bind $n rc=$?" >> "$D/qupbind.log"
  BOUND=$((BOUND+1))
done
echo "$(stamp) qup bind attempts=$BOUND" >> "$D/qupbind.log"

# ---- native WiFi firmware search path (vendor override + stock fw) ----
if [ -w /sys/module/firmware_class/parameters/path ]; then
  printf '%s' '/data/vendor/wifi/fw,/vendor/firmware_mnt/image,/vendor/firmware,/odm/firmware' > /sys/module/firmware_class/parameters/path 2>>"$D/modload.log"
  echo "$(stamp) firmware_class.path=$(cat /sys/module/firmware_class/parameters/path 2>/dev/null)" >> "$D/modload.log"
fi

MODDIR=/data/local/tmp/fx3mods
if [ -d "$MODDIR" ]; then
  echo "=== $(stamp) module load begin" >> "$D/modload.log"
  OVRDIR=/lib/modules/5.15/fx3_override
  for m in $(ls "$MODDIR"/*.ko 2>/dev/null | sort); do
    bn=$(basename "$m")
    src="$m"
    tag=""
    if [ -f "$OVRDIR/$bn" ]; then
      src="$OVRDIR/$bn"
      tag=" (ramdisk-override)"
    fi
    if [ "$bn" = "90-qca_cld3_wlan.ko" ]; then
      i=0
      while [ "$i" -lt 25 ]; do
        [ -e /sys/bus/platform/devices/b0000000.qcom,cnss-qca6390/driver ] && [ -e /sys/bus/pci/devices/0000:01:00.0/driver ] && break
        sleep 0.2
        i=$((i+1))
      done
      if [ -w /sys/devices/platform/soc/b0000000.qcom,cnss-qca6390/fs_ready ]; then
        echo 1 > /sys/devices/platform/soc/b0000000.qcom,cnss-qca6390/fs_ready 2>>"$D/modload.log"
        echo "$(stamp) cnss2 fs_ready=1 rc=$?" >> "$D/modload.log"
      fi
    fi
    /system/bin/insmod "$src" >> "$D/modload.log" 2>&1
    ins_rc=$?
    echo "$(stamp) insmod $bn$tag rc=$ins_rc" >> "$D/modload.log"
    if [ "$bn" = "90-qca_cld3_wlan.ko" ] && [ "$ins_rc" -eq 0 ]; then
      i=0
      while [ "$i" -lt 25 ]; do
        [ -d /sys/class/net/wlan0 ] && break
        sleep 0.2
        i=$((i+1))
      done
      if [ -d /sys/class/net/wlan0 ]; then
        if [ ! -e /dev/wlan ]; then
          ln -sf /dev/null /dev/wlan 2>>"$D/modload.log"
          chmod 0666 /dev/wlan 2>>"$D/modload.log"
        fi
        setprop wlan.driver.status ok
        setprop vendor.wlan.driver.status ok
        echo "$(stamp) wifi_native_ready wlan0=1 dev_wlan=$(ls -l /dev/wlan 2>/dev/null) status=$(getprop wlan.driver.status)" >> "$D/modload.log"
      fi
    fi
  done
  echo "=== $(stamp) module load end" >> "$D/modload.log"
else
  echo "$(stamp) no $MODDIR, skipping late modules" >> "$D/modload.log"
fi


echo "=== start $(stamp) kernel=$(uname -r) uptime=$(cut -d' ' -f1 /proc/uptime) boot=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null) usb_online=$(cat /sys/class/power_supply/usb/online 2>/dev/null) cap=$(cat /sys/class/power_supply/battery/capacity 2>/dev/null)" >> "$D/boot.txt"

# ---- post-boot hygiene: disarm 900s observation watchdog ----
# Preserve the early-boot watchdog and leave the camera provider available.
( while true; do
    if [ "$(getprop sys.boot_completed 2>/dev/null)" = "1" ]; then
      : > /dev/fx3-e5bq-watchdog.cancel 2>/dev/null
      wd_rc=$?
      chmod 0644 /dev/fx3-e5bq-watchdog.cancel 2>/dev/null
      wd_exists=0
      [ -f /dev/fx3-e5bq-watchdog.cancel ] && wd_exists=1
      echo "$(stamp) watchdog_cancel path=/dev/fx3-e5bq-watchdog.cancel rc=$wd_rc exists=$wd_exists uptime=$(cut -d' ' -f1 /proc/uptime)" >> "$D/boot.txt"
      sync
      break
    fi
    sleep 2
  done ) &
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
