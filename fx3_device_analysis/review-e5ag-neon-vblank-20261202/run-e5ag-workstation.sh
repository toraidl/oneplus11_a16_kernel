#!/usr/bin/env bash
# E5o diagnostic boot, workstation USB host.  One temporary fastboot boot.
set -u

D=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$D")
IMG=$D/E5ag-drm-ab.img
IMG_SHA=b480129913d7d59645eb674da8daac1b6058aa1409166171b42c5b5d0fa5ea8e
ADB=${ADB:-/home/bruce/platform-tools/adb}
FB=${FB:-/home/bruce/platform-tools/fastboot}
KEYDIR=${KEYDIR:-/tmp/fx3-8t-host-key}
KEY_SHA=d0b8bb1d8adb59b143fc3c358a5f7ff863f0ae66d70677c41d097b68e4c1c383
export ANDROID_USER_HOME="$KEYDIR"
export ADB_VENDOR_KEYS="$KEYDIR/.android/adbkey"

RUN=$F/e4f-e5ag-run-$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$RUN"
log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*" | tee -a "$RUN/run.log"; }
die() { log "ABORT: $*"; exit 2; }

[ -x "$ADB" ] || die "adb missing"
[ -x "$FB" ] || die "fastboot missing"
[ -f "$IMG" ] || die "image missing"
GOT=$(sha256sum "$IMG" | awk '{print $1}')
[ "$GOT" = "$IMG_SHA" ] || die "image sha mismatch: $GOT"
[ -f "$D/ALLOW_RUN" ] || die "ALLOW_RUN missing"
grep -q "$IMG_SHA" "$D/ALLOW_RUN" || die "ALLOW_RUN does not name this image"
[ -f "$KEYDIR/.android/adbkey" ] || die "host key missing"
K=$(awk '{print $1}' "$KEYDIR/.android/adbkey.pub" | base64 -d 2>/dev/null | sha256sum | awk '{print $1}')
[ "$K" = "$KEY_SHA" ] || die "host key hash mismatch: $K"
log "image=$IMG_SHA key=$K"

"$ADB" kill-server >/dev/null 2>&1
"$ADB" start-server >/dev/null 2>&1 || die "adb start-server failed"
S=$("$ADB" devices | awk 'NR>1 && $2=="device"{print $1; exit}')
[ -n "$S" ] || die "no authorized stock ADB device"
MODEL=$("$ADB" -s "$S" shell getprop ro.product.model | tr -d '\r')
DEVICE=$("$ADB" -s "$S" shell getprop ro.product.device | tr -d '\r')
KERNEL=$("$ADB" -s "$S" shell uname -r | tr -d '\r')
BOOT=$("$ADB" -s "$S" shell getprop sys.boot_completed | tr -d '\r')
VSTATE=$("$ADB" -s "$S" shell cat /proc/cmdline | tr ' ' '\n' | grep '^androidboot.vbmeta.device_state=' | cut -d= -f2 | tr -d '\r')
[ "$MODEL" = PEDM00 ] && [ "$DEVICE" = OP4E5D ] || die "not the Find X3"
case "$KERNEL" in 4.19*) : ;; *) die "stock kernel not 4.19: $KERNEL" ;; esac
[ "$BOOT" = 1 ] || die "stock boot_completed=$BOOT"
[ "$VSTATE" = unlocked ] || die "bootloader not unlocked: $VSTATE"
BOOTID=$("$ADB" -s "$S" shell cat /proc/sys/kernel/random/boot_id | tr -d '\r')
printf 'serial=%s\nmodel=%s\ndevice=%s\nkernel=%s\nboot_completed=%s\nvbmeta=%s\nboot_id=%s\n' \
  "$S" "$MODEL" "$DEVICE" "$KERNEL" "$BOOT" "$VSTATE" "$BOOTID" | tee "$RUN/identity-pre.txt"
log "stock verified serial=$S boot_id=$BOOTID"

ENF=$("$ADB" -s "$S" shell su -c getenforce | tr -d '\r')
[ "$ENF" = Enforcing ] && "$ADB" -s "$S" shell su -c 'setenforce 0' || true
BLK=$("$ADB" -s "$S" shell su -c 'readlink -f /dev/block/by-name/oplusreserve5 2>/dev/null' | tr -d '\r')
[ -n "$BLK" ] || BLK=/dev/block/sdf17
SIZE=$("$ADB" -s "$S" shell su -c "blockdev --getsize64 $BLK" | tr -d '\r')
[ "$SIZE" = 67108864 ] || die "reserve5 size $SIZE"
TAIL_MB=$((SIZE / 1048576 - 2))
log "reserve5=$BLK size=$SIZE clear tail_mb=$TAIL_MB"
"$ADB" -s "$S" shell su -c "dd if=/dev/zero of=$BLK bs=1048576 seek=$TAIL_MB count=2 conv=notrunc 2>/dev/null" || die "tail clear failed"
"$ADB" -s "$S" exec-out su -c "cat $BLK" > "$RUN/oplusreserve5-pre.img" || die "pre image failed"
[ -s "$RUN/oplusreserve5-pre.img" ] || die "empty pre image"
sha256sum "$RUN/oplusreserve5-pre.img" > "$RUN/pre.sha256"
[ "$ENF" = Enforcing ] && "$ADB" -s "$S" shell su -c 'setenforce 1' || true
log "pre $(cat "$RUN/pre.sha256")"

"$ADB" -s "$S" reboot bootloader || die "reboot bootloader failed"
FS=""
for _ in $(seq 1 40); do
  FS=$("$FB" devices 2>/dev/null | awk 'NR==1{print $1}')
  [ -n "$FS" ] && break
  sleep 1
done
[ -n "$FS" ] || die "device did not reach fastboot"
log "fastboot serial=$FS"
timeout 60 "$FB" -s "$FS" boot "$IMG" > "$RUN/fastboot-boot.txt" 2>&1
log "fastboot boot rc=$? output=$(tr '\n' ' ' < "$RUN/fastboot-boot.txt")"

LIVE=0
RECOVERED=0
for _ in $(seq 1 120); do
  T=$("$ADB" devices | awk 'NR>1 && $2=="device"{print $1; exit}')
  if [ -n "$T" ]; then
    R=$("$ADB" -s "$T" shell uname -r 2>/dev/null | tr -d '\r')
    case "$R" in
      5.15*) S=$T; LIVE=1; log "5.15 ADB up serial=$S"; break ;;
      4.19*)
        B=$("$ADB" -s "$T" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
        if [ "$B" = 1 ]; then S=$T; RECOVERED=1; log "stock recovered by watchdog serial=$S"; break; fi ;;
    esac
  fi
  sleep 1
done

if [ "$LIVE" = 1 ]; then
  cap() { "$ADB" -s "$S" shell "$1" > "$RUN/$2" 2>&1 || true; log "captured $2 ($(wc -l < "$RUN/$2") lines)"; }
  cap 'id; uname -a; cat /proc/sys/kernel/random/boot_id; cat /proc/cmdline; getprop sys.boot_completed' live-identity.txt
  cap 'dmesg' live-dmesg.txt
  cap 'ls -l /dev/dri /dev/kgsl-3d0 /dev/ion 2>&1; echo ---; ls /sys/class/drm; echo ---; for c in /sys/class/drm/card*; do echo $c; cat $c/status 2>/dev/null; done' live-drm.txt
  cap 'find /sys/devices/platform -maxdepth 4 -name "*smmu_sde*" -print 2>/dev/null | while read d; do echo "== $d"; cat "$d/uevent"; readlink "$d/driver"; readlink "$d/iommu_group"; done' live-smmu.txt
  cap 'cat /proc/modules | grep -E "msm_drm|arm_smmu|msm_smmu"; echo ---; cat /sys/kernel/debug/devices_deferred 2>/dev/null | head -40; echo ---; cat /sys/kernel/debug/dri/0/name 2>/dev/null' live-state.txt
  for n in $(seq 1 30); do
    timeout 15 "$ADB" -s "$S" wait-for-device >/dev/null 2>&1 || true
    cap "dmesg | grep -aE 'FX3SEL E5AG|E5AG_INIT|setcrtc_|getcrtc|flip_|vblank_|worker_|watch_|PANEL_DEAD|underflow|RCG|dsi.*error' | tail -30; echo ---; dmesg | tail -30; echo ---; ps -A -o pid,ppid,pgid,sid,stat,comm | grep -E 'fx3-e5ag|fx3-drm| init$'; echo ---; cat /proc/uptime; getprop sys.boot_completed; cat /sys/class/drm/card0-DSI-1/status 2>/dev/null" "live-poll-$n.txt"
    sleep 2
  done
  cap 'cat /sys/class/drm/card0-DSI-1/status; echo ---; cat /sys/class/drm/card0-DSI-1/modes' live-dsi.txt
  cap 'service list | grep -iE "composer|allocator|perf" ; echo ---; service check android.hardware.graphics.composer3.IComposer/default; service check android.hardware.graphics.allocator.IAllocator/default; service check vendor.qti.hardware.perf2.IPerf/default; echo ---; timeout 10 dumpsys SurfaceFlinger | head -50' late-hwc.txt
  cap 'logcat -b all -d -v monotonic' live-logcat.txt
  cap 'dmesg' live-dmesg-mid.txt
  DONE=0
  for _ in $(seq 1 30); do
    if "$ADB" -s "$S" shell dmesg 2>/dev/null | grep -q 'collector_done'; then DONE=1; break; fi
    sleep 2
  done
  cap 'dmesg' live-dmesg-final.txt
  log "collector_done=$DONE"
  "$ADB" -s "$S" reboot >/dev/null 2>&1 || log "reboot to stock did not return"
elif [ "$RECOVERED" != 1 ]; then
  log "no 5.15 ADB and no stock recovery within 120 s"
  echo 3 > "$RUN/result.code"
  exit 3
fi

STOCK=0
for _ in $(seq 1 120); do
  T=$("$ADB" devices | awk 'NR>1 && $2=="device"{print $1; exit}')
  if [ -n "$T" ]; then
    R=$("$ADB" -s "$T" shell uname -r 2>/dev/null | tr -d '\r')
    B=$("$ADB" -s "$T" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
    case "$R" in 4.19*) [ "$B" = 1 ] && { S=$T; STOCK=1; break; } ;; esac
  fi
  sleep 1
done
if [ "$STOCK" != 1 ]; then
  log "stock did not return"
  echo 4 > "$RUN/result.code"
  exit 4
fi
NEWID=$("$ADB" -s "$S" shell cat /proc/sys/kernel/random/boot_id | tr -d '\r')
log "stock returned serial=$S boot_id=$NEWID live=$LIVE recovered=$RECOVERED"
printf 'serial=%s\nkernel=%s\nboot_completed=1\nboot_id=%s\n' "$S" "$("$ADB" -s "$S" shell uname -r | tr -d '\r')" "$NEWID" > "$RUN/identity-post.txt"

"$ADB" -s "$S" exec-out su -c "cat $BLK" > "$RUN/oplusreserve5-post.img" || log "post image failed"
if [ -s "$RUN/oplusreserve5-post.img" ]; then
  sha256sum "$RUN/oplusreserve5-post.img" > "$RUN/post.sha256"
  dd if="$RUN/oplusreserve5-post.img" of="$RUN/oplusreserve5-post-tail.img" bs=1048576 skip=62 count=2 status=none
  sha256sum "$RUN/oplusreserve5-post-tail.img" > "$RUN/post-tail.sha256"
  python3 "$F/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py" \
    "$RUN/oplusreserve5-post.img" > "$RUN/parse.json" 2> "$RUN/parse.err"
  log "post=$(cat "$RUN/post.sha256") parse_rc=$?"
fi
"$ADB" -s "$S" exec-out su -c 'tar -C /sys/fs/pstore -cf - . 2>/dev/null' > "$RUN/pstore.tar" 2>/dev/null || true

if [ "$LIVE" = 1 ]; then echo 0 > "$RUN/result.code"; else echo 6 > "$RUN/result.code"; fi
log "run dir $RUN"
