#!/usr/bin/env bash
# Host-side one-shot capture for the GENI runtime-PM/EACCES discriminator.
# NOT executed by the research agent. The coordinator runs it once; it triggers
# one suspend cycle and uses volatile tracefs control writes on the device.
set -euo pipefail

SERIAL=${1:-7f95dee9}
OUT=${2:-fx3-geni-pm-capture-$(date -u +%Y%m%dT%H%M%SZ)}
TRACE=/sys/kernel/debug/tracing
DEV=888000.i2c

mkdir -p "$OUT"

rootsh() {
    local cmd=$1
    adb -s "$SERIAL" shell "su -c '$cmd'"
}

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
        echo 'interrupts:'
        rootsh 'cat /proc/interrupts' 2>/dev/null || true
    } > "$OUT/baseline-$tag.txt"
}

EVENTS=(
    power/suspend_resume
    power/device_pm_callback_start
    power/device_pm_callback_end
    rpm/rpm_resume
    rpm/rpm_return_int
    rpm/rpm_status
    workqueue/workqueue_execute_start
    workqueue/workqueue_execute_end
    i2c/i2c_write
    i2c/i2c_read
    i2c/i2c_reply
    i2c/i2c_result
)

set_events() {
    local value=$1
    : > "$OUT/events-$value.txt"
    local ev
    for ev in "${EVENTS[@]}"; do
        if rootsh "test -e $TRACE/events/$ev/enable" >/dev/null 2>&1; then
            rootsh "echo $value > $TRACE/events/$ev/enable" >/dev/null 2>&1 || true
            echo "$ev" >> "$OUT/events-$value.txt"
        else
            echo "$ev MISSING" >> "$OUT/events-$value.txt"
        fi
    done
}

cleanup() {
    set +e
    if [[ -n ${DMESG_PID:-} ]]; then
        kill "$DMESG_PID" >/dev/null 2>&1 || true
    fi
    rootsh "echo 0 > $TRACE/tracing_on" >/dev/null 2>&1
    local ev
    for ev in "${EVENTS[@]}"; do
        rootsh "echo 0 > $TRACE/events/$ev/enable" >/dev/null 2>&1
    done
}
trap cleanup EXIT

{
    echo "serial=$SERIAL"
    echo "out=$OUT"
    echo "host_date_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo -n 'adb_state='; adb -s "$SERIAL" get-state 2>&1 || true
    echo -n 'device_boot_id='; rootsh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true
} > "$OUT/identity.txt"

capture_baseline before

# Host-side dmesg follow. This may pause while the device is suspended, but it
# writes only to the host filesystem and does not require /data on the device.
adb -s "$SERIAL" shell "su -c 'dmesg -w'" \
    > "$OUT/dmesg-follow.txt" 2> "$OUT/dmesg-follow.stderr" &
DMESG_PID=$!

rootsh "echo 0 > $TRACE/tracing_on" >/dev/null
rootsh "echo > $TRACE/trace" >/dev/null
set_events 1
rootsh "echo 1 > $TRACE/tracing_on" >/dev/null

# Arm a short RTC wake alarm where available, then enter freeze once.  The
# absolute RTC epoch is computed on the host; both are UTC Linux epochs.
# If the platform does not expose/program wakealarm, press the power key once
# after roughly ten seconds.  This is the intentional power-control step that
# the coordinator, not the research agent, executes.
WAKE_EPOCH=$(( $(date +%s) + 12 ))
{
    echo "wake_epoch=$WAKE_EPOCH"
    echo "trigger=rtcwake_alarm_plus_echo_freeze"
} > "$OUT/trigger.txt"
(
    sleep 15
    adb -s "$SERIAL" shell 'input keyevent 224' >/dev/null 2>&1 || true
) &
WAKE_PID=$!

set +e
# Bound the host-side wait even if the RTC alarm and fallback wakeup both fail.
# Killing the adb client does not write anything further to the device.
timeout 75s adb -s "$SERIAL" shell "su -c 'echo 0 > /sys/class/rtc/rtc0/wakealarm 2>/dev/null || true; echo $WAKE_EPOCH > /sys/class/rtc/rtc0/wakealarm 2>/dev/null || true; echo freeze > /sys/power/state'" \
    > "$OUT/suspend-command.stdout" 2> "$OUT/suspend-command.stderr"
SUSPEND_RC=$?
set -e
echo "suspend_command_rc=$SUSPEND_RC" >> "$OUT/trigger.txt"
wait "$WAKE_PID" 2>/dev/null || true

# Keep a bounded post-resume window so rpm/workqueue events after the edge are present.
sleep 20

rootsh "cat $TRACE/trace" > "$OUT/trace.txt" 2> "$OUT/trace.stderr" || true
capture_baseline after
rootsh 'dmesg' > "$OUT/dmesg-final.txt" 2> "$OUT/dmesg-final.stderr" || true

# The EXIT trap disables tracing/events and stops the host adb dmesg process.
echo "$OUT"
