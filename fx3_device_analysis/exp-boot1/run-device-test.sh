#!/bin/bash
SER=7f95dee9
BASE=/home/bruce/kernel_build/fx3_device_analysis/exp-boot1
LOGD=$BASE/device-logs
IMG=$BASE/out/findx3-515-exp-boot.img
mkdir -p "$LOGD"
set +e
echo "== baseline pull $(date) ==" | tee "$LOGD/test-run.log"
adb -s "$SER" exec-out 'su -c "cat /dev/block/by-name/oplusreserve5"' > "$LOGD/oplusreserve5-pre.img" 2>>"$LOGD/test-run.log"
ls -lh "$LOGD/oplusreserve5-pre.img" | tee -a "$LOGD/test-run.log"
echo "== reboot bootloader ==" | tee -a "$LOGD/test-run.log"
adb -s "$SER" reboot bootloader >>"$LOGD/test-run.log" 2>&1
for i in $(seq 1 30); do fastboot -s "$SER" devices >/dev/null 2>&1 && break; sleep 1; done
fastboot -s "$SER" devices 2>&1 | tee -a "$LOGD/test-run.log"
echo "== fastboot boot ==" | tee -a "$LOGD/test-run.log"
fastboot -s "$SER" boot "$IMG" >"$LOGD/fastboot-boot.txt" 2>&1
rc=$?; echo "fastboot_rc=$rc" | tee -a "$LOGD/test-run.log"; cat "$LOGD/fastboot-boot.txt" | tee -a "$LOGD/test-run.log"
echo "== polling ==" | tee -a "$LOGD/test-run.log"
for i in $(seq 1 24); do
  st="none"
  adb -s "$SER" get-state >/dev/null 2>&1 && st="adb"
  fastboot -s "$SER" devices >/dev/null 2>&1 && st="${st}+fastboot"
  echo "t=$((i*5))s $st" | tee -a "$LOGD/test-run.log"
  [ "$st" != none ] && [ "$st" != fastboot ] && break
  sleep 5
done
adb -s "$SER" wait-for-device 2>/dev/null
adb -s "$SER" shell 'getprop sys.boot_completed' 2>/dev/null | tr -d '\r' > "$LOGD/boot_completed.txt"
for i in $(seq 1 30); do grep -q 1 "$LOGD/boot_completed.txt" && break; sleep 2; adb -s "$SER" shell 'getprop sys.boot_completed' 2>/dev/null | tr -d '\r' > "$LOGD/boot_completed.txt"; done
echo "boot_completed=$(cat "$LOGD/boot_completed.txt" 2>/dev/null)" | tee -a "$LOGD/test-run.log"
{
echo '--- post uname'; adb -s "$SER" shell 'uname -a' 2>&1
echo '--- post cmdline'; adb -s "$SER" shell 'cat /proc/cmdline' 2>&1
echo '--- post pstore'; adb -s "$SER" shell 'su -c "ls -la /sys/fs/pstore 2>&1"' 2>&1
} | tee "$LOGD/posttest-state.txt"
adb -s "$SER" exec-out 'su -c "tar cf - -C /sys/fs/pstore . 2>/dev/null"' > "$LOGD/pstore-post.tar" 2>/dev/null
adb -s "$SER" exec-out 'su -c "cat /dev/block/by-name/oplusreserve5"' > "$LOGD/oplusreserve5-post.img" 2>/dev/null
ls -lh "$LOGD/oplusreserve5-post.img" "$LOGD/pstore-post.tar" 2>&1 | tee -a "$LOGD/test-run.log"
echo DONE | tee -a "$LOGD/test-run.log"
