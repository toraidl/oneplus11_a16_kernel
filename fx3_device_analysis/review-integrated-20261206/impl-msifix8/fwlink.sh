#!/system/bin/sh
# Provide the QCA6390 firmware/config through a writable directory and point the
# kernel's firmware loader at it, instead of masking /odm/firmware with a tmpfs.
#
# Two layouts are required:
#   flat names (amss20.bin ...) for MHI's bare-name firmware load
#   the driver's compile-time ini path
#     wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini
# Without the latter, hdd_context_create()/cfg_parse() fails within 1 ms with
# QDF_STATUS_E_FAILURE, which qdf_status_to_os_return() maps to -EPERM.
FW=/data/local/tmp/fw
rm -rf "$FW"
mkdir -p "$FW/wlan/qca_cld/qca_cld3_wlan" "$FW/wlan/qca_cld/qca6390"

for d in /vendor/firmware_mnt/image/qca6390 /vendor/firmware/wlan/qca_cld/qca6390; do
  for f in "$d"/*; do
    [ -e "$f" ] || continue
    ln -sf "$f" "$FW/$(basename "$f")"
    ln -sf "$f" "$FW/wlan/qca_cld/qca6390/$(basename "$f")"
  done
done
ln -sf /vendor/firmware/wlan/qca_cld/qca6390/WCNSS_qcom_cfg.ini \
       "$FW/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini"
ln -sf /vendor/firmware/wlan/qca_cld/qca6390/wlan_mac.bin \
       "$FW/wlan/qca_cld/qca_cld3_wlan/wlan_mac.bin"
# the real NV MAC lives on persist, which this port has not populated yet
[ -e /mnt/vendor/persist/qca6390/wlan_mac.bin ] || mkdir -p /mnt/vendor/persist/qca6390 2>/dev/null

P=/sys/module/firmware_class/parameters/path
ORIG=$(cat "$P" 2>/dev/null)
case ":$ORIG:" in
  *":$FW:"*) NEW="$ORIG" ;;
  *)         NEW="$FW${ORIG:+:$ORIG}" ;;
esac
if echo -n "$NEW" > "$P" 2>/dev/null; then
  echo "fwpath_param=$(cat "$P")"
else
  echo "fwpath_param_write_failed; falling back to tmpfs on /odm/firmware"
  mount -t tmpfs none /odm/firmware 2>/dev/null
  for f in "$FW"/*; do ln -sf "$f" /odm/firmware/ 2>/dev/null; done
  mkdir -p /odm/firmware/wlan/qca_cld/qca_cld3_wlan
  ln -sf "$FW/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini" /odm/firmware/wlan/qca_cld/qca_cld3_wlan/ 2>/dev/null
fi

echo "flat=$(ls "$FW" | wc -l)"
ls -l "$FW/wlan/qca_cld/qca_cld3_wlan/" "$FW/amss20.bin" 2>&1
