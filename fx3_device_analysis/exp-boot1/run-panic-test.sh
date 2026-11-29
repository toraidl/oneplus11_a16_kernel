#!/bin/bash
SER=7f95dee9
IMG=${1:-/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/out/stock419-panic-boot.img}
TAG=${2:-stockpanic}
BASE=/home/bruce/kernel_build/fx3_device_analysis/exp-boot1
D=$BASE/device-logs/$TAG
mkdir -p "$D"
set +e
log(){ echo "$*" | tee -a "$D/test.log"; }
log "== start $TAG $(date) img=$IMG =="
adb -s "$SER" shell 'echo prealive; getprop sys.boot_completed' > "$D/prealive.txt" 2>&1
adb -s "$SER" shell 'if [ -f /init.recovery.qcom.rc ]; then cat /dev/block/by-name/oplusreserve5; else su -c "cat /dev/block/by-name/oplusreserve5"; fi' > "$D/oplusreserve5-pre.img" 2>/dev/null
ls -lh "$D/oplusreserve5-pre.img" | tee -a "$D/test.log"
log '== reboot bootloader =='
adb -s "$SER" reboot bootloader >/dev/null 2>&1
fb=''
for i in $(seq 1 30); do fb=$(fastboot devices 2>/dev/null | awk -v s="$SER" '$1==s{print $1}'); [ -n "$fb" ] && break; sleep 1; done
log "fastboot_present=${fb:-no}"
fastboot -s "$SER" boot "$IMG" > "$D/fastboot.txt" 2>&1; rc=$?
log "fastboot_rc=$rc"; cat "$D/fastboot.txt" | tee -a "$D/test.log"
mode=none
for i in $(seq 1 48); do
  fb=$(fastboot devices 2>/dev/null | awk -v s="$SER" '$1==s{print "fastboot"}')
  adbst=$(adb -s "$SER" get-state 2>/dev/null | tr -d '\r')
  edl=$(lsusb 2>/dev/null | grep -i '05c6:9008' | head -1)
  if [ -n "$adbst" ]; then
    rec=$(adb -s "$SER" shell 'test -f /init.recovery.qcom.rc && echo yes || echo no' 2>/dev/null | tr -d '\r' | tail -1)
    mode="adb_$([ "$rec" = yes ] && echo recovery || echo normal)"
  elif [ -n "$fb" ]; then mode=fastboot; elif [ -n "$edl" ]; then mode=edl; else mode=none; fi
  log "t=$((i*5))s mode=$mode"
  case "$mode" in adb_*|edl) break;; esac
  sleep 5
done
echo "$mode" > "$D/final-mode.txt"
if [[ "$mode" == adb_* ]]; then
  adb -s "$SER" shell 'echo ---props; getprop ro.bootmode; getprop ro.boot.bootreason; getprop sys.boot_completed; echo ---files; ls /init.recovery.qcom.rc /system/bin/recovery 2>&1; echo ---uname; uname -a' > "$D/adb-state.txt" 2>&1
  adb -s "$SER" exec-out 'cat /proc/boot_dmesg' > "$D/boot_dmesg.raw" 2>/dev/null
  adb -s "$SER" shell 'su -c "ls -la /sys/fs/pstore; tar cf - -C /sys/fs/pstore . 2>/dev/null"' > "$D/pstore-shell.tar" 2>/dev/null
  adb -s "$SER" shell 'if [ -f /init.recovery.qcom.rc ]; then cat /dev/block/by-name/oplusreserve5; else su -c "cat /dev/block/by-name/oplusreserve5"; fi' > "$D/oplusreserve5-post.img" 2>/dev/null
fi
ls -lh "$D"/* 2>&1 | tee -a "$D/test.log" | tail -30
log "== done $TAG =="
