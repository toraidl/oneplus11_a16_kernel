#!/vendor/bin/sh
# The 4.19 vendor driver uses qca_cld3_qca6390 or qca_cld3_qca6490.
# Only the vendored 5.15 driver registers this exact module name.
for attempt in 1 2 3 4 5 6 7 8 9 10 11 12; do
    if [ -d /sys/module/qca_cld3_wlan ] && [ -d /sys/class/net/wlan0 ]; then
        if [ ! -e /dev/wlan ]; then
            /vendor/bin/setprop vendor.wlan.fx3_compat_ready 1
        fi
        exit
    fi
    sleep 1
done
exit 1
