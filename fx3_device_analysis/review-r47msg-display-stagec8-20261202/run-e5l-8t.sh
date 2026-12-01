#!/system/bin/sh
# E5l primary-only display single run, executed ON the OnePlus 8T (OTG host) as root.
# The adb-ndk Magisk module must NOT be enabled; only its binaries are executed.
# The Find X3 is the USB device on the 8T host port. One boot only; no flash.
set -u

BASE=/data/local/tmp/fx3-r47m-sg
RUN=$BASE/run-e5l-$(date -u +%Y%m%dT%H%M%SZ)
IMG=$BASE/e5l-display.img
IMG_SHA=${IMG_SHA:-12d59d98ba47e2fe356097ec1845418fda86691613e42d001236c1f764a9be96}
export HOME=/data/local/tmp/fx3host
mkdir -p "$RUN" "$HOME/.android"

log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*" | tee -a "$RUN/run.log"; }
die() { log "ABORT: $*"; exit 2; }

ADB=${ADB:-$(find /data/adb/modules/adb-ndk -type f -name adb 2>/dev/null | head -n 1)}
FB=${FB:-$(find /data/adb/modules/adb-ndk -type f -name fastboot 2>/dev/null | head -n 1)}
[ -x "$ADB" ] || die "adb binary not found under /data/adb/modules/adb-ndk"
[ -x "$FB" ] || die "fastboot binary not found under /data/adb/modules/adb-ndk"
export LD_LIBRARY_PATH=/data/adb/modules/adb-ndk/system/lib64:/data/adb/modules/adb-ndk/system/lib:${LD_LIBRARY_PATH:-}
log "adb=$ADB fastboot=$FB"

[ -f "$BASE/ALLOW_RUN" ] || die "ALLOW_RUN missing: workstation must archive STOP and push it first"
[ -f "$IMG" ] || die "image missing: $IMG"
GOT=$(sha256sum "$IMG" | awk '{print $1}')
[ "$GOT" = "$IMG_SHA" ] || die "image sha mismatch: $GOT"
[ -f "$HOME/.android/adbkey" ] || die "host key missing: $HOME/.android/adbkey"
[ -f "$HOME/.android/adbkey.pub" ] || die "host public key missing: $HOME/.android/adbkey.pub"
[ -f "$BASE/host-public-key.sha256" ] || die "image host-public-key.sha256 missing on the 8T"
KEY_SHA=$(awk '{print $1}' "$HOME/.android/adbkey.pub" | base64 -d 2>/dev/null | sha256sum | awk '{print $1}')
[ "$KEY_SHA" = "$(cat "$BASE/host-public-key.sha256")" ] || die "8T host key does not match the r46 image ($KEY_SHA)"
log "host key sha=$KEY_SHA (matches image)"

$ADB kill-server >/dev/null 2>&1
$ADB start-server >/dev/null 2>&1 || die "adb start-server failed (SELinux? run as root)"
log "host key pub: $(cut -c1-40 "$HOME/.android/adbkey.pub" 2>/dev/null)..."

S=$($ADB devices -l | awk 'NR>1 && /usb:/ {print $1; exit}')
[ -n "$S" ] || die "no Find X3 USB device on the 8T host port (OTG down?)"
MODEL=$($ADB -s "$S" shell getprop ro.product.model 2>/dev/null | tr -d '\r')
DEVICE=$($ADB -s "$S" shell getprop ro.product.device 2>/dev/null | tr -d '\r')
[ "$MODEL" = PEDM00 ] && [ "$DEVICE" = OP4E5D ] || die "unexpected USB device $S model=$MODEL device=$DEVICE (not the Find X3)"
log "findx3 serial=$S"

KERNEL=$($ADB -s "$S" shell uname -r | tr -d '\r')
BOOTSTATE=$($ADB -s "$S" shell getprop ro.boot.verifiedbootstate | tr -d '\r')
FP=$($ADB -s "$S" shell getprop ro.build.fingerprint | tr -d '\r')
printf 'serial=%s\nkernel=%s\nverifiedbootstate=%s\nfingerprint=%s\n' "$S" "$KERNEL" "$BOOTSTATE" "$FP" | tee "$RUN/identity-pre.txt"
[ "${KERNEL#4.19}" != "$KERNEL" ] || die "Find X3 is not stock 4.19: $KERNEL"
case "$BOOTSTATE" in orange|green) : ;; *) die "Find X3 verifiedbootstate unexpected: $BOOTSTATE" ;; esac

ENFORCE=$($ADB -s "$S" shell su -c 'getenforce' | tr -d '\r')
log "findx3 selinux=$ENFORCE"
if [ "$ENFORCE" = "Enforcing" ]; then
    $ADB -s "$S" shell su -c 'setenforce 0' || die "setenforce 0 failed"
    log "findx3 selinux set permissive for reserve5 (post script restores)"
fi
BLK=$($ADB -s "$S" shell su -c 'readlink -f /dev/block/by-name/oplusreserve5 2>/dev/null' | tr -d '\r')
[ -n "$BLK" ] || BLK=/dev/block/sdf17
SIZE=$($ADB -s "$S" shell su -c "blockdev --getsize64 $BLK" | tr -d '\r')
case "$SIZE" in ''|*[!0-9]*) die "cannot read reserve5 size via $BLK";; esac
[ "$SIZE" -ge 67108864 ] || die "reserve5 too small: $SIZE"
TAIL_MB=$((SIZE / 1048576 - 2))
log "reserve5=$BLK size=$SIZE tail_mb=$TAIL_MB"

$ADB -s "$S" shell su -c "dd if=/dev/zero of=$BLK bs=1048576 seek=$TAIL_MB count=2 conv=notrunc 2>/dev/null" || die "tail clear failed"
$ADB -s "$S" exec-out su -c "cat $BLK" > "$RUN/oplusreserve5-pre.img" || die "pre-image failed"
[ -s "$RUN/oplusreserve5-pre.img" ] || die "empty pre-image"
sha256sum "$RUN/oplusreserve5-pre.img" > "$RUN/pre.sha256"
log "pre $(cat "$RUN/pre.sha256")"

$ADB -s "$S" reboot bootloader || die "reboot bootloader failed"
FS=""
for _ in $(seq 1 40); do
    FS=$($FB devices 2>/dev/null | sed -n '1p' | awk '{print $1}')
    [ -n "$FS" ] && break
    sleep 1
done
[ -n "$FS" ] || die "Find X3 not in fastboot on the 8T host port"
# Do not probe getvar on this 8T fastboot: a timed-out getvar leaves the
# client wedged and the following boot waits forever. Boot directly with a
# short first attempt and one fast retry after resetting the client.
log "fastboot serial=$FS (getvar skipped)"
boot_once() {
    : > "$RUN/fastboot-boot.txt"
    timeout 20 "$FB" -s "$FS" boot "$IMG" 2>&1 | tee -a "$RUN/fastboot-boot.txt"
    grep -q 'Finished' "$RUN/fastboot-boot.txt"
}
pkill -9 fastboot.bin 2>/dev/null
sleep 1
if ! boot_once; then
    log "fastboot boot attempt 1 did not finish in 20 s; resetting client"
    pkill -9 fastboot.bin 2>/dev/null
    sleep 2
    FS=$($FB devices 2>/dev/null | sed -n '1p' | awk '{print $1}')
    [ -n "$FS" ] || die "Find X3 left fastboot after attempt 1"
    boot_once || die "fastboot boot failed after retry"
fi

LIVE=0
for _ in $(seq 1 120); do
    STATE=$($ADB devices | while read -r s st; do [ "$s" = "$S" ] && echo "$st"; done)
    if [ "$STATE" = "device" ]; then
        R=$($ADB -s "$S" shell uname -r 2>/dev/null | tr -d '\r')
        case "$R" in 5.15*) LIVE=1 ;; 4.19*) LIVE=0 ;; *) LIVE=1 ;; esac
        break
    fi
    sleep 1
done
if [ "$LIVE" != 1 ]; then
    log "no 5.15 ADB within 120 s"
    exit 3
fi
log "5.15 ADB is up"
# E5l: no null-display property; the composer must meet the real msm_drm.
$ADB -s "$S" shell 'getprop vendor.display.enable_null_display; getprop sys.boot_completed; ls -l /dev/dri /dev/kgsl-3d0 /dev/ion 2>&1; cat /proc/cmdline' | tee "$RUN/e5l-early.txt"
$ADB -s "$S" shell 'cat /sys/module/msm_drm/parameters/dsi_display0 2>&1; cat /sys/kernel/debug/devices_deferred 2>&1 | head -30' | tee "$RUN/e5l-display-params.txt"
$ADB -s "$S" shell 'dmesg | grep -iE "msm_drm|dispcc|dsi|sde|panel|drm" | grep -v avc: | head -120' | tee "$RUN/e5l-dmesg-display.txt"
$ADB devices -l > "$RUN/live-devices.txt"
$ADB -s "$S" shell 'id; uname -a; cat /proc/sys/kernel/random/boot_id; getprop sys.boot_completed; getprop init.svc.adbd; getprop sys.usb.ffs.ready; getprop sys.usb.config' > "$RUN/live-identity.txt" 2>&1
$ADB -s "$S" shell 'dmesg' > "$RUN/live-dmesg.txt" 2>&1
log "live-dmesg $(wc -l < "$RUN/live-dmesg.txt") lines"

# The collector samples at 6/13/25 s and prints collector_done.
DONE=0
for _ in $(seq 1 30); do
    if $ADB -s "$S" shell 'dmesg' 2>/dev/null | grep -q 'FX3COL collector_done'; then
        DONE=1
        break
    fi
    sleep 2
done
$ADB -s "$S" shell 'dmesg' > "$RUN/live-dmesg-final.txt" 2>&1
log "collector_done=$DONE"
log "LIVE_DONE serial=$S; reboot the Find X3 to stock for post capture"
