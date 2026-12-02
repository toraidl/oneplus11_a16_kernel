#!/system/bin/sh
# Run on the rooted OnePlus 8T OTG host. The 7f95dee9 target is the Find X3.
set -u
trap '' HUP
case "${1:-}" in
    e5ba) BASE=/data/local/tmp/fx3-e5ba; NAME=E5BA-fastrpc.img; MODE=fastrpc ;;
    e5bb) BASE=/data/local/tmp/fx3-e5bb; NAME=E5BB-brightness.img; MODE=brightness ;;
    *) echo "usage: $0 e5ba|e5bb" >&2; exit 2 ;;
esac

ADB=/data/adb/modules/adb-ndk/system/bin/adb
FB=/data/adb/modules/adb-ndk/system/bin/fastboot
export HOME=/data/local/tmp/fx3host
export LD_LIBRARY_PATH=/data/adb/modules/adb-ndk/system/lib64:/data/adb/modules/adb-ndk/system/lib
S=7f95dee9
IMG=$BASE/$NAME
RUN=$BASE/run-$(date -u +%Y%m%dT%H%M%SZ)-$$
mkdir "$RUN" || exit 2

log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*" | tee -a "$RUN/run.log"; }
die() { log "ABORT $*"; exit 2; }
mono() {
    read -r uptime _idle < /proc/uptime
    printf '%s\n' "${uptime%%.*}"
}
elapsed() { echo $(( $(mono) - T0 )); }
bounded() {
    local deadline=$1 limit=$2 left
    shift 2
    left=$(( deadline - $(mono) - 1 ))
    [ "$left" -gt 0 ] || return 124
    [ "$limit" -le "$left" ] || limit=$left
    timeout -k 1 "$limit" "$@"
}
identity() {
    local deadline=$1
    # shellcheck disable=SC2016
    bounded "$deadline" 3 "$ADB" -s "$S" shell '
        printf "model=%s\n" "$(getprop ro.product.model)"
        printf "device=%s\n" "$(getprop ro.product.device)"
        printf "slot=%s\n" "$(getprop ro.boot.slot_suffix)"
        printf "kernel=%s\n" "$(uname -r)"
        printf "version=%s\n" "$(uname -v)"
        printf "boot_completed=%s\n" "$(getprop sys.boot_completed)"
        printf "boot_id=%s\n" "$(cat /proc/sys/kernel/random/boot_id)"
    ' | tr -d '\r'
}
field() { sed -n "s/^$2=//p" "$1"; }
target_identity() {
    grep -qx 'model=PEDM00' "$1" && grep -qx 'device=OP4E5D' "$1"
}
stock_identity() {
    target_identity "$1" &&
    grep -Fqx 'kernel=4.19.325-perf+' "$1" &&
    grep -q '^version=#155[[:space:]]' "$1" &&
    grep -qx 'boot_completed=1' "$1"
}
slot_matches() {
    [ -z "$SLOT" ] || [ "$(field "$1" slot)" = "$SLOT" ]
}
fb_present() {
    bounded "$1" 3 "$FB" devices | awk -v serial="$S" '$1 == serial {print $1}' | grep -qx "$S"
}
capture_pstore() {
    timeout -k 1 8 "$ADB" -s "$S" exec-out su -c \
        'tar -C /sys/fs/pstore -cf - .' > "$RUN/pstore-$1.tar" 2> "$RUN/pstore-$1.err"
    rc=$?
    if [ "$rc" -eq 0 ] && [ -s "$RUN/pstore-$1.tar" ]; then
        sha256sum "$RUN/pstore-$1.tar" > "$RUN/pstore-$1.sha256"
    else
        log "pstore $1 capture rc=$rc"
    fi
}

[ -x "$ADB" ] && [ -x "$FB" ] || die "8T adb/fastboot missing"
[ -f "$IMG" ] && [ -f "$BASE/ALLOW_RUN" ] || die "candidate or ALLOW_RUN missing"
[ ! -e "$BASE/STOP_ALL_TESTS" ] || die "active STOP_ALL_TESTS"
[ -f "$HOME/.android/adbkey" ] || die "8T host adb key missing"
SHA=$(sha256sum "$IMG" | awk '{print $1}')
grep -Fqx "$SHA  $NAME" "$BASE/ALLOW_RUN" || die "ALLOW_RUN/image SHA mismatch"
ATTEMPT=$BASE/attempt-$SHA
[ ! -e "$ATTEMPT" ] || die "this image already has an attempt"
timeout -k 1 5 "$ADB" start-server >/dev/null || die "adb start-server failed"
identity "$(( $(mono) + 5 ))" > "$RUN/identity-pre.txt"
stock_identity "$RUN/identity-pre.txt" || die "stock #155 or target identity mismatch"
SLOT=$(field "$RUN/identity-pre.txt" slot)
PRE_ID=$(field "$RUN/identity-pre.txt" boot_id)
[ -n "$PRE_ID" ] || die "stock boot ID missing"
vbmeta=$(timeout -k 1 4 "$ADB" -s "$S" shell cat /proc/cmdline |
    tr -d '\r' | tr ' ' '\n' | sed -n 's/^androidboot\.vbmeta\.device_state=//p')
[ "$vbmeta" = unlocked ] || die "stock bootloader is not unlocked"
if [ "$MODE" = fastrpc ]; then
    timeout -k 1 6 "$ADB" -s "$S" shell su -c \
        "'test -s /vendor/firmware_mnt/image/adsp.mdt && ls -l /vendor/firmware_mnt/image/adsp*'" \
        > "$RUN/adsp-firmware-stock.txt" 2>&1 || die "cannot verify stock ADSP firmware"
else
    log "record the Find X3 panel and bezel before boot, continuing through the write window"
fi
capture_pstore pre
log "image=$SHA target=$S slot=${SLOT:-unreported} pre_boot_id=$PRE_ID"

timeout -k 1 8 "$ADB" -s "$S" reboot bootloader || die "adb reboot bootloader failed"
FB_END=$(( $(mono) + 40 ))
while ! fb_present "$FB_END"; do
    [ "$(mono)" -lt "$(( FB_END - 1 ))" ] || die "target fastboot unavailable"
    sleep 1
done
mkdir "$ATTEMPT" || die "this image already has an attempt"
printf '%s\n' "$RUN" > "$ATTEMPT/run.txt"
T0=$(mono)
CAP_END=$(( T0 + 120 ))
LIVE_END=$(( T0 + 35 ))
bounded "$CAP_END" 25 "$FB" -s "$S" boot "$IMG" > "$RUN/fastboot-boot.txt" 2>&1
log "fastboot boot rc=$? at T+$(elapsed)s"

LIVE=0
CAND_ID=
while [ "$(mono)" -lt "$(( LIVE_END - 1 ))" ]; do
    bounded "$LIVE_END" 3 "$ADB" -s "$S" shell \
        'uname -r; cat /proc/sys/kernel/random/boot_id' | tr -d '\r' > "$RUN/live-probe.txt"
    if grep -qx '5.15.197-o-g5f6c469e916c-dirty' "$RUN/live-probe.txt"; then
        CAND_ID=$(sed -n '2p' "$RUN/live-probe.txt")
        if [ -n "$CAND_ID" ] && [ "$CAND_ID" != "$PRE_ID" ]; then
            LIVE=1
            cp "$RUN/live-probe.txt" "$RUN/identity-candidate-early.txt"
            log "candidate ADB T+$(elapsed)s boot_id=$CAND_ID"
            break
        fi
    fi
    sleep 1
done

snapshot() {
    local e=$1 common query
    # The variables inside these command strings are for the target shell.
    # shellcheck disable=SC2016
    common='
        cat /proc/sys/kernel/random/boot_id /proc/uptime
        getprop sys.boot_completed
        cat /proc/cmdline
    '
    if [ "$MODE" = fastrpc ]; then
        # shellcheck disable=SC2016
        query='
        for p in /sys/bus/platform/devices/*ipcc* /sys/bus/platform/devices/*smp2p*adsp* \
                 /sys/bus/platform/devices/*qmp-aop* /sys/bus/platform/devices/*lpass*; do
            echo "$p driver=$(readlink "$p/driver" 2>/dev/null)"
        done
        cat /sys/kernel/debug/devices_deferred
        cat /proc/modules
        grep -iE "ipcc|smp2p|lpass|adsp" /proc/interrupts
        for r in /sys/class/remoteproc/remoteproc*; do
            [ -d "$r" ] || continue
            echo "$r $(cat "$r/name") $(cat "$r/firmware") $(cat "$r/state")"
        done
        for p in /sys/bus/rpmsg/devices/*; do
            [ -d "$p" ] || continue
            echo "$p name=$(cat "$p/name" 2>/dev/null) driver=$(readlink "$p/driver" 2>/dev/null)"
        done
        ls -l /dev/adsprpc* 2>&1
        '
    else
        # shellcheck disable=SC2016
        query='
        for f in brightness actual_brightness bl_power max_brightness; do
            echo "$f=$(cat "/sys/class/backlight/panel0-backlight/$f" 2>&1)"
        done
        cat /sys/class/drm/card0-DSI-1/status /sys/class/drm/card0-DSI-1/enabled
        '
    fi
    bounded "$CAP_END" 5 "$ADB" -s "$S" shell "$common$query" > "$RUN/snap-$e.txt" 2>&1
    if [ "$MODE" = brightness ]; then
        bounded "$CAP_END" 4 "$ADB" -s "$S" exec-out screencap -p \
            > "$RUN/screen-$e.png" 2> "$RUN/screen-$e.err"
    fi
}

if [ "$LIVE" -eq 1 ]; then
    bounded "$CAP_END" 5 "$ADB" -s "$S" exec-out dmesg \
        > "$RUN/dmesg-early.txt" 2> "$RUN/dmesg-early.err"
    {
        bounded "$CAP_END" 110 "$ADB" -s "$S" exec-out dmesg -w |
            grep -aiE 'FX3SEL E5B[AB]|pil|q6v5|smp2p|qcom_ipcc|qmp-aop|lpass|remoteproc|opened rpmsg|rpmsg probe|firmware|cold.*post|boot_ctl|dcs.*brightness|PANEL_DEAD|Kernel panic|Internal error: Oops'
    } > "$RUN/dmesg-follow.txt" 2> "$RUN/dmesg-follow.err" &
    STREAM=$!
    identity "$CAP_END" > "$RUN/identity-candidate.txt"
    snapshot early
    for point in 35 65 95; do
        while [ "$(elapsed)" -lt "$point" ]; do
            [ "$(mono)" -lt "$(( CAP_END - 1 ))" ] || break
            if grep -aqE 'Kernel panic - not syncing|Internal error: Oops' "$RUN/dmesg-follow.txt"; then
                break 2
            fi
            sleep 1
        done
        snapshot "$point"
    done
    if ! grep -aqE 'Kernel panic - not syncing|Internal error: Oops' "$RUN/dmesg-follow.txt"; then
        bounded "$CAP_END" 5 "$ADB" -s "$S" exec-out dmesg \
            > "$RUN/dmesg-final.txt" 2> "$RUN/dmesg-final.err"
        bounded "$CAP_END" 5 "$ADB" -s "$S" exec-out logcat -d -b all -t 1000 \
            > "$RUN/logcat-final.txt" 2> "$RUN/logcat-final.err"
    fi
else
    log "candidate missing by T+35s"
fi

# Recovery timing starts at dispatch completion, independent of capture work.
REBOOT_ACK=0
CHECK_END=$(( $(mono) + 6 ))
identity "$CHECK_END" > "$RUN/identity-before-reboot.txt"
SEEN_ID=$(field "$RUN/identity-before-reboot.txt" boot_id)
if [ -z "$CAND_ID" ] && [ -n "$SEEN_ID" ] && [ "$SEEN_ID" != "$PRE_ID" ] &&
    target_identity "$RUN/identity-before-reboot.txt" &&
    grep -Fqx 'kernel=5.15.197-o-g5f6c469e916c-dirty' "$RUN/identity-before-reboot.txt"; then
    CAND_ID=$SEEN_ID
    log "candidate ADB identified after capture window boot_id=$CAND_ID"
fi
if stock_identity "$RUN/identity-before-reboot.txt" &&
    slot_matches "$RUN/identity-before-reboot.txt" &&
    [ -n "$SEEN_ID" ] && [ "$SEEN_ID" != "$PRE_ID" ] && [ "$SEEN_ID" != "$CAND_ID" ]; then
    REBOOT_ACK=1
    log "stock already returned before dispatch"
elif grep -Fqx 'kernel=5.15.197-o-g5f6c469e916c-dirty' "$RUN/identity-before-reboot.txt" &&
    [ -n "$CAND_ID" ] && [ "$SEEN_ID" = "$CAND_ID" ]; then
    timeout -k 1 5 "$ADB" -s "$S" reboot > "$RUN/reboot.txt" 2>&1 && REBOOT_ACK=1
elif fb_present "$CHECK_END"; then
    timeout -k 1 10 "$FB" -s "$S" reboot > "$RUN/reboot.txt" 2>&1 && REBOOT_ACK=1
fi
REC_END=$(( $(mono) + 60 ))
log "recovery start T+$(elapsed)s reboot_ack=$REBOOT_ACK stock_window=60s"
[ "$REBOOT_ACK" -eq 1 ] || log "reboot not acknowledged, operator force-reset if target remains unresponsive"

STOCK=0
while [ "$(mono)" -lt "$(( REC_END - 1 ))" ]; do
    identity "$REC_END" > "$RUN/identity-post-last.txt"
    POST_ID=$(field "$RUN/identity-post-last.txt" boot_id)
    if stock_identity "$RUN/identity-post-last.txt" &&
        slot_matches "$RUN/identity-post-last.txt" &&
        [ -n "$POST_ID" ] && [ "$POST_ID" != "$PRE_ID" ] && [ "$POST_ID" != "$CAND_ID" ]; then
        STOCK=1
        cp "$RUN/identity-post-last.txt" "$RUN/identity-post.txt"
        log "stock #155 returned slot=${SLOT:-unreported} boot_id=$POST_ID"
        break
    fi
    sleep 1
done
[ "$STOCK" -eq 0 ] || capture_pstore post
FAULT=0
if [ "$LIVE" -eq 1 ]; then
    wait "$STREAM" 2>/dev/null || true
    grep -aqE 'Kernel panic - not syncing|Internal error: Oops' \
        "$RUN"/dmesg-*.txt && FAULT=1
fi
RESULT=6
[ "$LIVE" -eq 1 ] && [ "$STOCK" -eq 1 ] && [ "$FAULT" -eq 0 ] && RESULT=0
printf '%s\n' "$RESULT" > "$RUN/result.code"
log "harness live=$LIVE stock=$STOCK fault=$FAULT evidence=$RUN"
exit "$RESULT"
