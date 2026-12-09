#!/system/bin/sh
echo ===UPTIME===; uptime; cat /proc/uptime
echo ===BATTERY===; for f in capacity status health temp voltage_now current_now cycle_count; do echo -n "$f="; cat /sys/class/power_supply/battery/$f 2>&1; done; ls /sys/class/power_supply/ 2>&1
echo ===POWER_WAKE===; echo -n wake_lock=; cat /sys/power/wake_lock 2>&1; echo -n suspend_success=; cat /sys/power/suspend_stats/success 2>&1; echo -n suspend_fail=; cat /sys/power/suspend_stats/fail 2>&1; ls /sys/power/suspend_stats/ 2>&1
echo ===LSMOD===; lsmod
echo ===WLAN_CFG_BIND===; grep -E "gEnableLpassSupport|gSuspendMode|gRuntimePM" /vendor/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini 2>&1; echo --data--; grep -E "gEnableLpassSupport|gSuspendMode|gRuntimePM" /data/vendor/wifi/fw/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini 2>&1; echo --mount--; mount | grep -i wcnss
echo ===BT_PARAMS===; ls -l /sys/module/msm_geni_serial/parameters/ 2>&1; cat /sys/module/msm_geni_serial/parameters/bt_wakeup_irq_enable 2>&1
echo ===KSU_MODULES===; ls -la /data/adb/modules/ 2>&1; for d in /data/adb/modules/*/; do echo "-- $d"; cat "$d/module.prop" 2>&1; test -f "$d/disable" && echo DISABLED; ls -l "$d" 2>&1 | head -n 15; done
echo ===S2IDLE_GUARD===; cat /data/adb/service.d/fx3-s2idle-guard.sh 2>&1; ls -l /data/adb/service.d/ 2>&1
echo ===THERMAL===; for z in /sys/class/thermal/thermal_zone*/; do t=$(cat $z/type 2>/dev/null); v=$(cat $z/temp 2>/dev/null); echo "$z $t $v"; done
echo ===REMOTEPROC===; for d in /sys/class/remoteproc/remoteproc*; do echo "-- $d name=$(cat $d/name 2>/dev/null) state=$(cat $d/state 2>/dev/null)"; done; ls -l /sys/kernel/boot_slpi/ 2>&1; cat /sys/kernel/boot_slpi/ssr 2>&1
echo ===SENSOR_PROC===; ls -la /proc/sensor/ 2>&1; for f in /proc/sensor/pad_als/*; do echo "-- $f"; cat "$f" 2>&1; done; echo --sensors_list--; cat /mnt/vendor/persist/sensors/sensors_list.txt 2>&1
echo ===CRASH_SNAP===; ls -ltr /data/local/tmp/fx3_crash/ 2>&1; for d in /data/local/tmp/fx3_crash/*/; do echo "-- $d"; ls -lh "$d" 2>&1; done
echo ===PSTORE===; ls -la /sys/fs/pstore/ 2>&1
echo ===WAKEUP_SOURCES===; cat /sys/kernel/debug/wakeup_sources 2>&1 | head -n 80
echo ===IRQ453_DETAIL===; cat /sys/kernel/irq/453/name /sys/kernel/irq/453/per_cpu_count /sys/kernel/irq/453/wakeup 2>&1; grep hs_uart_wakeup /proc/interrupts
echo ===MOUNT_DATA_HOLDERS===; cat /proc/mounts | grep " /data " ; echo --lsof-data--; timeout 25 lsof /data 2>&1 | head -n 160; echo --fuser--; timeout 10 fuser -m /data 2>&1 | head
echo ===DM===; ls -l /dev/block/dm-13 2>&1; dmsetup ls 2>&1 | head -n 30; cat /proc/partitions | head -n 40
echo ===DMESG_ERRORS_TAIL===; dmesg | grep -iE "error|fail|timeout|watchdog|BUG:|WARNING:|Call trace|hung|panic|oops|umount|busy|firmware|subsystem|ssr|-110" | tail -n 200
