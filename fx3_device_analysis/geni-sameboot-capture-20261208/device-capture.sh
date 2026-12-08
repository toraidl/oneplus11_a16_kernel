#!/system/bin/sh
# Stream through adb shell -T. All paths and commands are fixed; stdout is evidence.
# Arguments: arm, expected boot ID or '-', expected slot or '-'.
set -u
arm=$1
expected_boot=$2
expected_slot=$3
status_prefix=FX3_GENI_V1
sys_dt=/sys/firmware/devicetree/base

record() {
    printf '%s\tVALUE\t%s\t%s\n' "$status_prefix" "$1" "$2"
}

block() {
    label=$1
    shift
    printf '%s\tBEGIN\t%s\n' "$status_prefix" "$label"
    "$@" 2>&1
    rc=$?
    printf '\n%s\tEND\t%s\t%d\n' "$status_prefix" "$label" "$rc"
}

stop() {
    record stop "$1"
    exit 20
}

# PEDM00 is not an A/B device: ro.boot.slot_suffix is empty and there are no
# _a/_b by-name partitions. Normalise that to "aonly" only when both non-A/B
# discriminators agree; otherwise keep the datum unreadable.
slot_value() {
    s=$(getprop ro.boot.slot_suffix)
    if [ -n "$s" ]; then printf '%s' "$s"; return 0; fi
    ab=$(getprop ro.build.ab_update)
    parts=$(ab_parts)
    if [ -z "$ab" ] && [ "$parts" = 0 ]; then printf 'aonly'; else printf '?'; fi
}

ab_parts() {
    n=0
    for p in /dev/block/by-name/*_a /dev/block/by-name/*_b; do
        if [ -e "$p" ] || [ -L "$p" ]; then n=$((n + 1)); fi
    done
    printf '%s' "$n"
}

identity() {
    id_tag=$1
    record "$id_tag/boot_id" "$(cat /proc/sys/kernel/random/boot_id)"
    record "$id_tag/slot" "$(slot_value)"
    record "$id_tag/kernel" "$(uname -r)"
    record "$id_tag/model" "$(getprop ro.product.model)"
    record "$id_tag/device" "$(getprop ro.product.device)"
    record "$id_tag/serial" "$(getprop ro.serialno)"
    record "$id_tag/uid" "$(id -u)"
    record "$id_tag/selinux" "$(getenforce)"
    record "$id_tag/boot_completed" "$(getprop sys.boot_completed)"
    record "$id_tag/dtb_prop" "$(getprop ro.boot.dtb_idx)"
    record "$id_tag/dtbo_prop" "$(getprop ro.boot.dtbo_idx)"
    block "$id_tag/uptime" cat /proc/uptime
}

dt_property() {
    label=$1
    file=$2
    block "$label" od -An -v -tx1 "$file"
}

dt_node() {
    dt_node_key=$1
    shift
    block "dt$dt_node_key/directory" ls -ld "$sys_dt$dt_node_key"
    for prop in "$@"; do
        dt_property "dt$dt_node_key/$prop" "$sys_dt$dt_node_key/$prop"
    done
}

list_links() {
    for path in "$1"/supplier:* "$1"/consumer:*; do
        if [ -L "$path" ]; then
            target=$(readlink -f "$path") || return 1
            printf '%s\t%s\n' "${path##*/}" "$target"
            for prop in status auto_remove_on runtime_pm; do
                candidate="/sys/class/devlink/${target##*/}/$prop"
                if [ -r "$candidate" ]; then
                    printf '  %s=' "$prop"
                    cat "$candidate"
                fi
            done
        fi
    done
    return 0
}

device_meta() {
    key=$1
    entry=$2
    block "$key/directory" ls -ld "$entry"
    block "$key/children" ls -la "$entry/"
    block "$key/driver_stat" ls -ld "$entry/driver"
    for link in driver of_node subsystem; do
        block "$key/$link" readlink "$entry/$link"
    done
    for attr in uevent modalias name waiting_for_supplier driver_override resource irq; do
        block "$key/$attr" cat "$entry/$attr"
    done
    block "$key/fw_devlink" list_links "$entry"
}

pm() {
    # pm_tag/pm_entry, never "tag": a bare assignment here silently rewrote the
    # caller's snapshot prefix and mis-keyed the second controller
    # (p0/888000/994000/... in run 20261208T1112Z).
    pm_tag=$1
    pm_entry=$2
    for attr in runtime_status runtime_usage runtime_active_kids runtime_enabled \
        runtime_active_time runtime_suspended_time control autosuspend_delay_ms; do
        block "$pm_tag/$attr" cat "$pm_entry/power/$attr"
    done
}

adapter_record() {
    addr=$1
    controller=$2
    for adapter in /sys/bus/i2c/devices/i2c-*; do
        [ -e "$adapter" ] || continue
        real=$(readlink -f "$adapter") || continue
        case "$real" in
            "$controller"/*) ;;
            *) continue ;;
        esac
        name=${adapter##*/}
        adapter_num=${name#i2c-}
        case "$adapter_num" in ''|*[!0-9]*) continue ;; esac
        record "$addr/adapter" "$name"
        record "$addr/$name/resolved" "$real"
        device_meta "$addr/$name" "$adapter"
        case "$addr" in
            888000) clients='000a 0055 0068' ;;
            994000) clients='005c 0019' ;;
        esac
        for client_addr in $clients; do
            client="/sys/bus/i2c/devices/$adapter_num-$client_addr"
            key="$addr/$name/$client_addr"
            block "$key/path" ls -ld "$client"
            if [ -e "$client" ]; then
                record "$key/resolved" "$(readlink -f "$client")"
                device_meta "$key" "$client"
            fi
        done
    done
}

pm_snapshot() {
    snap_tag=$1
    block "$snap_tag/uptime" cat /proc/uptime
    block "$snap_tag/interrupts" cat /proc/interrupts
    for mmio in 888000 994000; do
        dev="/sys/bus/platform/devices/$mmio.i2c"
        block "$snap_tag/$mmio/driver" readlink "$dev/driver"
        pm "$snap_tag/$mmio" "$dev"
    done
}

boot=$(cat /proc/sys/kernel/random/boot_id) || stop boot_id_unreadable
slot=$(slot_value)
[ -n "$boot" ] || stop boot_id_empty
record "detect/ab_update" "$(getprop ro.build.ab_update)"
record "detect/ab_partitions" "$(ab_parts)"
case "$slot" in _a|_b|aonly) ;; *) stop slot_unreadable ;; esac
[ "$expected_boot" = - ] || [ "$expected_boot" = "$boot" ] || stop wrong_boot_id
[ "$expected_slot" = - ] || [ "$expected_slot" = "$slot" ] || stop wrong_slot
[ "$(uname -r)" = 5.15.197-o-g5f6c469e916c-dirty ] || stop wrong_kernel
[ "$(getprop ro.product.model)" = PEDM00 ] || stop wrong_model
[ "$(getprop ro.product.device)" = OP4E5D ] || stop wrong_product_device
[ "$(getprop ro.serialno)" = 7f95dee9 ] || stop wrong_serial
[ "$(getenforce)" = Enforcing ] || stop not_enforcing
[ "$(getprop sys.boot_completed)" = 1 ] || stop incomplete_boot
case "$arm:$(id -u)" in S:2000|P:0) ;; *) stop wrong_shell_uid ;; esac
identity start
block "identity/context" id -Z
block "identity/cmdline" cat /proc/cmdline
block "identity/bootconfig" cat /proc/bootconfig
block "identity/version" cat /proc/version
block "identity/mounts" cat /proc/mounts
block "identity/dmesg_restrict" cat /proc/sys/kernel/dmesg_restrict

for mmio in 888000 994000; do
    dev="/sys/bus/platform/devices/$mmio.i2c"
    block "$mmio/path" readlink -f "$dev"
    device_meta "$mmio/controller" "$dev"
    controller=$(readlink -f "$dev") || controller=
    if [ -n "$controller" ] && [ -d "$dev" ]; then
        adapter_record "$mmio" "$controller"
    fi
    node="/soc/i2c@$mmio"
    dt_node "$node" status compatible reg clock-names clocks clock-frequency \
        qcom,wrapper-core interrupts interrupt-parent pinctrl-names pinctrl-0 \
        pinctrl-1 pinctrl-2 pinctrl-3 dmas dma-names operating-points-v2 \
        opp-table interconnects interconnect-names power-domains
    if [ "$mmio" = 888000 ]; then
        names='rk826_fastcg@0a bq27541-battery@55 da9313-divider@68'
    else
        names='mp2650-charger@5c chgpump-charger@19'
    fi
    for name in $names; do
        dt_node "$node/$name" status compatible reg qcom,batt_bq28z610
    done
done
dt_node / interrupt-parent
dt_node /soc interrupt-parent
for node in /soc/qcom,gcc@100000 /soc/interrupt-controller@17a00000 \
    /soc/qcom,qupv3_0_geni_se@9c0000 /soc/qcom,qupv3_2_geni_se@8c0000 \
    /soc/pinctrl@f000000/qupv3_se5_i2c_pins/qupv3_se5_i2c_active \
    /soc/pinctrl@f000000/qupv3_se5_i2c_pins/qupv3_se5_i2c_sleep \
    /soc/pinctrl@f000000/qupv3_se16_i2c_pins/qupv3_se16_i2c_active \
    /soc/pinctrl@f000000/qupv3_se16_i2c_pins/qupv3_se16_i2c_sleep; do
    dt_node "$node" phandle linux,phandle status compatible
done
if [ "$arm" = S ]; then
    block "kernel/dmesg" dmesg
    block "kernel/modules" cat /proc/modules
    block "kernel/deferred" cat /sys/kernel/debug/devices_deferred
    block "platform/smb5/driver_path" ls -l /sys/bus/platform/devices/*qpnp-smb5/driver
    block "platform/geni/bind_nodes" ls -ld /sys/bus/platform/drivers/geni_i2c/bind /sys/bus/platform/drivers/geni_i2c/unbind
    pm_snapshot s0
    sleep 2
    pm_snapshot s1
else
    block "kernel/dmesg" dmesg
    block "kernel/modules" cat /proc/modules
    block "kernel/deferred" cat /sys/kernel/debug/devices_deferred
    block "kernel/pstore_listing" ls -la /sys/fs/pstore
    block "platform/smb5/driver_path" ls -l /sys/bus/platform/devices/*qpnp-smb5/driver
    # awk field references must reach awk literally.
    # shellcheck disable=SC2016
    block "kernel/geni_symbols" awk '$3 ~ /^(geni_i2c|geni_se|gpi_)|^__initcall.*geni_i2c/ {print $2, $3, $4}' /proc/kallsyms
    pm_snapshot p0
    for debug in /sys/kernel/debug/pinctrl/*f000000*/pinmux-pins \
        /sys/kernel/debug/pinctrl/pinctrl-handles; do
        block "resources/pinctrl:$debug" cat "$debug"
    done
    for clk in gcc_qupv3_wrap2_s2_clk gcc_qupv3_wrap_2_m_ahb_clk \
        gcc_qupv3_wrap_2_s_ahb_clk gcc_qupv3_wrap0_s5_clk \
        gcc_qupv3_wrap_0_m_ahb_clk gcc_qupv3_wrap_0_s_ahb_clk; do
        for metric in clk_prepare_count clk_enable_count; do
            block "resources/$clk/$metric" cat "/sys/kernel/debug/clk/$clk/$metric"
        done
    done
    block "resources/icc" cat /sys/kernel/debug/interconnect/interconnect_summary
    block "resources/opp_index" ls -la /sys/kernel/debug/opp
    block "resources/dmaengine" cat /sys/kernel/debug/dmaengine/summary
    sleep 2
    pm_snapshot p1
fi
block "kernel/dmesg_end" dmesg
identity end
[ "$(cat /proc/sys/kernel/random/boot_id)" = "$boot" ] || stop boot_id_changed
[ "$(slot_value)" = "$slot" ] || stop slot_changed
record "done" "$arm"
