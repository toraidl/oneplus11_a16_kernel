#!/bin/bash
# Dual-channel capture for the Find X3 candidate.  v2: real channel probing.
#   WiFi: 192.168.144.247:5555  (usable once Android brings up wlan0/adbd)
#   USB : through the OnePlus 8T OTG chain (available from early boot; needed for fastboot)
#
# v1 bug: `if adb ... | tr -d '\r'` tested tr's status, so the WiFi branch always
# "succeeded" with empty output and the USB branch was never taken.
export ADB=/home/bruce/android-sdk/platform-tools/adb
W=192.168.144.247:5555
D=192.168.144.228:5555
B=/data/adb/modules/adb-ndk/system/bin
S=7f95dee9
R=${1:?usage: capture-dual.sh <run-dir>}
mkdir -p "$R/dmesg"
now(){ date -u +%FT%TZ; }
: > "$R/timeline.txt"

wifi_ok(){ timeout 5 $ADB -s $W shell true >/dev/null 2>&1; }
usb_ok(){ timeout 7 $ADB -s $D shell "su -c '$B/adb -s $S shell true'" >/dev/null 2>&1; }

# run one command on whichever channel answers; prints nothing when neither does
phone(){
  if wifi_ok; then timeout 8 $ADB -s $W shell "$1" 2>/dev/null | tr -d '\r'; return $?; fi
  if usb_ok; then timeout 8 $ADB -s $D shell "su -c '$B/adb -s $S shell $1'" 2>/dev/null | tr -d '\r'; return $?; fi
  return 1
}

echo "$(now) CAPTURE_START" >> "$R/timeline.txt"
$ADB connect $W >/dev/null 2>&1

# wait for the candidate
for i in $(seq 1 90); do
  if usb_ok; then echo "$(now) FIRST_CHANNEL=usb" >> "$R/timeline.txt"; break; fi
  if wifi_ok; then echo "$(now) FIRST_CHANNEL=wifi" >> "$R/timeline.txt"; break; fi
  echo "$(now) wait[$i]" >> "$R/timeline.txt"
  sleep 2
done

# 1) logcat: stream over USB when USB answers, else WiFi; restart on drop
(
  while true; do
    if usb_ok; then
      timeout 240 $ADB -s $D shell "su -c '$B/adb -s $S shell logcat -b all -v epoch'" >> "$R/logcat.txt" 2>>"$R/logcat.err"
      echo "$(now) logcat_usb_restart" >> "$R/timeline.txt"
    elif wifi_ok; then
      timeout 240 $ADB -s $W shell "logcat -b all -v epoch" >> "$R/logcat.txt" 2>>"$R/logcat.err"
      echo "$(now) logcat_wifi_restart" >> "$R/timeline.txt"
    else
      echo "$(now) logcat_no_channel" >> "$R/timeline.txt"
    fi
    sleep 1
  done
) &

# 2) dmesg snapshot every 3 s
(
  for i in $(seq 1 300); do
    { echo "### $(now) n=$i"; phone 'dmesg'; } > "$R/dmesg/n-$i.txt" 2>/dev/null
    [ -s "$R/dmesg/n-$i.txt" ] || echo "$(now) dmesg_miss $i" >> "$R/timeline.txt"
    sleep 3
  done
) &

# 3) state probe every 5 s
(
  for i in $(seq 1 300); do
    {
      echo "=== $(now) i=$i"
      echo "uptime=$(phone 'cat /proc/uptime')"
      echo "completed=$(phone 'getprop sys.boot_completed')"
      echo "adbd=$(phone 'getprop init.svc.adbd')"
      echo "capacity=$(phone 'cat /sys/class/power_supply/battery/capacity')"
      echo "usb_seen_on_8t=$(timeout 6 $ADB -s $D shell "su -c 'lsusb'" 2>&1 | grep -c 22d9)"
    } >> "$R/state.txt" 2>&1
    sleep 5
  done
) &

wait
