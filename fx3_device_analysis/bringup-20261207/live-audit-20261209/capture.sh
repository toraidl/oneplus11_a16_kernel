#!/usr/bin/env bash
# Read-only live audit capture. No reboot, no module load/unload, no writes on device
# except adb logcat/dmesg reads. Output is text evidence on host.
set -u
SERIAL="7f95dee9"
OUT="/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/live-audit-20261209"
mkdir -p "$OUT"
ts="$(date -Is)"
echo "capture_start=$ts serial=$SERIAL" | tee "$OUT/00_meta.txt"
{
  echo "host_date=$(date -Is)"
  adb devices -l
  echo "--- getprop (selected) ---"
  adb -s "$SERIAL" shell 'getprop ro.build.fingerprint; getprop ro.boot.slot_suffix; getprop sys.boot_completed; getprop dev.bootcomplete; uname -a; cat /proc/uptime; cat /proc/cmdline'
} >> "$OUT/00_meta.txt" 2>&1

run_su() {
  local name="$1"; shift
  local cmd="$1"; shift
  echo "== $name $(date -Is)"
  timeout 60 adb -s "$SERIAL" shell su -c "$cmd" > "$OUT/$name" 2>&1 || echo "rc=$? $name" >> "$OUT/$name"
  wc -l "$OUT/$name"
}

run_adb() {
  local name="$1"; shift
  local cmd="$1"; shift
  echo "== $name $(date -Is)"
  timeout 90 adb -s "$SERIAL" shell "$cmd" > "$OUT/$name" 2>&1 || echo "rc=$? $name" >> "$OUT/$name"
  wc -l "$OUT/$name"
}

run_su "01_basic.txt" '
echo ===UPTIME===; uptime; cat /proc/uptime
echo ===BATTERY===; cat /sys/class/power_supply/battery/capacity 2>&1; cat /sys/class/power_supply/battery/status 2>&1; cat /sys/class/power_supply/battery/health 2>&1; cat /sys/class/power_supply/battery/temp 2>&1; cat /sys/class/power_supply/battery/voltage_now 2>&1; cat /sys/class/power_supply/battery/current_now 2>&1
echo ===POWER===; cat /sys/power/wake_lock 2>&1; cat /sys/power/wake_unlock 2>&1; cat /sys/power/suspend_stats/success 2>&1; cat /sys/power/suspend_stats/fail 2>&1; cat /sys/power/pm_freeze_timeout 2>&1
echo ===MEM===; head -n 20 /proc/meminfo; echo ---; df -h / /data /vendor /odm /system 2>&1; echo ---; free -h 2>&1
echo ===MOUNTS_DATA===; mount | grep -E " /data |dm-13| /vendor | /odm " ; cat /proc/mounts | grep -E " /data |dm-" | head -n 40
echo ===LSMOD===; lsmod
echo ===MODULE_PARAMS===; ls -l /sys/module/msm_geni_serial/parameters/ 2>&1; cat /sys/module/msm_geni_serial/parameters/bt_wakeup_irq_enable 2>&1; echo ---; lsmod | grep -E "oplus_sensor|msm_geni|qca_cld|cnss"
echo ===KSU_MODULES===; ls -la /data/adb/modules/ 2>&1; for d in /data/adb/modules/*/; do echo "-- $d"; ls -l "$d" 2>&1 | head -n 20; cat "$d/module.prop" 2>&1; test -f "$d/disable" && echo DISABLED; done
echo ===SERVICE_D===; ls -l /data/adb/service.d/ 2>&1
echo ===WLAN_CFG===; grep -E "gEnableLpassSupport|gSuspendMode|gRuntimePM" /vendor/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini 2>&1; echo ---data---; grep -E "gEnableLpassSupport|gSuspendMode|gRuntimePM" /data/vendor/wifi/fw/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini 2>&1; echo ---mounts bind---; mount | grep WCNSS 2>&1
echo ===BT_WLAN_STATE===; settings get global bluetooth_on; settings get global wifi_on; ip addr show wlan0 2>&1 | head -n 20; ip addr show 2>&1 | grep -E "^[0-9]+:|inet "
echo ===THERMAL===; for z in /sys/class/thermal/thermal_zone*/temp; do echo -n "$z "; cat "$z" 2>&1; done | head -n 80
'

run_su "02_interrupts_wakeup.txt" '
echo ===INTERRUPTS_FLAGS===; grep -iE "hs_uart|wlan|cnss|msm|bt|uart|pon|rtc" /proc/interrupts 2>&1
echo ===WAKEUP_SOURCES===; cat /sys/kernel/debug/wakeup_sources 2>&1 | head -n 100; echo ---; cat /sys/power/wakeup_count 2>&1
echo ===SUSPEND_STATS===; cat /sys/power/suspend_stats/* 2>&1; echo ---; cat /sys/kernel/debug/suspend_stats/* 2>&1 | head -n 100
echo ===IRQ453===; cat /proc/interrupts | grep -E "453|hs_uart" ; ls -l /sys/kernel/irq/453/ 2>&1; cat /sys/kernel/irq/453/* 2>&1 | head -n 60
echo ===PSTORE===; ls -laR /sys/fs/pstore 2>&1 | head -n 50
'

run_adb "03_dumpsys_sensorservice.txt" 'dumpsys sensorservice 2>&1 | head -n 400'
run_adb "04_dumpsys_display_power.txt" 'echo ===DISPLAY===; dumpsys display 2>&1 | grep -iE "mLightSensor|mAmbientLux|brightness|adfr|DisplayDeviceInfo|mState|isInteractive" | head -n 200; echo ===POWER===; dumpsys power 2>&1 | grep -iE "mWakefulness|mIsPowered|mBatteryLevel|Wake Locks|PARTIAL_WAKE_LOCK|mHolding" | head -n 200'
run_adb "05_dumpsys_wifi_bt.txt" 'echo ===WIFI===; dumpsys wifi 2>&1 | grep -iE "Wi-Fi is|mNetworkInfo|SSID|BSSID|state" | head -n 120; echo ===BT===; dumpsys bluetooth_manager 2>&1 | head -n 120'
run_adb "06_services_props.txt" 'getprop | grep -E "init.svc.*(sensor|bluetooth|wifi|wlan|display|camera|fp|fingerprint|modem|rmt|slpi|ssc|qmi|vendor)" ; echo ---; getprop | grep -iE "boot_completed|sys.boot|ro.boot|vendor.boot"'

run_su "07_dmesg_full.txt" 'dmesg'
run_adb "08_logcat_recent.txt" 'logcat -d -v threadtime -t 3000 2>&1'

run_su "09_remoteproc_subsystems.txt" '
echo ===REMOTEPROC===; for d in /sys/class/remoteproc/remoteproc*; do echo "-- $d $(cat $d/name 2>/dev/null) state=$(cat $d/state 2>/dev/null)"; done
echo ===SUBSYSTEM===; ls /sys/kernel/boot_slpi/ 2>&1; cat /sys/kernel/boot_slpi/* 2>&1 | head -n 50
echo ===IOVIRT===; ls /sys/class/iommu 2>&1 | head
echo ===CRASH_SNAPSHOTS===; ls -ltr /data/local/tmp/fx3_crash/ 2>&1 | tail -n 30; ls -ltr /data/local/tmp/ 2>&1 | grep -iE "fx3|sensor" | tail -n 40
echo ===SENSOR_PROC===; ls -la /proc/sensor/ 2>&1; cat /proc/sensor/pad_als/* 2>&1 | head -n 60; cat /mnt/vendor/persist/sensors/sensors_list.txt 2>&1 | head -n 100
echo ===LSOF_DATA_TOP===; timeout 20 lsof /data 2>&1 | head -n 120
'

echo "capture_end=$(date -Is)" | tee -a "$OUT/00_meta.txt"
ls -lh "$OUT"
