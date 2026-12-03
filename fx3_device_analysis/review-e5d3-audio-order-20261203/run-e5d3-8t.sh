#!/system/bin/sh
# Run on the rooted OnePlus 8T OTG host. The 7f95dee9 target is the Find X3.
# Recovery and its helpers are called indirectly from the EXIT trap.
# shellcheck disable=SC2329
set -u
trap '' HUP
BASE=/data/local/tmp/fx3-e5d3
NAME=E5D3-kona-audio-order.img
MODE=fastrpc
WATCHDOG_S=130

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
    local rc
    timeout -k 1 8 "$ADB" -s "$S" exec-out su -c \
        'tar -C /sys/fs/pstore -cf - .' > "$RUN/pstore-$1.tar" 2> "$RUN/pstore-$1.err"
    rc=$?
    if [ "$rc" -eq 0 ] && [ -s "$RUN/pstore-$1.tar" ]; then
        sha256sum "$RUN/pstore-$1.tar" > "$RUN/pstore-$1.sha256"
    else
        log "pstore $1 capture rc=$rc"
    fi
}

RECOVER=0
LIVE=0
CAND_ID=
STOCK=0
WATCHDOG_GRACE_END=0

recover_stock() {
    local REBOOT_ACK CHECK_END SEEN_ID REC_END POST_ID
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
    if [ "$REBOOT_ACK" -eq 0 ] && [ "$WATCHDOG_GRACE_END" -gt "$REC_END" ]; then
        REC_END=$WATCHDOG_GRACE_END
        log "normal reboot not acknowledged; waiting for watchdog and stock until T+$(( REC_END - T0 ))s"
    fi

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
    if [ "$STOCK" -eq 1 ]; then
        capture_pstore post
    else
        log "stock not verified; operator force-reset if target remains unresponsive"
    fi
}

finish() {
    local entry_rc=$1 result=$1 fault=0 evidence
    trap - EXIT
    trap '' INT TERM
    if [ "$RECOVER" -eq 1 ]; then
        recover_stock
        if [ "$LIVE" -eq 1 ]; then
            for evidence in "$RUN/dmesg-follow.txt" "$RUN"/audio-*/dmesg.txt; do
                [ -f "$evidence" ] || continue
                if grep -aqE 'Kernel panic - not syncing|Internal error: Oops' "$evidence"; then
                    fault=1
                    break
                fi
            done
        fi
        if [ "$entry_rc" -eq 0 ]; then
            result=6
            [ "$LIVE" -eq 1 ] && [ "$STOCK" -eq 1 ] && [ "$fault" -eq 0 ] && result=0
        fi
    fi
    printf '%s\n' "$result" > "$RUN/result.code"
    log "harness live=$LIVE stock=$STOCK fault=$fault result=$result evidence=$RUN"
    exit "$result"
}
trap 'finish "$?"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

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

mkdir "$ATTEMPT" || die "this image already has an attempt"
printf '%s\n' "$RUN" > "$ATTEMPT/run.txt" || die "cannot record attempt"
T0=$(mono)
RECOVER=1
timeout -k 1 8 "$ADB" -s "$S" reboot bootloader || die "adb reboot bootloader failed"
FB_END=$(( $(mono) + 40 ))
while ! fb_present "$FB_END"; do
    [ "$(mono)" -lt "$(( FB_END - 1 ))" ] || die "target fastboot unavailable"
    sleep 1
done
T0=$(mono)
CAP_END=$(( T0 + 126 ))
LIVE_END=$(( T0 + 35 ))
DEVICE_T0=$T0
# Start alongside fastboot so a slow command cannot consume the early samples.
capture_diag() {
    local label=$1 rc
    bounded "$CAP_END" 2 "$ADB" -s "$S" exec-out cat /dev/fx3-e5bq-diag.txt \
        > "$RUN/diag-$label.txt" 2> "$RUN/diag-$label.err"
    rc=$?
    printf 'host_elapsed=%s\nrc=%s\n' "$(elapsed)" "$rc" > "$RUN/diag-$label.status"
}
early_capture() {
    local point
    for point in 10 18 24 26 28 30 32 34 36 38 40 42 44 46 50 54 58; do
        while [ "$(elapsed)" -lt "$point" ]; do
            sleep 1
        done
        capture_diag "$point"
    done
}
early_capture &
EARLY_PID=$!
WATCHDOG_GRACE_END=$(( LIVE_END + WATCHDOG_S + 60 ))
bounded "$CAP_END" 25 "$FB" -s "$S" boot "$IMG" > "$RUN/fastboot-boot.txt" 2>&1
log "fastboot boot rc=$? at T+$(elapsed)s"

while [ "$(mono)" -lt "$(( LIVE_END - 1 ))" ]; do
    bounded "$LIVE_END" 3 "$ADB" -s "$S" shell \
        'uname -r; cat /proc/sys/kernel/random/boot_id /proc/uptime' | tr -d '\r' > "$RUN/live-probe.txt"
    if grep -qx '5.15.197-o-g5f6c469e916c-dirty' "$RUN/live-probe.txt"; then
        CAND_ID=$(sed -n '2p' "$RUN/live-probe.txt")
        if [ -n "$CAND_ID" ] && [ "$CAND_ID" != "$PRE_ID" ]; then
            LIVE=1
            cp "$RUN/live-probe.txt" "$RUN/identity-candidate-early.txt"
            uptime_s=$(sed -n '3s/\..*//p' "$RUN/live-probe.txt")
            case "$uptime_s" in
                ''|*[!0-9]*) log "candidate uptime unavailable; daemon snapshots use host T0" ;;
                *) DEVICE_T0=$(( $(mono) - uptime_s ))
                   WATCHDOG_GRACE_END=$(( DEVICE_T0 + WATCHDOG_S + 3 + 60 )) ;;
            esac
            log "candidate ADB T+$(elapsed)s boot_id=$CAND_ID"
            break
        fi
    fi
    sleep 1
done

# Candidate audio and GLINK snapshots.
audio_command() {
    local label=$1 limit=$2 rc
    shift 2
    bounded "$AUDIO_END" "$limit" "$ADB" -s "$S" "$@" \
        > "$SAMPLE/$label" 2> "$SAMPLE/$label.err"
    rc=$?
    printf 'host_elapsed=%s\nrc=%s\n' "$(elapsed)" "$rc" > "$SAMPLE/$label.status"
}

capture_alsa() {
    # shellcheck disable=SC2016
    audio_command alsa.txt 5 shell '
        printf "boot_id="; cat /proc/sys/kernel/random/boot_id
        ls -l /dev/snd /sys/class/sound
        for p in /proc/asound/cards /proc/asound/pcm /proc/asound/devices; do
            printf "\n=== %s ===\n" "$p"; cat "$p"; printf "rc=%s\n" "$?"
        done
        test -c /dev/snd/controlC0
        printf "controlC0_char_rc=%s\n" "$?"
    '
    # tinymix without control arguments enumerates the existing mixer.
    audio_command mixer.txt 4 shell 'command -v tinymix && tinymix -D 0'
    audio_command mixer-root.txt 4 shell su -c 'tinymix -D 0'
}

capture_transport() {
    # shellcheck disable=SC2016
    audio_command transport.txt 5 shell '
        printf "boot_id="; cat /proc/sys/kernel/random/boot_id
        printf "\n=== /sys/class/remoteproc/remoteproc0/state ===\n"
        cat /sys/class/remoteproc/remoteproc0/state
        printf "\n=== remoteproc names and states ===\n"
        for r in /sys/class/remoteproc/remoteproc*; do
            [ -d "$r" ] || continue
            echo "$r $(cat "$r/name") $(cat "$r/state")"
        done
        for bus in rpmsg aprbus; do
            dir=/sys/bus/$bus/devices
            printf "\n=== %s ===\n" "$dir"
            if [ ! -d "$dir" ]; then
                printf "missing\n"
                continue
            fi
            ls -l "$dir/"
            for p in "$dir"/*; do
                [ -d "$p" ] || continue
                printf "%s name=%s driver=%s\n" "$p" "$(cat "$p/name" 2>/dev/null)" "$(readlink "$p/driver")"
            done
        done
        printf "\n=== GLINK platform and edge devices ===\n"
        for p in /sys/bus/platform/devices/*glink* /sys/bus/platform/devices/*adsp* \
                 /sys/bus/platform/devices/*lpass* /sys/bus/platform/devices/*edge* \
                 /sys/bus/platform/devices/*glink*/*:* \
                 /sys/bus/platform/devices/*lpass*/*glink*; do
            [ -d "$p" ] || continue
            printf "%s path=%s of_node=%s driver=%s\n" "$p" \
                "$(readlink -f "$p")" "$(readlink "$p/of_node")" "$(readlink "$p/driver")"
        done
        printf "\n=== GLINK / IPCC interrupts ===\n"
        grep -iE "glink|adsp|lpass|ipcc" /proc/interrupts || :
        printf "\n=== modules ===\n"; cat /proc/modules
        printf "\n=== DSP processes ===\n"
        ps -A | grep -iE "adsprpcd|pd-mapper|pd_mapper|audio|soundtrigger|system_server"
        for svc in vendor.adsprpcd vendor.adsprpcd_audiopd adsprpcd_audiopd vendor.pd_mapper; do
            printf "%s state=%s init_pid=%s\n" "$svc" "$(getprop "init.svc.$svc")" \
                "$(getprop "init.svc_debug_pid.$svc")"
        done
        ls -l /dev/adsprpc* 2>&1 || :
    '
    audio_command deferred-root.txt 3 shell su -c 'cat /sys/kernel/debug/devices_deferred'
    audio_command adsp-start.txt 3 exec-out cat /dev/fx3-e5bq-diag.txt
}

capture_hal() {
    audio_command lshal.txt 5 exec-out lshal
    grep -aiE 'soundtrigger|audio' "$SAMPLE/lshal.txt" > "$SAMPLE/lshal-audio.txt"
    # shellcheck disable=SC2016
    audio_command services.txt 3 shell '
        service list | grep -iE "audio|soundtrigger"
        for s in /vendor /odm; do
            echo "=== $s audio assets ==="
            ls -ld "$s"/lib/hw/sound_trigger*.so "$s"/lib64/hw/sound_trigger*.so "$s"/etc/*acdb* "$s"/etc/*mixer* "$s"/etc/*sound_trigger* 2>&1
        done
    '
    audio_command soundtrigger.txt 5 exec-out dumpsys -t 4 soundtrigger
    audio_command soundtrigger-middleware.txt 5 exec-out dumpsys -t 4 soundtrigger_middleware
}

capture_audio_log() {
    audio_command dmesg.txt 4 exec-out dmesg
    grep -aE 'FX3E5BI|FX3E5BV glink_|FX3E5C7|FX3E5C9|FX3E5D1|FX3E5D3' "$SAMPLE/dmesg.txt" > "$SAMPLE/dmesg-glink.txt" || :
    grep -aF 'FX3E5BK' "$SAMPLE/dmesg.txt" > "$SAMPLE/dmesg-q6-retry.txt" || :
    grep -aiE 'FX3E5BN|adsprpc|fastrpc' \
        "$SAMPLE/dmesg.txt" > "$SAMPLE/dmesg-fastrpc.txt" || :
    grep -aiE 'FX3E5B[FHIKNPQV]|FX3E5BP|FX3E5C7|FX3E5C9|FX3E5D1|FX3E5D3|apr|q6core|q6afe|q6asm|q6adm|q6lsm|SoundTrigger|snd_soc|q6v5|adsprpc|lpass|glink|audio_pd|audio_pdr|avs/audio|servloc|service.locator' \
        "$SAMPLE/dmesg.txt" > "$SAMPLE/dmesg-audio.txt" || :
    audio_command logcat.txt 6 exec-out logcat -d -b all -v threadtime -t 18000
    grep -aiE 'getProperties_2_3|SoundTrigger|sound_trigger|audio_hw|ACDB|AudioFlinger|AudioPolicy|adsprpcd|Listen|q6lsm|ENODEV' \
        "$SAMPLE/logcat.txt" > "$SAMPLE/logcat-audio.txt" || :
}

capture_daemon_snapshots() {
    local point deadline processes init_props logs fds kernel before_id after_id
    for point in 10 20 30 45 65 90; do
        deadline=$(( DEVICE_T0 + point ))
        while [ "$(mono)" -lt "$deadline" ]; do sleep 1; done
        AUDIO_END=$(( deadline + 10 ))
        SAMPLE=$RUN/daemon-$point
        mkdir "$SAMPLE" || continue
        printf 'boot_id=%s\nhost_elapsed=%s\nscheduled_device_s=%s\n' \
            "$CAND_ID" "$(elapsed)" "$point" > "$SAMPLE/expected.txt"
        if [ "$(mono)" -ge "$(( AUDIO_END - 2 ))" ]; then
            printf 'missed: capture started outside the target window\n' > "$SAMPLE/window.status"
            continue
        fi
        audio_command boot-before.txt 2 shell cat /proc/sys/kernel/random/boot_id /proc/uptime
        audio_command ps.txt 3 exec-out ps -A & processes=$!
        # shellcheck disable=SC2016
        audio_command fastrpc-fd.txt 3 shell '
            for p in /proc/[0-9]*; do
                ls -l "$p/fd" 2>/dev/null | grep -q adsprpc || continue
                printf "%s comm=%s\n" "$p" "$(cat "$p/comm" 2>/dev/null)"
                ls -l "$p/fd" 2>/dev/null | grep adsprpc
            done
        ' & fds=$!
        # shellcheck disable=SC2016
        audio_command init-state.txt 3 shell '
            for svc in vendor.adsprpcd vendor.adsprpcd_audiopd adsprpcd_audiopd vendor.pd_mapper vendor.sensors vold keystore2 vendor.keymaster-4-1; do
                printf "%s state=%s init_pid=%s boottime_ns=%s\n" "$svc" "$(getprop "init.svc.$svc")" \
                    "$(getprop "init.svc_debug_pid.$svc")" "$(getprop "ro.boottime.$svc")"
            done
            getprop | grep -iE "pd-mapper|pd_mapper|servicelocator|servreg|qrtr" || :
            printf "rc_adsprpc_sha256=%s\n" "$(sha256sum /vendor/etc/init/vendor.qti.adsprpc-service.rc 2>/dev/null)"
            printf "rc_sscrpc_sha256=%s\n" "$(sha256sum /vendor/etc/init/vendor.sensors.sscrpcd.rc 2>/dev/null)"
            cat /vendor/etc/init/vendor.qti.adsprpc-service.rc /vendor/etc/init/vendor.sensors.sscrpcd.rc 2>&1
            ls -lZ /dev/adsprpc* 2>&1
            for p in /sys/bus/rpmsg/devices/*IPCRTR* /sys/bus/rpmsg/devices/*apr_audio_svc*; do
                [ -d "$p" ] || continue
                printf "%s name=%s driver=%s\n" "$p" "$(cat "$p/name" 2>/dev/null)" "$(readlink "$p/driver")"
            done
            printf "%s\n" "---asound---"
            cat /proc/asound/cards 2>&1
        ' & init_props=$!
        audio_command logcat.txt 5 exec-out logcat -d -b all -v monotonic & logs=$!
        audio_command dmesg.txt 4 exec-out dmesg & kernel=$!
        wait "$processes" "$init_props" "$logs" "$fds" "$kernel" || :
        grep -aiE 'adsprpc|fastrpc|audiopd|audio_pd|avs/audio|pd-mapper|service.locator' \
            "$SAMPLE/logcat.txt" > "$SAMPLE/logcat-fastrpc.txt" || :
        grep -aiE 'FX3E5B[FHIKNPQV]|FX3E5BP|FX3E5C7|FX3E5C9|FX3E5D1|FX3E5D3|apr_|apr_rx|apr_tx|q6core|fastrpc|adsprpc|audiopd|audio_pd|audio_pdr|avs/audio|servloc|service.locator|IPCRTR|qrtr' \
            "$SAMPLE/dmesg.txt" > "$SAMPLE/dmesg-apr-fastrpc.txt" || :
        audio_command boot-after.txt 2 shell cat /proc/sys/kernel/random/boot_id /proc/uptime
        before_id=$(sed -n '1p' "$SAMPLE/boot-before.txt" | tr -d '\r')
        after_id=$(sed -n '1p' "$SAMPLE/boot-after.txt" | tr -d '\r')
        if [ "$before_id" = "$CAND_ID" ] && [ "$after_id" = "$CAND_ID" ]; then
            printf 'candidate boot ID confirmed before and after; see per-command status\n' > "$SAMPLE/window.status"
        else
            printf 'unverified: missing or different boot ID; retain raw capture\n' > "$SAMPLE/window.status"
        fi
    done
}

audio_snapshot() {
    local label=$1 alsa transport hal logs after_end
    AUDIO_END=$(( $(mono) + 22 ))
    [ "$AUDIO_END" -le "$CAP_END" ] || AUDIO_END=$CAP_END
    SAMPLE=$RUN/audio-$label
    mkdir "$SAMPLE" || return
    printf 'boot_id=%s\nhost_elapsed=%s\n' "$CAND_ID" "$(elapsed)" > "$SAMPLE/expected.txt"
    audio_command boot-before.txt 2 shell cat /proc/sys/kernel/random/boot_id /proc/uptime
    after_end=$AUDIO_END
    AUDIO_END=$(( AUDIO_END - 3 ))
    capture_alsa & alsa=$!
    capture_transport & transport=$!
    capture_hal & hal=$!
    capture_audio_log & logs=$!
    wait "$alsa" "$transport" "$hal" "$logs" || true
    AUDIO_END=$after_end
    audio_command boot-after.txt 2 shell cat /proc/sys/kernel/random/boot_id /proc/uptime
}

if [ "$LIVE" -eq 1 ]; then
    capture_diag first-live
    # Keep raw init, vold and kernel diagnostics even if later ADB snapshots are lost.
    bounded "$CAP_END" 126 "$ADB" -s "$S" exec-out dmesg -w \
        > "$RUN/dmesg-follow.txt" 2> "$RUN/dmesg-follow.err" &
    DMESG_PID=$!
    capture_daemon_snapshots &
    DAEMONS_PID=$!
    audio_snapshot early &
    AUDIO_EARLY_PID=$!
    # Keep host-relative snapshots alongside the device-relative daemon windows.
    # Use the actual uptime and boot ID recorded in each directory.
    for point in 38 65 90 116; do
        while [ "$(elapsed)" -lt "$point" ]; do sleep 1; done
        if grep -aqE 'Kernel panic - not syncing|Internal error: Oops' "$RUN/dmesg-follow.txt"; then
            break
        fi
        audio_snapshot "$point"
    done
    wait "$AUDIO_EARLY_PID" || :
    wait "$DAEMONS_PID" || :
    wait "$DMESG_PID" || :
    grep -aiE 'FX3E5B[FHIKNPQV]|FX3E5BP|FX3E5C7|FX3E5C9|FX3E5D1|FX3E5D3|IPCRTR|qrtr|apr|q6core|remoteproc|lpass|glink|fastrpc|audio_pd|audio_pdr|avs/audio|servloc|service.locator|Kernel panic|Internal error: Oops' \
        "$RUN/dmesg-follow.txt" > "$RUN/dmesg-audio-markers.txt" || :
else
    log "candidate missing by T+35s"
fi
wait "$EARLY_PID" || true

exit 0
