#!/usr/bin/env bash
# E5n single reviewed boot, workstation USB host.  One temporary fastboot
# boot; no flash and no partition write outside the collector tail.
set -u

D=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$D")
IMG=$D/E5n-mdp-aspace.img
IMG_SHA=413c88af6323d838ccf4be5071dc8e183fcbf6e11b875f9594378aa3955fae23
ADB=${ADB:-/home/bruce/platform-tools/adb}
FB=${FB:-/home/bruce/platform-tools/fastboot}
KEYDIR=${KEYDIR:-/tmp/fx3-8t-host-key}
KEY_SHA=d0b8bb1d8adb59b143fc3c358a5f7ff863f0ae66d70677c41d097b68e4c1c383
export ANDROID_USER_HOME="$KEYDIR"
export ADB_VENDOR_KEYS="$KEYDIR/.android/adbkey"

RUN=$F/e4f-e5n-run-$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$RUN"
log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*" | tee -a "$RUN/run.log"; }
die() { log "ABORT: $*"; exit 2; }

[ -x "$ADB" ] || die "adb missing: $ADB"
[ -x "$FB" ] || die "fastboot missing: $FB"
[ -f "$IMG" ] || die "image missing: $IMG"
GOT=$(sha256sum "$IMG" | awk '{print $1}')
[ "$GOT" = "$IMG_SHA" ] || die "image sha mismatch: $GOT"
[ -f "$D/ALLOW_RUN" ] || die "ALLOW_RUN missing in $D"
grep -q "$IMG_SHA" "$D/ALLOW_RUN" || die "ALLOW_RUN does not name this image"
[ -f "$KEYDIR/.android/adbkey" ] && [ -f "$KEYDIR/.android/adbkey.pub" ] || die "host key pair missing"
K=$(awk '{print $1}' "$KEYDIR/.android/adbkey.pub" | base64 -d 2>/dev/null | sha256sum | awk '{print $1}')
[ "$K" = "$KEY_SHA" ] || die "host public key hash mismatch: $K"
log "image=$IMG_SHA key=$K"

"$ADB" kill-server >/dev/null 2>&1
"$ADB" start-server >/dev/null 2>&1 || die "adb start-server failed"
S=$("$ADB" devices | awk 'NR>1 && $2=="device"{print $1; exit}')
[ -n "$S" ] || die "no authorized stock ADB device"
MODEL=$("$ADB" -s "$S" shell getprop ro.product.model 2>/dev/null | tr -d '\r')
DEVICE=$("$ADB" -s "$S" shell getprop ro.product.device 2>/dev/null | tr -d '\r')
KERNEL=$("$ADB" -s "$S" shell uname -r 2>/dev/null | tr -d '\r')
BOOT=$("$ADB" -s "$S" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
UNAMEV=$("$ADB" -s "$S" shell uname -v 2>/dev/null | tr -d '\r')
[ "$MODEL" = PEDM00 ] && [ "$DEVICE" = OP4E5D ] || die "not the Find X3: $S $MODEL/$DEVICE"
case "$KERNEL" in 4.19*) : ;; *) die "stock kernel is not 4.19: $KERNEL" ;; esac
[ "$BOOT" = 1 ] || die "stock boot_completed=$BOOT"
VSTATE=$("$ADB" -s "$S" shell cat /proc/cmdline 2>/dev/null | tr ' ' '\n' | grep '^androidboot.vbmeta.device_state=' | cut -d= -f2 | tr -d '\r')
[ "$VSTATE" = unlocked ] || die "bootloader is not unlocked: $VSTATE"
BOOTID=$("$ADB" -s "$S" shell cat /proc/sys/kernel/random/boot_id | tr -d '\r')
printf 'serial=%s\nmodel=%s\ndevice=%s\nkernel=%s\nuname_v=%s\nboot_completed=%s\nvbmeta=%s\nboot_id=%s\n' \
  "$S" "$MODEL" "$DEVICE" "$KERNEL" "$UNAMEV" "$BOOT" "$VSTATE" "$BOOTID" | tee "$RUN/identity-pre.txt"
log "stock verified serial=$S boot_id=$BOOTID"

ENF=$("$ADB" -s "$S" shell su -c getenforce | tr -d '\r')
[ "$ENF" = Enforcing ] && "$ADB" -s "$S" shell su -c 'setenforce 0' || true
BLK=$("$ADB" -s "$S" shell su -c 'readlink -f /dev/block/by-name/oplusreserve5 2>/dev/null' | tr -d '\r')
[ -n "$BLK" ] || BLK=/dev/block/sdf17
SIZE=$("$ADB" -s "$S" shell su -c "blockdev --getsize64 $BLK" | tr -d '\r')
[ "$SIZE" = 67108864 ] || die "reserve5 size $SIZE via $BLK"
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
for _ in $(seq 1 120); do
  T=$("$ADB" devices | awk 'NR>1 && $2=="device"{print $1; exit}')
  if [ -n "$T" ]; then
    R=$("$ADB" -s "$T" shell uname -r 2>/dev/null | tr -d '\r')
    case "$R" in 5.15*) S=$T; LIVE=1; log "5.15 ADB up serial=$S"; break ;; esac
  fi
  sleep 1
done
if [ "$LIVE" != 1 ]; then
  log "no 5.15 ADB within 120 s"
  echo 3 > "$RUN/result.code"
  exit 3
fi

cap() { "$ADB" -s "$S" shell "$1" > "$RUN/$2" 2>&1; log "captured $2 ($(wc -l < "$RUN/$2") lines)"; }
cap 'id; uname -a; cat /etc/hostname 2>/dev/null; cat /proc/sys/kernel/random/boot_id; cat /proc/cmdline; getprop sys.boot_completed' live-identity.txt
cap 'dmesg' live-dmesg.txt
cap 'ls -l /dev/dri /dev/kgsl-3d0 /dev/ion 2>&1; echo ---; ls /sys/class/drm; echo ---; for c in /sys/class/drm/card*; do echo $c; cat $c/status 2>/dev/null; done' live-drm.txt
cap 'find /sys/devices/platform -maxdepth 4 -name "*smmu_sde*" -print 2>/dev/null | while read d; do echo "== $d"; cat "$d/uevent"; readlink "$d/driver"; readlink "$d/iommu_group"; done' live-smmu.txt
cap 'cat /proc/modules | grep -E "msm_drm|msm_smmu"; echo ---; cat /sys/kernel/debug/devices_deferred 2>/dev/null | head -40; echo ---; cat /sys/kernel/debug/dri/0/name 2>/dev/null' live-state.txt
cap 'for d in /sys/devices/platform/soc/*/qcom,mdss_mdp* /sys/devices/platform/soc/*mdss_mdp*; do [ -e "$d/power/runtime_status" ] && { echo "== $d"; cat "$d/power/runtime_status"; cat "$d/power/control"; }; done' live-mdp-pm.txt

DONE=0
for _ in $(seq 1 30); do
  if "$ADB" -s "$S" shell dmesg 2>/dev/null | grep -q 'collector_done'; then DONE=1; break; fi
  sleep 2
done
cap 'dmesg' live-dmesg-final.txt
log "collector_done=$DONE"

"$ADB" -s "$S" reboot >/dev/null 2>&1 || log "reboot to stock did not return"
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
[ "$STOCK" = 1 ] || { log "stock did not return"; echo 4 > "$RUN/result.code"; exit 4; }
NEWID=$("$ADB" -s "$S" shell cat /proc/sys/kernel/random/boot_id | tr -d '\r')
log "stock returned serial=$S boot_id=$NEWID"
printf 'serial=%s\nkernel=%s\nboot_completed=1\nboot_id=%s\n' "$S" "$( "$ADB" -s "$S" shell uname -r | tr -d '\r')" "$NEWID" > "$RUN/identity-post.txt"
"$ADB" -s "$S" exec-out su -c "cat $BLK" > "$RUN/oplusreserve5-post.img" || log "post image failed"
[ -s "$RUN/oplusreserve5-post.img" ] && {
  sha256sum "$RUN/oplusreserve5-post.img" > "$RUN/post.sha256"
  dd if="$RUN/oplusreserve5-post.img" of="$RUN/oplusreserve5-post-tail.img" bs=1048576 skip=62 count=2 status=none
  sha256sum "$RUN/oplusreserve5-post-tail.img" > "$RUN/post-tail.sha256"
  python3 "$F/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py" \
    "$RUN/oplusreserve5-post.img" > "$RUN/parse.json" 2> "$RUN/parse.err"
  log "post=$(cat "$RUN/post.sha256") parse_rc=$?"
}
"$ADB" -s "$S" exec-out su -c 'tar -C /sys/fs/pstore -cf - . 2>/dev/null' > "$RUN/pstore.tar" 2>/dev/null || true

if grep -qE 'failed to get aspace|Failed to allocate reg dma|kernel BUG at|failed to enable_s1_translations|kms hw init failed' "$RUN/live-dmesg.txt"; then
  log "FAIL markers present in live dmesg"
  echo 5 > "$RUN/result.code"
else
  log "PASS markers absent; evidence captured"
  echo 0 > "$RUN/result.code"
fi
log "run dir $RUN"
