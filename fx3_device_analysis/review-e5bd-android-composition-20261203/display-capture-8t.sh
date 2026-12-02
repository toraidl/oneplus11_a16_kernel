# Included in the generated E5BD runner. The enclosing launcher provides
# the image identity, monotonic clock, capture deadline and stock recovery.

capture_to() {
    local name=$1 limit=$2 rc started
    shift 2
    started=$(mono)
    bounded "$SNAP_END" "$limit" "$ADB" -s "$S" "$@" \
        > "$SAMPLE/$name" 2> "$SAMPLE/$name.err"
    rc=$?
    printf 't_host_start=%s\nt_host_end=%s\nrc=%s\n' "$started" "$(mono)" "$rc" \
        > "$SAMPLE/$name.status"
}

capture_sf() {
    local layer
    capture_to sf-full.txt 6 exec-out dumpsys -t 5 SurfaceFlinger
    capture_to sf-list.txt 3 exec-out dumpsys -t 2 SurfaceFlinger --list
    capture_to sf-display-id.txt 3 exec-out dumpsys -t 2 SurfaceFlinger --display-id
    capture_to screen.png 4 exec-out screencap -p
    layer=$(grep -Eo '\[BBQ\] BootAnimation#[0-9]+#[0-9]+' "$SAMPLE/sf-list.txt" |
        head -1)
    if [ -n "$layer" ]; then
        printf '%s\n' "$layer" > "$SAMPLE/sf-latency-layer.txt"
        capture_to sf-latency.txt 3 shell "dumpsys -t 2 SurfaceFlinger --latency '$layer'"
    fi
    capture_to sf-layers.pb 4 exec-out dumpsys -t 3 --proto SurfaceFlinger
}

capture_framework() {
    # shellcheck disable=SC2016
    capture_to boot-properties.txt 3 shell '
        for key in sys.boot_completed service.bootanim.exit init.svc.bootanim init.svc.surfaceflinger init.svc.zygote; do
            printf "%s=%s\n" "$key" "$(getprop "$key")"
        done'
    capture_to display.txt 5 exec-out dumpsys -t 4 display
    capture_to services.txt 3 exec-out service list
    grep -aiE 'display|surfaceflinger|graphics|soundtrigger|window' \
        "$SAMPLE/services.txt" > "$SAMPLE/services-display.txt"
    capture_to logcat.txt 5 exec-out logcat -d -b main -b system -b crash -v threadtime -t 8000
    grep -aiE 'SurfaceFlinger|BootAnimation|HWComposer|HWC2|ComposerHal|RenderEngine|GraphicBuffer|BufferQueue|gralloc|dma.heap|qsee_ion|dma.buf|kgsl|PRIME|ADDFB|fence|DisplayManager|LocalDisplayAdapter|SoundTrigger|ENODEV|Watchdog|SystemServiceManager|SystemServer|startOtherServices|SystemUI|zygote' \
        "$SAMPLE/logcat.txt" > "$SAMPLE/logcat-display-boot.txt"
    capture_to lshal.txt 4 exec-out lshal
    grep -aiE 'display|graphics\.(composer|allocator|mapper)|soundtrigger' \
        "$SAMPLE/lshal.txt" > "$SAMPLE/lshal-display.txt"
}

capture_kernel() {
    local point
    for point in 08 24 52 80; do
        capture_to "kernel-$point.txt" 3 exec-out cat "/dev/fx3-e5bd-kernel-$point.txt"
    done
}

snapshot() {
    local point=$1 start snap_limit sf framework kernel
    start=$(mono)
    snap_limit=$(( start + 21 ))
    SNAP_END=$CAP_END
    [ "$snap_limit" -ge "$CAP_END" ] || SNAP_END=$snap_limit
    SAMPLE=$RUN/display-$point
    mkdir "$SAMPLE" || return
    printf 'host_snapshot_start=%s\nhost_elapsed=%s\nexpected_boot_id=%s\n' \
        "$start" "$(elapsed)" "$CAND_ID" > "$SAMPLE/identity.txt"
    capture_to device-before.txt 2 shell cat /proc/sys/kernel/random/boot_id /proc/uptime
    capture_sf & sf=$!
    capture_framework & framework=$!
    capture_kernel & kernel=$!
    wait "$sf" || true
    wait "$framework" || true
    wait "$kernel" || true
    capture_to device-after.txt 2 shell cat /proc/sys/kernel/random/boot_id /proc/uptime
    printf 'host_snapshot_end=%s\n' "$(mono)" >> "$SAMPLE/identity.txt"
}
