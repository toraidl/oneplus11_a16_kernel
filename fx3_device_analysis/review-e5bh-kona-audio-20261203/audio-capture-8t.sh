# Included in the generated E5BH launcher after its early A4 captures.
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
        for r in /sys/class/remoteproc/remoteproc*; do
            [ -d "$r" ] || continue
            echo "$r $(cat "$r/name") $(cat "$r/state")"
        done
        for p in /sys/bus/rpmsg/devices/* /sys/bus/aprbus/devices/*; do
            [ -d "$p" ] || continue
            printf "%s name=%s driver=%s\n" "$p" "$(cat "$p/name" 2>/dev/null)" "$(readlink "$p/driver")"
        done
        printf "\n=== GLINK parent ===\n"
        for p in /sys/bus/platform/devices/*qcom,glink*; do
            [ -d "$p" ] || continue
            printf "%s driver=%s\n" "$p" "$(readlink "$p/driver")"
        done
        printf "\n=== modules ===\n"; cat /proc/modules
        printf "\n=== DSP processes ===\n"
        ps -A | grep -iE "adsprpcd|audio|soundtrigger|system_server"
        getprop init.svc.vendor.adsprpcd
        getprop init.svc.vendor.adsprpcd_audiopd
        ls -l /dev/adsprpc*
    '
    audio_command deferred-root.txt 3 shell su -c 'cat /sys/kernel/debug/devices_deferred'
    audio_command adsp-start.txt 3 exec-out cat /dev/fx3-e5bf-diag.txt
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
    audio_command logcat.txt 6 exec-out logcat -d -b all -v threadtime -t 18000
    grep -aiE 'getProperties_2_3|SoundTrigger|sound_trigger|audio_hw|ACDB|AudioFlinger|AudioPolicy|adsprpcd|Listen|q6lsm|ENODEV' \
        "$SAMPLE/logcat.txt" > "$SAMPLE/logcat-audio.txt"
    audio_command dmesg.txt 4 exec-out dmesg
    grep -aiE 'FX3E5B[HF]|\bAPR\b|apr_audio_svc|q6core|q6afe|q6asm|q6adm|q6lsm|SoundTrigger|snd_soc|q6v5|adsprpc|lpass|glink' \
        "$SAMPLE/dmesg.txt" > "$SAMPLE/dmesg-audio.txt"
}

audio_snapshot() {
    local label=$1 alsa transport hal logs
    AUDIO_END=$(( $(mono) + 22 ))
    [ "$AUDIO_END" -le "$CAP_END" ] || AUDIO_END=$CAP_END
    SAMPLE=$RUN/audio-$label
    mkdir "$SAMPLE" || return
    printf 'boot_id=%s\nhost_elapsed=%s\n' "$CAND_ID" "$(elapsed)" > "$SAMPLE/expected.txt"
    audio_command boot-before.txt 2 shell cat /proc/sys/kernel/random/boot_id /proc/uptime
    capture_alsa & alsa=$!
    capture_transport & transport=$!
    capture_hal & hal=$!
    capture_audio_log & logs=$!
    wait "$alsa" "$transport" "$hal" "$logs" || true
    audio_command boot-after.txt 2 shell cat /proc/sys/kernel/random/boot_id /proc/uptime
}

if [ "$LIVE" -eq 1 ]; then
    capture_diag first-live
    {
        bounded "$CAP_END" 110 "$ADB" -s "$S" exec-out dmesg -w |
            grep -aiE 'FX3E5B[HF]|apr_audio_svc|\bAPR\b|q6core|q6afe|q6asm|q6adm|q6lsm|remoteproc|lpass|glink|Kernel panic|Internal error: Oops'
    } > "$RUN/dmesg-follow.txt" 2> "$RUN/dmesg-follow.err" &
    audio_snapshot early
    for point in 38 65 92; do
        while [ "$(elapsed)" -lt "$point" ]; do sleep 1; done
        if grep -aqE 'Kernel panic - not syncing|Internal error: Oops' "$RUN/dmesg-follow.txt"; then
            break
        fi
        audio_snapshot "$point"
    done
else
    log "candidate missing by T+35s"
fi
wait "$EARLY_PID" || true
