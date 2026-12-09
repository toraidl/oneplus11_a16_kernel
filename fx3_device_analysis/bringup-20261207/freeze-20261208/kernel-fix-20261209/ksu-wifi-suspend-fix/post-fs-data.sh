#!/system/bin/sh
# Find X3 (PEDM00, 5.15.197) - Bind-mount patched WCNSS_qcom_cfg.ini
# (gEnableLpassSupport=0, gSuspendMode=1) at post-fs-data BEFORE fx3_wlan_module
# loads qca_cld3_wlan.ko. The bind source lives on /data (adb_data_file label);
# kernel firmware loading requires vendor_firmware_file, so relabel after mount.
MODDIR=${0%/*}
SRC="$MODDIR/system/vendor/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini"
DST="/vendor/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini"
if [ -f "$SRC" ] && [ -f "$DST" ]; then
    mount --bind "$SRC" "$DST"
    chcon u:object_r:vendor_firmware_file:s0 "$DST" 2>/dev/null
fi
