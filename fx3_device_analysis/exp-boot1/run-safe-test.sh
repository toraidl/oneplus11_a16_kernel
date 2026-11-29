#!/bin/bash
# Safe one-shot fastboot boot test harness for unattended operation.
# - hard preflight checks (serial, stock kernel, boot_completed, battery)
# - circuit breaker: any unrecoverable anomaly writes STOP_ALL_TESTS and
#   blocks all future runs until manually cleared
# - two-phase evidence capture: recovery mode first (warm-reset evidence),
#   then normal boot
# usage: run-safe-test.sh <boot.img> <tag> [timeout_s]
SER=7f95dee9
IMG=$1
TAG=$2
TIMEOUT=${3:-180}
BASE=/home/bruce/kernel_build/fx3_device_analysis/exp-boot1
D=$BASE/device-logs/$TAG
STOPFILE=$BASE/device-logs/STOP_ALL_TESTS
mkdir -p "$D"
set +e
log(){ echo "$*" | tee -a "$D/test.log"; }
log "== start $TAG $(date) img=$IMG =="

if [ -f "$STOPFILE" ]; then
  log "ABORT: circuit breaker file exists: $STOPFILE"
  exit 90
fi
if [ ! -f "$IMG" ]; then log "ABORT: no image"; exit 91; fi

# ---------- preflight ----------
{
  echo "-- devices"; adb devices -l 2>&1
  st=$(adb -s "$SER" get-state 2>/dev/null | tr -d '\r')
  echo "state=$st"
  un=$(adb -s "$SER" shell uname -r 2>/dev/null | tr -d '\r')
  echo "uname=$un"
  bc=$(adb -s "$SER" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
  echo "boot_completed=$bc"
  cap=$(adb -s "$SER" shell 'dumpsys battery 2>/dev/null' 2>/dev/null | tr -d '\r' | awk '/^  level:/{print $2}' | head -1)
  echo "battery=$cap"
  chg=$(adb -s "$SER" shell 'dumpsys battery 2>/dev/null' 2>/dev/null | tr -d '\r' | awk '/PlugType/{print "plug="$2} /status:/{print "status="$2}' | tr '\n' ' ')
  echo "charge=$chg"
} > "$D/preflight.txt" 2>&1
cat "$D/preflight.txt" | tee -a "$D/test.log"

st=$(adb -s "$SER" get-state 2>/dev/null | tr -d '\r')
un=$(adb -s "$SER" shell uname -r 2>/dev/null | tr -d '\r')
bc=$(adb -s "$SER" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
cap=$(adb -s "$SER" shell 'dumpsys battery 2>/dev/null' 2>/dev/null | tr -d '\r' | awk '/^  level:/{print $2}' | head -1)
fail=''
[ "$st" = device ] || fail="not in adb device state ($st)"
echo "$un" | grep -q '4\.19' || fail="$fail uname-not-stock($un)"
[ "$bc" = 1 ] || fail="$fail boot_completed!=1"
[ -n "$cap" ] && [ "$cap" -ge 40 ] || fail="$fail battery-low-or-unknown($cap)"
if [ -n "$fail" ]; then
  log "ABORT preflight:$fail"
  exit 92
fi
log "preflight ok"

# ---------- boot test image ----------
adb -s "$SER" reboot bootloader >/dev/null 2>&1
fb=''
for i in $(seq 1 30); do fb=$(fastboot devices 2>/dev/null | awk -v s="$SER" '$1==s{print $1}'); [ -n "$fb" ] && break; sleep 1; done
if [ -z "$fb" ]; then
  log "ANOMALY: device did not enter fastboot; writing circuit breaker"
  date > "$STOPFILE"; echo "$TAG: no fastboot after reboot bootloader" >> "$STOPFILE"
  exit 93
fi
fastboot -s "$SER" boot "$IMG" > "$D/fastboot.txt" 2>&1; rc=$?
log "fastboot_rc=$rc"; cat "$D/fastboot.txt" | tee -a "$D/test.log"
if [ $rc -ne 0 ]; then
  log "ANOMALY: fastboot boot rc=$rc; trying fastboot reboot; circuit breaker"
  fastboot -s "$SER" reboot >> "$D/fastboot.txt" 2>&1
  date > "$STOPFILE"; echo "$TAG: fastboot boot rc=$rc" >> "$STOPFILE"
  exit 94
fi

# ---------- poll & two-phase capture ----------
start=$(date +%s)
rec_done=0
final=none
while :; do
  now=$(date +%s); t=$((now-start))
  [ $t -gt "$TIMEOUT" ] && final=timeout && break
  fb=$(fastboot devices 2>/dev/null | awk -v s="$SER" '$1==s{print "fastboot"}')
  adbst=$(adb -s "$SER" get-state 2>/dev/null | tr -d '\r')
  edl=$(lsusb 2>/dev/null | grep -i '05c6:9008' | head -1)
  mode=none
  if [ -n "$adbst" ]; then
    rec=$(adb -s "$SER" shell 'test -f /init.recovery.qcom.rc && echo yes || echo no' 2>/dev/null | tr -d '\r' | tail -1)
    mode="adb_$([ "$rec" = yes ] && echo recovery || echo normal)"
  elif [ -n "$fb" ]; then mode=fastboot
  elif [ -n "$edl" ]; then mode=edl
  fi
  log "t=${t}s mode=$mode"

  if [ "$mode" = edl ]; then final=edl; break; fi

  if [ "$mode" = adb_recovery ] && [ $rec_done -eq 0 ]; then
    rec_done=1
    log "-- capturing recovery evidence"
    adb -s "$SER" exec-out 'cat /proc/boot_dmesg' > "$D/rec-boot_dmesg.txt" 2>/dev/null
    adb -s "$SER" shell 'grep -a "PM: .*RESET" /proc/boot_dmesg 2>/dev/null | head -4; grep -a "Oppo Boot Reason\|Booting Into" /proc/boot_dmesg 2>/dev/null | head -4' > "$D/rec-resetlines.txt" 2>&1
    adb -s "$SER" shell 'mkdir -p /sys/fs/pstore 2>/dev/null; mount -t pstore pstore /sys/fs/pstore 2>/dev/null; ls -la /sys/fs/pstore' > "$D/rec-pstore-ls.txt" 2>&1
    for f in $(adb -s "$SER" shell 'ls /sys/fs/pstore 2>/dev/null' 2>/dev/null | tr -d '\r'); do
      case "$f" in ''|.) continue;; esac
      adb -s "$SER" exec-out "cat /sys/fs/pstore/$f" > "$D/rec-pstore-$f.bin" 2>/dev/null
    done
    adb -s "$SER" shell 'echo ---uname; uname -a; echo ---props; getprop ro.bootmode; getprop ro.boot.bootreason 2>/dev/null' > "$D/rec-props.txt" 2>&1
    log "-- rebooting recovery to normal"
    adb -s "$SER" reboot >/dev/null 2>&1
    sleep 5
  elif [ "$mode" = adb_normal ]; then
    final=normal
    break
  fi
  sleep 2
done

echo "$final" > "$D/final-mode.txt"
log "final=$final"

if [ "$final" = normal ]; then
  adb -s "$SER" shell 'echo ---uname; uname -a; echo ---bc; getprop sys.boot_completed' > "$D/final-state.txt" 2>&1
  cat "$D/final-state.txt" | tee -a "$D/test.log"
  un=$(adb -s "$SER" shell uname -r 2>/dev/null | tr -d '\r')
  echo "$un" | grep -q '4\.19' || { log "ANOMALY: not stock kernel after test"; date > "$STOPFILE"; echo "$TAG: post-test kernel $un" >> "$STOPFILE"; exit 95; }
  log "== done $TAG OK =="
  exit 0
fi

# recovery ladder
if [ "$final" = fastboot ]; then
  log "device stuck in fastboot; fastboot reboot"
  fastboot -s "$SER" reboot >> "$D/fastboot.txt" 2>&1
fi
log "ANOMALY final=$final; writing circuit breaker"
date > "$STOPFILE"; echo "$TAG: final=$final" >> "$STOPFILE"
exit 96
