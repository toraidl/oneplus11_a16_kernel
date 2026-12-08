#!/system/bin/sh
# Find X3 (PEDM00, 5.15.197) - deploy oplus_sensor4.ko
#
# The stock oplus_sensor.ko is loaded at "on post-fs" by fx3_input_modules and
# is [permanent] (no module_exit), so it cannot be unloaded at runtime.  This
# script keeps it loaded but unbinds its platform driver, then binds the renamed
# oplus_sensor4 driver (SOURCE_NUM 3 + pad_als proc init) from this module.
# The OPLUS sensor HALs are restarted so they read the new /proc/sensor nodes.

MODDIR=${0%/*}
LOG=/data/local/tmp/fx3-sensor-num3.log
exec >>"$LOG" 2>&1
echo "=== $(date) post-fs-data start ==="

# Wait for the stock driver to be present (vendor_modprobe runs at post-fs).
i=0
while [ "$i" -lt 20 ]; do
    [ -e /sys/bus/platform/drivers/sensor_devinfo/soc:oplus_sensor ] && break
    sleep 1
    i=$((i + 1))
done

# Unbind whichever oplus devinfo driver is currently bound.
for d in sensor_devinfo sensor_devinf3 sensor_devinf4; do
    if [ -e "/sys/bus/platform/drivers/$d/soc:oplus_sensor" ]; then
        echo "unbind $d"
        echo soc:oplus_sensor > "/sys/bus/platform/drivers/$d/unbind"
    fi
done

insmod "$MODDIR/oplus_sensor4.ko"
rc=$?
echo "insmod rc=$rc"
if [ "$rc" -ne 0 ]; then
    # Roll back: rebind the stock driver so sensors keep working.
    for d in sensor_devinfo sensor_devinf3; do
        if [ -d "/sys/bus/platform/drivers/$d" ]; then
            if echo soc:oplus_sensor > "/sys/bus/platform/drivers/$d/bind" 2>/dev/null; then
                echo "rollback bound $d"
                break
            fi
        fi
    done
    exit 0
fi

# Let the OPLUS HALs pick up the new /proc/sensor nodes.
setprop ctl.restart vendor.oplusSensor-1-0
setprop ctl.restart oplus_sensor_fb
echo "=== done ==="
