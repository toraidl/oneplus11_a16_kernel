#!/bin/bash
SER=7f95dee9
IMG=${1:-/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/out/findx3-515-usbdiag-boot.img}
TAG=${2:-usbdiag1}
BASE=/home/bruce/kernel_build/fx3_device_analysis/exp-boot1
D=$BASE/device-logs/$TAG
mkdir -p "$D"
set +e
log(){ echo "$*" | tee -a "$D/test.log"; }
log "== start $TAG $(date) img=$IMG =="
adb -s "$SER" reboot bootloader >/dev/null 2>&1
fb=''
for i in $(seq 1 30); do fb=$(fastboot devices 2>/dev/null | awk -v s="$SER" '$1==s{print $1}'); [ -n "$fb" ] && break; sleep 1; done
log "fastboot_present=${fb:-no}"
fastboot -s "$SER" boot "$IMG" > "$D/fastboot.txt" 2>&1; rc=$?
log "fastboot_rc=$rc"; cat "$D/fastboot.txt" | tee -a "$D/test.log"
start=$(date +%s)
for i in $(seq 1 110); do
  now=$(date +%s); t=$((now-start))
  acm=$(ls /dev/ttyACM* 2>/dev/null | head -1)
  usb=$(lsusb 2>/dev/null | grep -i '1209:0001' | head -1)
  adbst=$(adb -s "$SER" get-state 2>/dev/null | tr -d '\r')
  fb=$(fastboot devices 2>/dev/null | awk -v s="$SER" '$1==s{print "fastboot"}')
  log "t=${t}s acm=${acm:-none} usb1209=$([ -n "$usb" ] && echo yes || echo no) adb=${adbst:-none} fb=${fb:-none}"
  [ -n "$usb" ] && echo "$usb" >> "$D/usb1209.txt"
  if [ -n "$acm" ]; then
    echo "$acm" > "$D/acm-device.txt"
    timeout 25 cat "$acm" > "$D/acm-output.txt" 2>/dev/null &
    catpid=$!
    wait $catpid
    break
  fi
  [ -n "$adbst" ] && break
  sleep 1
done
adb -s "$SER" shell 'echo state; uname -a; getprop sys.boot_completed' > "$D/adb-state.txt" 2>&1
ls -lh "$D"/* 2>&1 | tee -a "$D/test.log" | tail -30
log "== done $TAG =="
