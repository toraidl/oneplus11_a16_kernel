#!/system/bin/sh
# r45 single run, executed ON the OnePlus 8T (OTG host) as root.
# The adb-ndk Magisk module must NOT be enabled; only its binaries are executed.
# The Find X3 is the USB device on the 8T host port. One run only; no flash.
#
# Prerequisites on the 8T:
#   $BASE/ALLOW_RUN        pushed by the workstation only after STOP was archived
#   $BASE/r45.img          the r45 image (SHA256 checked below)
#   $HOME/.android/adbkey  the host private key matching the image's pre-authorized pubkey
# The workstation runs this via WiFi adb:
#   adb -s <8t-ip>:5555 shell su -c 'sh /data/local/tmp/fx3-r45/run.sh'
set -u

BASE=/data/local/tmp/fx3-r45
RUN=$BASE/run-$(date -u +%Y%m%dT%H%M%SZ)
IMG=$BASE/r45.img
IMG_SHA=${IMG_SHA:-d30425f9ea8a89edc65924248482607c7eda52a1115edb1198e4b7a6b6c1ff15}
export HOME=/data/local/tmp/fx3host
mkdir -p "$RUN" "$HOME/.android"

log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*" | tee -a "$RUN/run.log"; }
die() { log "ABORT: $*"; exit 2; }

# Locate the module binaries without enabling the module.
ADB=${ADB:-$(find /data/adb/modules/adb-ndk -type f -name adb 2>/dev/null | head -n 1)}
FB=${FB:-$(find /data/adb/modules/adb-ndk -type f -name fastboot 2>/dev/null | head -n 1)}
[ -x "$ADB" ] || die "adb binary not found under /data/adb/modules/adb-ndk"
[ -x "$FB" ] || die "fastboot binary not found under /data/adb/modules/adb-ndk"
export LD_LIBRARY_PATH=/data/adb/modules/adb-ndk/system/lib64:/data/adb/modules/adb-ndk/system/lib:${LD_LIBRARY_PATH:-}
log "adb=$ADB fastboot=$FB"

[ -f "$BASE/ALLOW_RUN" ] || die "ALLOW_RUN missing: workstation must archive STOP and push it first"
[ -f "$IMG" ] || die "image missing: $IMG"
GOT=$(sha256sum "$IMG" | cut -d' ' -f1)
[ "$GOT" = "$IMG_SHA" ] || die "image sha mismatch: $GOT"
[ -f "$HOME/.android/adbkey" ] || die "host key missing: $HOME/.android/adbkey"
[ -f "$HOME/.android/adbkey.pub" ] || die "host public key missing: $HOME/.android/adbkey.pub"
[ -f "$BASE/host-public-key.sha256" ] || die "image host-public-key.sha256 missing on the 8T"
KEY_SHA=$(cut -d' ' -f1 "$HOME/.android/adbkey.pub" | base64 -d 2>/dev/null | sha256sum | cut -d' ' -f1)
[ "$KEY_SHA" = "$(cat "$BASE/host-public-key.sha256")" ] || die "8T host key does not match the r45 image ($KEY_SHA)"
log "host key sha=$KEY_SHA (matches image)"

$ADB kill-server >/dev/null 2>&1
$ADB start-server >/dev/null 2>&1 || die "adb start-server failed (SELinux? run as root)"
log "host key pub: $(cut -c1-40 "$HOME/.android/adbkey.pub" 2>/dev/null)..."

# The Find X3 is the only USB device on the 8T host port.
# Prefer the USB transport; an emulator entry can share the list.
S=$($ADB devices -l | sed -n '2,$p' | while read -r s rest; do case "$rest" in *usb:*) echo "$s"; break;; esac; done)
[ -n "$S" ] || S=$($ADB devices | sed -n '2,$p' | while read -r s st; do [ "$st" = device ] && { echo "$s"; break; }; done)
[ -n "$S" ] || die "no authorized Find X3 on the 8T USB host port (check OTG and stock adb authorization)"
log "findx3 serial=$S"

KERNEL=$($ADB -s "$S" shell uname -r | tr -d '\r')
BOOTSTATE=$($ADB -s "$S" shell getprop ro.boot.verifiedbootstate | tr -d '\r')
FP=$($ADB -s "$S" shell getprop ro.build.fingerprint | tr -d '\r')
printf 'serial=%s\nkernel=%s\nverifiedbootstate=%s\nfingerprint=%s\n' "$S" "$KERNEL" "$BOOTSTATE" "$FP" | tee "$RUN/identity-pre.txt"
[ "${KERNEL#4.19}" != "$KERNEL" ] || die "Find X3 is not stock 4.19: $KERNEL"
case "$BOOTSTATE" in orange|green) : ;; *) die "Find X3 verifiedbootstate unexpected: $BOOTSTATE" ;; esac

ENFORCE=$($ADB -s "$S" shell su -c 'getenforce' | tr -d '\r')
log "findx3 selinux=$ENFORCE"
STOCK_SELINUX=0
if [ "$ENFORCE" = "Enforcing" ]; then
    $ADB -s "$S" shell su -c 'setenforce 0' || die "setenforce 0 failed"
    STOCK_SELINUX=1
    log "findx3 selinux set permissive for reserve5 (will restore)"
fi
BLK=$($ADB -s "$S" shell su -c 'readlink -f /dev/block/by-name/oplusreserve5 2>/dev/null' | tr -d '\r')
[ -n "$BLK" ] || BLK=/dev/block/sdf17
SIZE=$($ADB -s "$S" shell su -c "blockdev --getsize64 $BLK" | tr -d '\r')
case "$SIZE" in ''|*[!0-9]*) die "cannot read reserve5 size via $BLK (Find X3 su/host key?)";; esac
[ "$SIZE" -ge 67108864 ] || die "reserve5 too small: $SIZE"
TAIL_MB=$((SIZE / 1048576 - 2))
MARK_SKIP=$((SIZE / 4096 - 1))
TAIL_SKIP=$((SIZE / 4096 - 512))
log "reserve5=$BLK size=$SIZE tail_mb=$TAIL_MB"

$ADB -s "$S" shell su -c "dd if=/dev/zero of=$BLK bs=1048576 seek=$TAIL_MB count=2 conv=notrunc 2>/dev/null" || die "tail clear failed"
$ADB -s "$S" exec-out su -c "cat $BLK" > "$RUN/oplusreserve5-pre.img" || die "pre-image failed"
[ -s "$RUN/oplusreserve5-pre.img" ] || die "empty pre-image"
sha256sum "$RUN/oplusreserve5-pre.img" > "$RUN/pre.sha256"
log "pre $(cat "$RUN/pre.sha256")"

$ADB -s "$S" reboot bootloader || die "reboot bootloader failed"
FS=""
for _ in $(seq 1 40); do
    FS=$($FB devices 2>/dev/null | sed -n '1p' | cut -d' ' -f1)
    [ -n "$FS" ] && break
    sleep 1
done
[ -n "$FS" ] || die "Find X3 not in fastboot on the 8T host port"
# getvar can block on this 8T fastboot build; bound it and never gate the boot on it.
UNLOCKED=$(timeout 15 "$FB" -s "$FS" getvar unlocked 2>&1 | tr -d '\r' | sed -n 's/.*unlocked: //p')
log "fastboot serial=$FS unlocked=${UNLOCKED:-unknown}"
$FB -s "$FS" boot "$IMG" 2>&1 | tee "$RUN/fastboot-boot.txt" || die "fastboot boot failed"

LIVE=0; UNAUTH=0; STOCK=0
for _ in $(seq 1 260); do
    STATE=$($ADB devices | while read -r s st; do [ "$s" = "$S" ] && echo "$st"; done)
    if [ "$STATE" = "unauthorized" ]; then UNAUTH=1; break; fi
    if [ "$STATE" = "device" ]; then
        R=$($ADB -s "$S" shell uname -r 2>/dev/null | tr -d '\r')
        log "adb device uname=$R"
        case "$R" in 5.15*) LIVE=1 ;; 4.19*) STOCK=1 ;; *) LIVE=1 ;; esac
        break
    fi
    sleep 1
done

if [ "$LIVE" = 1 ]; then
    log "5.15 ADB is up; capturing proof"
    $ADB devices -l | tee "$RUN/adb-devices-live.txt"
    $ADB -s "$S" shell 'id; uname -a; getprop ro.serialno; getprop ro.build.version.release; getprop sys.boot_completed; getprop init.svc.adbd; getprop sys.usb.config' | tee "$RUN/live-identity.txt"
    $ADB -s "$S" shell 'cat /proc/cmdline 2>/dev/null | tr " " "\n" | grep fx3' | tee "$RUN/live-cmdline.txt"
    # Read-only UID 2000 triage (Sol); only if the reviewed r45 addendum allows it.
    if [ -f "$BASE/triage.sh" ]; then
        $ADB -s "$S" shell -T 'timeout -k 2 45 sh -s' < "$BASE/triage.sh" > "$RUN/triage.txt" 2>&1
        log "triage.txt $(wc -l < "$RUN/triage.txt") lines"
    fi
elif [ "$UNAUTH" = 1 ]; then
    log "5.15 transport unauthorized; key mismatch"
    $ADB devices -l | tee "$RUN/adb-devices-unauth.txt"
else
    log "no transport within 260 s"
fi

if [ "$STOCK" = 0 ]; then
    for _ in $(seq 1 360); do
        STATE=$($ADB devices | while read -r s st; do [ "$s" = "$S" ] && echo "$st"; done)
        if [ "$STATE" = "device" ]; then
            R=$($ADB -s "$S" shell uname -r 2>/dev/null | tr -d '\r')
            if [ "${R#4.19}" != "$R" ]; then STOCK=1; break; fi
        fi
        sleep 1
    done
fi
[ "$STOCK" = 1 ] || die "no stock fallback; post capture skipped"

$ADB -s "$S" shell 'getprop sys.boot_completed; uname -r; cat /proc/sys/kernel/random/boot_id' > "$RUN/identity-post.txt"
$ADB -s "$S" exec-out su -c "dd if=$BLK bs=4096 skip=$MARK_SKIP count=1 2>/dev/null" > "$RUN/marker-page.bin"
$ADB -s "$S" exec-out su -c "cat $BLK" > "$RUN/oplusreserve5-post.img"
dd if="$RUN/oplusreserve5-post.img" of="$RUN/tail-post.bin" bs=4096 skip=$TAIL_SKIP count=512
sha256sum "$RUN/oplusreserve5-post.img" "$RUN/tail-post.bin" "$RUN/marker-page.bin" > "$RUN/post.sha256"
strings "$RUN/tail-post.bin" 2>/dev/null | grep -E 'FX3ADB|EARLY_ADB' > "$RUN/fx3adb.txt"
log "FX3ADB lines: $(wc -l < "$RUN/fx3adb.txt")"

if [ "${STOCK_SELINUX:-0}" = 1 ]; then
    $ADB -s "$S" shell su -c 'setenforce 1' 2>/dev/null || log "WARN: setenforce 1 restore failed"
    log "findx3 selinux restored"
fi
if [ "$LIVE" = 1 ]; then log "RESULT: authenticated 5.15 ADB observed"; else log "RESULT: no authenticated 5.15 ADB"; fi
log "DONE run=$RUN"
rm -f "$BASE/ALLOW_RUN"
exit 0
