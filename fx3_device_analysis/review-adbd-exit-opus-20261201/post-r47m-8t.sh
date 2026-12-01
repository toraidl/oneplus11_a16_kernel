#!/system/bin/sh
# r46 post capture, executed ON the OnePlus 8T after the Find X3 is back on
# stock 4.19. Reads only the reserve5 tail region; restores SELinux.
set -u

BASE=/data/local/tmp/fx3-r47m
RUN=${1:-$(ls -dt "$BASE"/run-* 2>/dev/null | head -1)}
[ -n "${RUN:-}" ] && [ -d "$RUN" ] || { echo "no run dir under $BASE" >&2; exit 2; }
export HOME=/data/local/tmp/fx3host

log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*" | tee -a "$RUN/post.log"; }
die() { log "ABORT: $*"; exit 2; }

ADB=${ADB:-$(find /data/adb/modules/adb-ndk -type f -name adb 2>/dev/null | head -n 1)}
[ -x "$ADB" ] || die "adb binary not found"
export LD_LIBRARY_PATH=/data/adb/modules/adb-ndk/system/lib64:/data/adb/modules/adb-ndk/system/lib:${LD_LIBRARY_PATH:-}

S=$($ADB devices -l | sed -n '2,$p' | while read -r s rest; do case "$rest" in *usb:*) echo "$s"; break;; esac; done)
[ -n "$S" ] || die "no Find X3 on the 8T USB host port"
KERNEL=$($ADB -s "$S" shell uname -r | tr -d '\r')
log "findx3 serial=$S kernel=$KERNEL"
[ "${KERNEL#4.19}" != "$KERNEL" ] || die "Find X3 is not stock 4.19: $KERNEL"

ENFORCE=$($ADB -s "$S" shell su -c 'getenforce' | tr -d '\r')
log "findx3 selinux=$ENFORCE"
RESTORE=0
if [ "$ENFORCE" = "Enforcing" ]; then
    $ADB -s "$S" shell su -c 'setenforce 0' || die "setenforce 0 failed"
    RESTORE=1
fi
BLK=$($ADB -s "$S" shell su -c 'readlink -f /dev/block/by-name/oplusreserve5 2>/dev/null' | tr -d '\r')
[ -n "$BLK" ] || BLK=/dev/block/sdf17
SIZE=$($ADB -s "$S" shell su -c "blockdev --getsize64 $BLK" | tr -d '\r')
[ "$SIZE" = 67108864 ] || die "unexpected reserve5 size: $SIZE"
MARK_SKIP=$((SIZE / 4096 - 1))
TAIL_SKIP=$((SIZE / 4096 - 512))

$ADB -s "$S" shell 'getprop sys.boot_completed; uname -r; cat /proc/sys/kernel/random/boot_id' > "$RUN/identity-post.txt" 2>&1
$ADB -s "$S" exec-out su -c "dd if=$BLK bs=4096 skip=$MARK_SKIP count=1 2>/dev/null" > "$RUN/marker-page.bin"
$ADB -s "$S" exec-out su -c "cat $BLK" > "$RUN/oplusreserve5-post.img"
[ -s "$RUN/oplusreserve5-post.img" ] || die "empty post image"
dd if="$RUN/oplusreserve5-post.img" of="$RUN/tail-post.bin" bs=4096 skip=$TAIL_SKIP count=512 2>/dev/null
sha256sum "$RUN/oplusreserve5-post.img" "$RUN/tail-post.bin" "$RUN/marker-page.bin" > "$RUN/post.sha256"
strings "$RUN/tail-post.bin" 2>/dev/null | grep -E 'FX3ADB|FX3COL' > "$RUN/fx3-events.txt"
log "post $(cat "$RUN/post.sha256" | tr '\n' ' ')"
log "events $(wc -l < "$RUN/fx3-events.txt")"
log "collector_done $(grep -c 'FX3COL collector_done' "$RUN/fx3-events.txt" 2>/dev/null)"

if [ "$RESTORE" = 1 ]; then
    $ADB -s "$S" shell su -c 'setenforce 1' 2>/dev/null || log "WARN: setenforce 1 restore failed"
    log "findx3 selinux restored"
fi
log "POST_DONE"
