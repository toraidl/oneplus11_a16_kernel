#!/system/bin/sh
# Find X3 (PEDM00, 5.15.197) - deploy bounds-safe oplus_sensor5.ko
#
# Stock oplus_sensor.ko (SOURCE_NUM=2, 5236 B) loads at "on post-fs" and is
# [permanent].  This script runs at "on post-fs-data" (BEFORE "on early-boot"
# starts SLPI), unbinds stock sensor_devinfo, and loads oplus_sensor5.ko
# (SOURCE_NUM=3 + pad_als + SMEM bounds check clamped to smem_size=5236 B so
# all physical sensors s_vector[0..8] are written cleanly with zero SMEM
# overflow).

MODDIR=${0%/*}
LOG=/data/local/tmp/fx3-sensor-num3.log
exec >>"$LOG" 2>&1
echo "=== $(date) post-fs-data start (v2.1 oplus_sensor5) ==="

i=0
while [ "$i" -lt 20 ]; do
    [ -e /sys/bus/platform/drivers/sensor_devinfo/soc:oplus_sensor ] && break
    sleep 1
    i=$((i + 1))
done

for d in sensor_devinfo sensor_devinf3 sensor_devinf4 sensor_devinf5; do
    if [ -e "/sys/bus/platform/drivers/$d/soc:oplus_sensor" ]; then
        echo "unbind $d"
        echo soc:oplus_sensor > "/sys/bus/platform/drivers/$d/unbind"
    fi
done

insmod "$MODDIR/oplus_sensor5.ko"
rc=$?
echo "insmod oplus_sensor5.ko rc=$rc"
if [ "$rc" -ne 0 ]; then
    for d in sensor_devinfo; do
        if [ -d "/sys/bus/platform/drivers/$d" ]; then
            if echo soc:oplus_sensor > "/sys/bus/platform/drivers/$d/bind" 2>/dev/null; then
                echo "rollback bound $d"
                break
            fi
        fi
    done
    exit 0
fi

setprop ctl.restart vendor.oplusSensor-1-0
setprop ctl.restart oplus_sensor_fb
echo "=== done ==="
