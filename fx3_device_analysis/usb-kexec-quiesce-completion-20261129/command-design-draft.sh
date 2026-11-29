#!/bin/sh
# DRAFT ONLY — NOT RUN, NOT BUILT INTO ANY INIT, NO DEVICE ACTION AUTHORIZED HERE.
# This is a shell-shaped design sketch for a future freestanding-init implementation.
# It uses only configfs/sysfs/kmsg normal APIs. It does not use ADB, fastboot,
# raw MMIO, parent/child driver unbind, module unload, or manual clock/reset/regulator.

G=/sys/kernel/config/usb_gadget/g515acc
UDC=/sys/class/udc/a600000.dwc3
GLUE=/sys/bus/platform/devices/a600000.ssusb
CORE=/sys/bus/platform/devices/a600000.dwc3

kmark() {
    # In the real init this is the existing FX3DIAG/FX3ISO /dev/kmsg writer.
    echo "FX3DIAG: USB-QUIESCE $*" > /dev/kmsg
}

read_exact() {
    # $1 path, $2 exact expected contents without trailing newline
    [ "$(cat "$1" 2>/dev/null)" = "$2" ]
}

wait_exact() {
    # $1 path, $2 expected, $3 decisecond budget, $4 label
    i=0
    while [ "$i" -lt "$3" ]; do
        if read_exact "$1" "$2"; then
            kmark "step=$4 result=pass path=$1 value=$2"
            return 0
        fi
        # 100 ms; real init uses nanosleep syscall, not usleep dependency
        usleep 100000 2>/dev/null || sleep 1
        i=$((i + 1))
    done
    kmark "step=$4 result=timeout path=$1 actual=$(cat "$1" 2>/dev/null)"
    return 1
}

fail_closed_no_kexec() {
    kmark "result=FAIL_CLOSED reason=$1 action=no_kexec_use_existing_restart_fallback"
    # Real init must not execute reboot(LINUX_REBOOT_CMD_KEXEC) after this point.
    # It should log diagnostics and follow the existing non-kexec RESTART/watchdog path.
    exit 1
}

kmark "step=begin note=acm_acceptance_finished_host_traffic_stopped"

# 0. Optional: pre-stage reader with kexec_file_load before quiesce. This shell
# sketch cannot express the syscall usefully; the C init should already have
# kfd/iffd/cmdline ready so the post-gate jump window is minimal.

# 1. configfs gadget unbind. "none" is explicitly accepted by configfs.
kmark "step=udc_unbind action=write_none"
echo none > "$G/UDC" || fail_closed_no_kexec udc_unbind_write_rc
[ -z "$(cat "$G/UDC" 2>/dev/null)" ] || fail_closed_no_kexec udc_configfs_readback_not_empty
[ -z "$(cat "$UDC/function" 2>/dev/null)" ] || fail_closed_no_kexec udc_function_not_empty
read_exact "$UDC/state" "not attached" || fail_closed_no_kexec udc_state_not_not_attached
kmark "step=udc_unbind result=pass state=not_attached function=empty"

# 2. Parent glue mode none. This is the msm-dwc3 glue sysfs mode, not the child
# usb_role_switch. A successful write only queues state-machine work; it is not
# yet a completion gate.
kmark "step=mode_none action=write"
echo none > "$GLUE/mode" || fail_closed_no_kexec mode_write_rc
read_exact "$GLUE/mode" "none" || fail_closed_no_kexec mode_readback_not_none
kmark "step=mode_none result=write_pass note=completion_not_proven"

# 3. Bounded runtime-PM/LPM gate. 50 x 100 ms = 5 s per attribute in this sketch.
# The final validator must also inspect kmsg ordering: role-none request before
# "DWC3 in low power mode", and no abnormal markers listed in quiesce-analysis.json.
wait_exact "$CORE/power/runtime_status" suspended 50 core_runtime || fail_closed_no_kexec core_not_suspended
wait_exact "$GLUE/power/runtime_status" suspended 50 glue_runtime || fail_closed_no_kexec glue_not_suspended
kmark "step=runtime_lpm result=pass note=kmsg_order_validation_required"

# 4. Late rearm blocker. Do not write this before step 3 passes, because the
# kernel implementation waits while WAIT_FOR_LPM with no timeout. This is a
# race reducer, not an atomic proof.
kmark "step=dynamic_disable action=write1"
echo 1 > "$GLUE/dynamic_disable" || fail_closed_no_kexec dynamic_disable_write_rc
kmark "step=dynamic_disable result=write_pass note=race_reducer_not_proof"

# 5. Final immediate recheck. If any state flipped, treat it as rearm/uncertain
# and do not kexec. Host-side watcher must separately confirm ACM disappearance
# before reader 22d9:2767 appears.
read_exact "$UDC/state" "not attached" || fail_closed_no_kexec final_udc_state
[ -z "$(cat "$UDC/function" 2>/dev/null)" ] || fail_closed_no_kexec final_udc_function
read_exact "$GLUE/mode" "none" || fail_closed_no_kexec final_mode_not_none
read_exact "$CORE/power/runtime_status" "suspended" || fail_closed_no_kexec final_core_active
read_exact "$GLUE/power/runtime_status" "suspended" || fail_closed_no_kexec final_glue_active

kmark "result=PASS_ATTESTED note=normal_api_attestation_not_strict_dma_proof"
# ONLY after this point may the future C init invoke reboot(LINUX_REBOOT_CMD_KEXEC).
# This draft intentionally stops here and performs no reboot.
