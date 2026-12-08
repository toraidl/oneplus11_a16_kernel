#!/usr/bin/env bash
# Host-driven, read-only BQ28Z610 identity probe for the Find X3.
#
# This script performs no device-side write of any kind.  It reads procfs,
# sysfs, devicetree status, power-supply attributes, optional IIO attributes,
# and (for Stage B) the owner-mediated identity_snapshot attribute.  All
# persistent output is written only to the host output directory.
#
# Usage:
#   probe-identity.sh <serial> <out-dir> --stage=a|b|c
set -uo pipefail

usage() {
    echo "usage: $0 <serial> <out-dir> --stage=a|b|c" >&2
    exit 2
}

[ $# -ge 3 ] || usage
SERIAL=$1
OUT=$2
shift 2
STAGE=""
for arg in "$@"; do
    case "$arg" in
        --stage=a|--stage=b|--stage=c) STAGE=${arg#*=} ;;
        *) usage ;;
    esac
done
[ -n "$STAGE" ] || usage

mkdir -p "$OUT"
RESULT_WRITTEN=0
BOOT_ID_BEFORE=""
DRIVER_BEFORE=""

write_result() {
    local verdict=$1 reason=$2
    if [ "$RESULT_WRITTEN" = 0 ]; then
        {
            echo "verdict=$verdict"
            echo "reason=$reason"
            echo "stage=$STAGE"
            echo "serial=$SERIAL"
            echo "host_date_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
        } > "$OUT/result.txt"
        RESULT_WRITTEN=1
    fi
}

finish() {
    local verdict=$1 reason=$2 rc=$3
    write_result "$verdict" "$reason"
    exit "$rc"
}

cleanup() {
    local rc=$?
    set +e
    {
        echo "exit_rc=$rc"
        echo "exit_host_date_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
        echo -n "exit_boot_id="; dev_simple 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || echo unknown
        echo -n "exit_driver="; dev_simple 'readlink /sys/bus/i2c/devices/3-0055/driver' 2>/dev/null || echo unknown
        echo -n "exit_runtime_status="; dev_simple 'cat /sys/bus/platform/devices/888000.i2c/power/runtime_status' 2>/dev/null || echo unknown
    } > "$OUT/exit-trap.txt" 2>/dev/null
    if [ "$RESULT_WRITTEN" = 0 ]; then
        write_result INCOMPLETE "script exited before a verdict; first partial output preserved"
    fi
}
trap cleanup EXIT

adb_cmd() { command timeout 20 adb -s "$SERIAL" "$@"; }
dev_simple() { adb_cmd shell "su -c '$1'" 2>/dev/null | tr -d '\r'; }

capture_cmd() {
    local label=$1 cmd=$2
    local out rc begin end errf outf recf
    errf="$OUT/$label.stderr"
    outf="$OUT/$label.stdout"
    recf="$OUT/$label.record"
    begin=$(date +%s%N)
    out=$(adb_cmd shell "su -c '$cmd; rc=\$?; echo __FX3_RC__\$rc'" 2>"$errf")
    rc=$?
    end=$(date +%s%N)
    remote_rc=$(printf '%s\n' "$out" | sed -n 's/^__FX3_RC__//p' | tail -1)
    out=$(printf '%s\n' "$out" | sed '/^__FX3_RC__/d')
    printf '%s' "$out" > "$outf"
    {
        echo "label=$label"
        echo "command=$cmd"
        echo "adb_rc=$rc"
        echo "rc=${remote_rc:-missing}"
        echo "stdout_file=$(basename "$outf")"
        echo "stderr_file=$(basename "$errf")"
        echo "host_begin_ns=$begin"
        echo "host_end_ns=$end"
        echo "freshness_bound_ns=$((end - begin))"
        if [ "$rc" != 0 ] || [ -z "${remote_rc:-}" ]; then
            echo "read_result=failed_transport_or_missing_rc"
        elif [ "$remote_rc" != 0 ]; then
            echo "read_result=failed_rc"
        elif [ -s "$errf" ]; then
            echo "read_result=failed_stderr"
        elif [ -z "$out" ]; then
            echo "read_result=failed_empty"
        elif [ "$out" = 0 ]; then
            echo "read_result=ok_zero"
        else
            echo "read_result=ok_value"
        fi
    } > "$recf"
}

capture_file() {
    local label=$1 path=$2
    capture_cmd "$label" "cat $path"
}

field() { sed -n "s/^$1=//p" "$2" | head -1; }
stdout_of() { cat "$OUT/$1.stdout" 2>/dev/null; }

fail_now() { finish STOP "$1" 4; }

require_cmd_ok() {
    local label=$1 what=$2
    local rc err
    rc=$(field rc "$OUT/$label.record")
    err=$(field stderr_file "$OUT/$label.record")
    if [ "$rc" != 0 ] || [ -s "$OUT/$err" ]; then
        fail_now "$what read failed (label=$label rc=$rc)"
    fi
}

if [ "$STAGE" = c ]; then
    write_result NOT_IMPLEMENTED "stage C is intentionally unnecessary and forbidden by the design; stop at B"
    exit 5
fi

command -v adb >/dev/null 2>&1 || fail_now "adb not on PATH"
capture_cmd preflight-adb-state 'echo state_probe'
# The command above is only a shell no-op through su; use get-state without su as the transport check.
adb_state=$(adb_cmd get-state 2>/dev/null | tr -d '\r')
[ "$adb_state" = device ] || fail_now "adb state is ${adb_state:-none}, not device"

capture_cmd identity-model 'getprop ro.product.model'
capture_cmd identity-device 'getprop ro.product.device'
capture_cmd identity-serial 'getprop ro.serialno'
capture_cmd identity-boot-completed 'getprop sys.boot_completed'
capture_cmd identity-selinux 'getenforce'
capture_cmd identity-root-context 'id'
capture_cmd identity-boot-id 'cat /proc/sys/kernel/random/boot_id'
capture_cmd identity-uptime 'cat /proc/uptime'
capture_cmd identity-cmdline 'cat /proc/cmdline'
capture_cmd prior-tracing-on 'cat /sys/kernel/debug/tracing/tracing_on'
capture_cmd prior-events-enable 'cat /sys/kernel/debug/tracing/events/enable'
capture_cmd prior-enabled-events 'grep -l ^1$ /sys/kernel/debug/tracing/events/*/*/enable 2>/dev/null | wc -l'

model=$(stdout_of identity-model)
devname=$(stdout_of identity-device)
devserial=$(stdout_of identity-serial)
bootdone=$(stdout_of identity-boot-completed)
selinux=$(stdout_of identity-selinux)
rootctx=$(stdout_of identity-root-context)
bootid=$(stdout_of identity-boot-id)
uptime_s=$(stdout_of identity-uptime | awk '{print int($1)}')
cmdline=$(stdout_of identity-cmdline)
tracing_on=$(stdout_of prior-tracing-on)
events_enable=$(stdout_of prior-events-enable)
enabled_events=$(stdout_of prior-enabled-events)

[ "$model" = PEDM00 ] && [ "$devname" = OP4E5D ] && [ "$devserial" = "$SERIAL" ] || \
    fail_now "device identity mismatch: $model/$devname/$devserial"
[ "$bootdone" = 1 ] || fail_now "sys.boot_completed is ${bootdone:-missing}"
[ "$selinux" = Enforcing ] || fail_now "SELinux is ${selinux:-missing}, not Enforcing"
case "$rootctx" in
    *uid=0*context=u:r:ksu:s0*) : ;;
    *) fail_now "root context is ${rootctx:-missing}, expected uid=0 u:r:ksu:s0" ;;
esac
[ -n "$bootid" ] || fail_now "boot_id unreadable"
[ "${uptime_s:-0}" -gt 90 ] || fail_now "uptime ${uptime_s:-0}s is too fresh"
case "$cmdline" in
    *androidboot.mode=normal*) : ;;
    *) fail_now "boot mode is not androidboot.mode=normal (charger/EFI/factory/recovery gate)" ;;
esac
[ "$tracing_on" = 0 ] || fail_now "tracing_on=$tracing_on; another trace owner may be active"
[ "$events_enable" = 0 ] || fail_now "trace events/enable=$events_enable; another trace owner may be active"
[ "${enabled_events:-1}" = 0 ] || fail_now "enabled trace event files=${enabled_events:-unknown}"

BOOT_ID_BEFORE=$bootid

# Prior-state record.  These are reads only; the probe never changes them.
capture_file prior-client-name /sys/bus/i2c/devices/3-0055/name
capture_file prior-client-modalias /sys/bus/i2c/devices/3-0055/modalias
capture_file prior-client-uevent /sys/bus/i2c/devices/3-0055/uevent
capture_cmd prior-client-driver 'readlink /sys/bus/i2c/devices/3-0055/driver'
capture_cmd prior-client-ofnode 'readlink /sys/bus/i2c/devices/3-0055/of_node'
capture_cmd prior-client-resolved 'readlink -f /sys/bus/i2c/devices/3-0055'
capture_cmd prior-modules 'cat /proc/modules'
capture_cmd prior-adapter-runtime 'cat /sys/bus/platform/devices/888000.i2c/power/runtime_status'
capture_cmd prior-adapter-active-time 'cat /sys/bus/platform/devices/888000.i2c/power/runtime_active_time'
capture_cmd prior-adapter-suspended-time 'cat /sys/bus/platform/devices/888000.i2c/power/runtime_suspended_time'
capture_cmd prior-interrupts 'cat /proc/interrupts'
capture_cmd prior-dt-bq28-selector 'test -e /sys/firmware/devicetree/base/soc/i2c@888000/bq27541-battery@55/qcom,batt_bq28z610 && echo present || echo absent'
capture_cmd prior-power-supplies 'ls /sys/class/power_supply'

{
    echo "serial=$SERIAL"
    echo "stage=$STAGE"
    echo "host_date_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "boot_id=$bootid"
    echo "uptime_s=$uptime_s"
    echo "selinux=$selinux"
    echo "root_context=$rootctx"
    echo "cmdline=$cmdline"
    echo "tracing_on=$tracing_on"
    echo "events_enable=$events_enable"
    echo "enabled_event_files=$enabled_events"
} > "$OUT/prior-state.txt"

client_name=$(stdout_of prior-client-name)
driver=$(stdout_of prior-client-driver)
ofnode=$(stdout_of prior-client-ofnode)
resolved=$(stdout_of prior-client-resolved)
selector=$(stdout_of prior-dt-bq28-selector)
adapter_pm=$(stdout_of prior-adapter-runtime)
[ "$client_name" = bq27541-battery ] || fail_now "unexpected client name ${client_name:-missing}"
[ "$driver" = ../../../../../../bus/i2c/drivers/fx3-bq28z610-bms ] || \
    fail_now "3-0055 owner is ${driver:-missing}, not fx3-bq28z610-bms"
[ "$ofnode" = ../../../../../../firmware/devicetree/base/soc/i2c@888000/bq27541-battery@55 ] || \
    fail_now "unexpected of_node ${ofnode:-missing}"
# readlink -f yields an absolute path; the old relative form depended on the
# query base and produced a false STOP on the device (../../../devices/...).
case "$resolved" in
    */devices/platform/soc/888000.i2c/i2c-3/3-0055) ;;
    *) fail_now "unexpected resolved client path ${resolved:-missing}" ;;
esac
[ "$selector" = present ] || fail_now "DT qcom,batt_bq28z610 selector is absent"
# An idle GENI controller legitimately reports "suspended" between transfers;
# the read itself resumes it. Only a broken or disabled PM state is a STOP.
case "$adapter_pm" in
    active|suspended) ;;
    *) fail_now "888000.i2c runtime PM is ${adapter_pm:-missing}, not a usable state" ;;
esac
DRIVER_BEFORE=$driver

collect_stage_a_round() {
    local round=$1
    local attr
    capture_file "stage-a-r$round-client-uevent" /sys/bus/i2c/devices/3-0055/uevent
    for attr in type capacity voltage_now current_now temp charge_counter charge_full cycle_count time_to_full_now present; do
        capture_file "stage-a-r$round-bms-$attr" "/sys/class/power_supply/bms/$attr"
    done
    for attr in capacity voltage_now current_now temp charge_counter charge_full status present; do
        capture_file "stage-a-r$round-battery-$attr" "/sys/class/power_supply/battery/$attr"
    done
    capture_cmd "stage-a-r$round-iio-enumeration" 'for f in /sys/bus/i2c/devices/3-0055/iio:device*/name /sys/bus/i2c/devices/3-0055/iio:device*/in_*_processed; do if test -e "$f"; then echo "--- $f"; cat "$f"; fi; done'
    capture_cmd "stage-a-r$round-dmesg-identity" 'dmesg | grep -E "read-only external gauge online|device_type=0x|fx3_bq28z610_bms" | tail -20'
}

validate_numeric_attr() {
    local label=$1 min=$2 max=$3 human=$4
    require_cmd_ok "$label" "$human"
    local val
    val=$(stdout_of "$label")
    case "$val" in ''|*[!0-9-]*) fail_now "$human is not numeric: ${val:-empty}" ;; esac
    [ "$val" -ge "$min" ] && [ "$val" -le "$max" ] || fail_now "$human outside $min..$max: $val"
}

collect_stage_a_round 1
sleep 2
collect_stage_a_round 2

for round in 1 2; do
    validate_numeric_attr "stage-a-r$round-bms-capacity" 0 100 "bms capacity"
    validate_numeric_attr "stage-a-r$round-bms-voltage_now" 2500000 9500000 "bms voltage_now"
    validate_numeric_attr "stage-a-r$round-bms-current_now" -20000000 20000000 "bms current_now"
    validate_numeric_attr "stage-a-r$round-bms-temp" -500 1000 "bms temp"
    validate_numeric_attr "stage-a-r$round-bms-charge_counter" 0 100000000 "bms charge_counter"
    validate_numeric_attr "stage-a-r$round-bms-charge_full" 1 100000000 "bms charge_full"
    validate_numeric_attr "stage-a-r$round-bms-present" 1 1 "bms present"
done

if [ "$STAGE" = b ]; then
    capture_cmd stage-b-interface-present 'test -r /sys/bus/i2c/devices/3-0055/identity_snapshot && echo present || echo absent'
    [ "$(stdout_of stage-b-interface-present)" = present ] || \
        fail_now "Stage B identity_snapshot interface absent in the running shim"
    capture_file stage-b-identity-snapshot /sys/bus/i2c/devices/3-0055/identity_snapshot
    require_cmd_ok stage-b-identity-snapshot "identity_snapshot"

    snap="$OUT/stage-b-identity-snapshot.stdout"
    control_live=$(sed -n 's/^control_live=//p' "$snap" | head -1)
    probe_type=$(sed -n 's/^probe_device_type=//p' "$snap" | head -1)
    control_rc=$(sed -n 's/^control_live_rc=//p' "$snap" | head -1)
    errors=$(sed -n 's/^errors=//p' "$snap" | head -1)
    fw=$(sed -n 's/^fw_version=//p' "$snap" | head -1)
    chem=$(sed -n 's/^chemistry=//p' "$snap" | head -1)
    design=$(sed -n 's/^design_capacity=//p' "$snap" | head -1)
    [ "$control_rc" = 0 ] || fail_now "CONTROL live read failed rc=${control_rc:-missing}"
    [ "$control_live" = 0xffa5 ] || fail_now "CONTROL live identity is ${control_live:-missing}, not BQ28Z610 0xffa5"
    [ "$probe_type" = 0xffa5 ] || fail_now "probe device type is ${probe_type:-missing}, not BQ28Z610 0xffa5"
    [ "$errors" = 0 ] || fail_now "identity snapshot has errors=$errors"
    [ "$fw" = UNAVAILABLE_ZERO_WRITE_POLICY ] || fail_now "fw_version policy marker missing or fabricated"
    [ "$chem" = UNAVAILABLE_ZERO_WRITE_POLICY ] || fail_now "chemistry policy marker missing or fabricated"
    [ "$design" = UNAVAILABLE_ZERO_WRITE_POLICY ] || fail_now "design_capacity policy marker missing or fabricated"
fi

# Ownership and boot must not have moved during the read window.
capture_cmd post-client-driver 'readlink /sys/bus/i2c/devices/3-0055/driver'
capture_cmd post-boot-id 'cat /proc/sys/kernel/random/boot_id'
capture_cmd post-adapter-runtime 'cat /sys/bus/platform/devices/888000.i2c/power/runtime_status'
post_driver=$(stdout_of post-client-driver)
post_boot=$(stdout_of post-boot-id)
post_pm=$(stdout_of post-adapter-runtime)
[ "$post_boot" = "$BOOT_ID_BEFORE" ] || fail_now "boot ID changed during probe"
[ "$post_driver" = "$DRIVER_BEFORE" ] || fail_now "3-0055 owner changed during probe"
case "$post_pm" in
    active|suspended) ;;
    *) fail_now "888000.i2c runtime PM is ${post_pm:-missing} after probe" ;;
esac

if [ "$STAGE" = a ]; then
    finish PASS_STAGE_A "passive ownership and live telemetry captured; chip identity not proven" 0
fi
finish PASS_STAGE_B "owner-mediated zero-new-write identity snapshot proves functional BQ28Z610 identity" 0
