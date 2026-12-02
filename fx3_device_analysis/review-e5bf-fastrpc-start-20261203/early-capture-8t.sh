# Start alongside fastboot so a slow command cannot consume the early samples.
capture_diag() {
    local label=$1 rc
    bounded "$CAP_END" 2 "$ADB" -s "$S" exec-out cat /dev/fx3-e5bf-diag.txt \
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
