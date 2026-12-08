#!/usr/bin/env bash
# One-shot, host-driven s2idle observation for the Find X3.
#
# Reads state, arms one RTC wake alarm, triggers exactly one `freeze` cycle,
# captures ftrace + dmesg to the HOST, and disables every event it enabled.
#
# It never writes a partition, never touches /data, /vendor, reserve5, module
# state, settings or services. Its only device-side writes are volatile:
# tracefs event enables, one RTC wakealarm, one /sys/power/state write, one
# optional wake keyevent, and one optional /dev/kmsg marker line.
#
# Usage:
#   capture-s2idle-once.sh <serial> <out-dir> [--arm=12] [--dwell=20]
#                          [--marker=TAG] [--display-events]
#                          [--extra-events=group/event,group/event,...]
#
#   --arm=N          seconds until the RTC wake alarm (default 12)
#   --dwell=N        seconds kept after the cycle before readback (default 20)
#   --marker=TAG     write "<TAG> boot=<id> host=<utc>" to /dev/kmsg as the last
#                    action before the freeze, so the host trace and a
#                    reserve5 slot can be aligned by boot id + monotonic time
#   --display-events also enable the verified sde/drm events (no dsi group
#                    exists on this tree)
#   --force              proceed even if tracing or events are already active
#                        (this CLEARS the trace buffer; only for your own session)
#   --extra-events=LIST  additional events, e.g. arm_smmu/smmu, qrtr/qrtr_*;
#                    every name is existence-checked and recorded MISSING if absent
set -euo pipefail

SERIAL=${1:?serial}
OUT=${2:?out-dir}
shift 2

ARM=12
DWELL=20
MARKER=""
DISPLAY=0
FORCE=0
EXTRA=()
for arg in "$@"; do
    case "$arg" in
        --arm=*) ARM=${arg#*=} ;;
        --dwell=*) DWELL=${arg#*=} ;;
        --marker=*) MARKER=${arg#*=} ;;
        --display-events) DISPLAY=1 ;;
        --force) FORCE=1 ;;
        --extra-events=*)
            # comma-separated group/event names; absent ones are recorded MISSING
            IFS=',' read -r -a EXTRA <<< "${arg#*=}"
            ;;
        *) echo "unknown argument: $arg" >&2; exit 2 ;;
    esac
done

TRACE=/sys/kernel/debug/tracing
DEV=888000.i2c
mkdir -p "$OUT"

rootsh() { adb -s "$SERIAL" shell "su -c '$1'"; }

EVENTS=(
    power/suspend_resume
    power/device_pm_callback_start
    power/device_pm_callback_end
    rpm/rpm_resume
    rpm/rpm_idle
    rpm/rpm_return_int
    rpm/rpm_status
    workqueue/workqueue_execute_start
    workqueue/workqueue_execute_end
    i2c/i2c_write
    i2c/i2c_read
    i2c/i2c_reply
    i2c/i2c_result
)
if [ "$DISPLAY" = 1 ]; then
    # Verified on 7f95dee9 (kernel 5.15.197, 20261208): the sde group exposes
    # sde_encoder_underrun, sde_evtlog and sde_hw_fence_status among others; drm
    # exposes drm_vblank_event; there is no dsi group at all on this tree.
    EVENTS+=(
        sde/sde_encoder_underrun
        sde/sde_evtlog
        sde/sde_hw_fence_status
        drm/drm_vblank_event
    )
fi

if [ ${#EXTRA[@]} -gt 0 ]; then
    EVENTS+=("${EXTRA[@]}")
fi

capture_baseline() {
    local tag=$1
    {
        echo "tag=$tag"
        echo -n 'boot_id='; rootsh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true
        echo -n 'uptime='; rootsh 'cat /proc/uptime' 2>/dev/null || true
        echo -n 'power_states='; rootsh 'cat /sys/power/state' 2>/dev/null || true
        echo -n 'control='; rootsh "cat /sys/bus/platform/devices/$DEV/power/control" 2>/dev/null || true
        echo -n 'runtime_status='; rootsh "cat /sys/bus/platform/devices/$DEV/power/runtime_status" 2>/dev/null || true
        echo -n 'runtime_active_time='; rootsh "cat /sys/bus/platform/devices/$DEV/power/runtime_active_time" 2>/dev/null || true
        echo -n 'runtime_suspended_time='; rootsh "cat /sys/bus/platform/devices/$DEV/power/runtime_suspended_time" 2>/dev/null || true
        echo -n 'tracing_on='; rootsh "cat $TRACE/tracing_on" 2>/dev/null || true
        echo 'interrupts:'
        rootsh 'cat /proc/interrupts' 2>/dev/null || true
    } > "$OUT/baseline-$tag.txt"
}

ENABLED=()
set_events() {
    local value=$1 ev
    : > "$OUT/events-$value.txt"
    for ev in "${EVENTS[@]}"; do
        if rootsh "test -e $TRACE/events/$ev/enable" >/dev/null 2>&1; then
            rootsh "echo $value > $TRACE/events/$ev/enable" >/dev/null 2>&1 || true
            echo "$ev" >> "$OUT/events-$value.txt"
            [ "$value" = 1 ] && ENABLED+=("$ev")
        else
            echo "$ev MISSING" >> "$OUT/events-$value.txt"
        fi
    done
}

cleanup() {
    set +e
    [ -n "${DMESG_PID:-}" ] && kill "$DMESG_PID" >/dev/null 2>&1
    local ev
    for ev in "${ENABLED[@]:-}"; do
        [ -n "$ev" ] && rootsh "echo 0 > $TRACE/events/$ev/enable" >/dev/null 2>&1
    done
    rootsh "echo 0 > $TRACE/tracing_on" >/dev/null 2>&1
}
trap cleanup EXIT

{
    echo "serial=$SERIAL"
    echo "out=$OUT"
    echo "host_date_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo -n 'adb_state='; adb -s "$SERIAL" get-state 2>&1 || true
    echo -n 'device_boot_id='; rootsh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true
    echo -n 'device_uptime='; rootsh 'cat /proc/uptime' 2>/dev/null || true
    echo -n 'locale='; rootsh 'getprop persist.sys.locale' 2>/dev/null || true
} > "$OUT/identity.txt"


# Refuse to start if someone else is already tracing: this script clears the
# trace buffer and toggles tracing_on, which would destroy their evidence.
prior_on=$(rootsh "cat $TRACE/tracing_on" | tr -d '\r')
prior_all=$(rootsh "cat $TRACE/events/enable" | tr -d '\r')
prior_ev=$(rootsh 'grep -l . /sys/kernel/debug/tracing/events/*/*/enable 2>/dev/null | wc -l' | tr -d '\r')
{
    echo "prior_tracing_on=${prior_on:-unknown}"
    echo "prior_events_enable=${prior_all:-unknown}"
    echo "prior_enabled_event_files=${prior_ev:-unknown}"
} > "$OUT/prior-trace-state.txt"
if [ "$FORCE" != 1 ]; then
    if [ "${prior_on:-0}" != 0 ] || [ "${prior_all:-0}" = X ] || [ "${prior_ev:-0}" != 0 ]; then
        echo "REFUSING to start: tracing is already active on the device." >&2
        echo "  tracing_on=${prior_on:-?} events/enable=${prior_all:-?} enabled_files=${prior_ev:-?}" >&2
        echo "  Someone else's buffer would be cleared. Ask them to stop, or pass --force" >&2
        echo "  only if that buffer is yours." >&2
        rm -f "$OUT/summary.txt"
        exit 3
    fi
fi

capture_baseline before

adb -s "$SERIAL" shell "su -c 'dmesg -w'" > "$OUT/dmesg-follow.txt" 2> "$OUT/dmesg-follow.stderr" &
DMESG_PID=$!

rootsh "echo 0 > $TRACE/tracing_on" >/dev/null
rootsh "echo > $TRACE/trace" >/dev/null
set_events 1
rootsh "echo 1 > $TRACE/tracing_on" >/dev/null

WAKE_EPOCH=$(( $(date +%s) + ARM ))
{
    echo "wake_epoch=$WAKE_EPOCH"
    echo "arm_seconds=$ARM"
    echo "dwell_seconds=$DWELL"
    echo "marker=${MARKER:-none}"
    echo "display_events=$DISPLAY"
    echo "trigger=rtcwake_alarm_plus_echo_freeze"
} > "$OUT/trigger.txt"

(
    sleep $(( ARM + 3 ))
    adb -s "$SERIAL" shell 'input keyevent 224' >/dev/null 2>&1 || true
) &
WAKE_PID=$!

if [ -n "$MARKER" ]; then
    BOOT=$(rootsh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null | tr -d '\r')
    UTC=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    rootsh "echo '$MARKER boot=$BOOT host=$UTC' > /dev/kmsg" >/dev/null 2>&1 || true
    echo "marker_line=$MARKER boot=$BOOT host=$UTC" >> "$OUT/trigger.txt"
fi

set +e
timeout $(( ARM * 2 + 45 ))s adb -s "$SERIAL" shell "su -c 'echo 0 > /sys/class/rtc/rtc0/wakealarm 2>/dev/null || true; echo $WAKE_EPOCH > /sys/class/rtc/rtc0/wakealarm 2>/dev/null || true; echo freeze > /sys/power/state'" \
    > "$OUT/suspend-command.stdout" 2> "$OUT/suspend-command.stderr"
SUSPEND_RC=$?
set -e
echo "suspend_command_rc=$SUSPEND_RC" >> "$OUT/trigger.txt"
wait "$WAKE_PID" 2>/dev/null || true

sleep "$DWELL"

rootsh "cat $TRACE/trace" > "$OUT/trace.txt" 2> "$OUT/trace.stderr" || true
capture_baseline after
rootsh 'dmesg' > "$OUT/dmesg-final.txt" 2> "$OUT/dmesg-final.stderr" || true

{
    echo "turning_se_resources=$(grep -c 'turning SE resources' "$OUT/dmesg-follow.txt" 2>/dev/null || echo 0)"
    echo "rpm_negative=$(grep -c 'rpm_return_int.*ret=-' "$OUT/trace.txt" 2>/dev/null || echo 0)"
    echo "rpm_eacces=$(grep -c 'rpm_return_int.*ret=-13' "$OUT/trace.txt" 2>/dev/null || echo 0)"
    echo "suspend_entries=$(grep -c 'PM: suspend entry' "$OUT/dmesg-follow.txt" 2>/dev/null || echo 0)"
} > "$OUT/summary.txt"

cat "$OUT/summary.txt"
echo "$OUT"
