#!/bin/bash
# Dual-channel capture for the Find X3 candidate.
#   WiFi (primary): adb connect 192.168.144.247:5555  -- survives USB death
#   USB  (secondary): through the OnePlus 8T OTG chain (needed for fastboot boot only)
#   fastboot still requires the 8T; flashing is never done.
export ADB=/home/bruce/android-sdk/platform-tools/adb
W=192.168.144.247:5555
D=192.168.144.228:5555
B=/data/adb/modules/adb-ndk/system/bin
S=7f95dee9
R=${1:-/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage4/run1}
mkdir -p "$R/dmesg"
now(){ date -u +%FT%TZ; }

echo "$(now) CAPTURE_START" >> "$R/timeline.txt"
$ADB connect $W >/dev/null 2>&1

# wait for the candidate to answer on either channel
CH=""
for i in $(seq 1 60); do
  sleep 2
  if timeout 6 $ADB -s $W shell true >/dev/null 2>&1; then CH=wifi; break; fi
  if timeout 6 $ADB -s $D shell "su -c '$B/adb -s $S shell true'" >/dev/null 2>&1; then CH=usb; break; fi
done
echo "$(now) FIRST_CHANNEL=$CH" >> "$R/timeline.txt"

# q: run one phone-side command on whichever channel is alive
q(){
  if timeout 8 $ADB -s $W shell "$1" 2>/dev/null | tr -d '\r'; then return 0; fi
  timeout 8 $ADB -s $D shell "su -c '$B/adb -s $S shell $1'" 2>/dev/null | tr -d '\r'
}

# 1) logcat stream over WiFi, restart on drop
(
  while true; do
    timeout 300 $ADB -s $W shell "logcat -b all -v epoch" >> "$R/logcat.txt" 2>> "$R/logcat.err"
    echo "$(now) logcat_restart" >> "$R/timeline.txt"
    sleep 1
    timeout 4 $ADB -s $W shell true >/dev/null 2>&1 || {
      for j in $(seq 1 30); do sleep 3; timeout 4 $ADB -s $W shell true >/dev/null 2>&1 && break; done; }
  done
) &

# 2) dmesg snapshots every 3 s (works as shell; no root needed on the candidate)
(
  for i in $(seq 1 300); do
    { echo "### $(now) n=$i"; q 'dmesg' ; } > "$R/dmesg/n-$i.txt" 2>/dev/null
    [ -s "$R/dmesg/n-$i.txt" ] || echo "$(now) dmesg_miss $i" >> "$R/timeline.txt"
    sleep 3
  done
) &

# 3) state probe every 5 s: uptime, boot_completed, adbd, wifi, usb-visible
(
  for i in $(seq 1 240); do
    { echo "=== $(now) i=$i"
      q 'cat /proc/uptime'
      q 'getprop sys.boot_completed'
      q 'getprop init.svc.adbd'
      q 'ip -4 addr show wlan0'
      timeout 6 $ADB -s $D shell "su -c 'lsusb'" 2>&1 | grep -c 22d9
    } >> "$R/state.txt" 2>&1
    sleep 5
  done
) &

wait
