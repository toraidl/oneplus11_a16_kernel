#!/system/bin/sh
# Expose the QCA6390 firmware/config to the driver through /odm/firmware, one of
# the firmware_class search paths. Two layouts are needed:
#  - flat names  (amss20.bin ...)                  for MHI's bare-name firmware load
#  - the driver's compile-time ini path
#      wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini
#    which is what hdd_context_create()/cfg_parse() opens; missing it makes the
#    host probe fail with QDF_STATUS_E_FAILURE (mapped to -EPERM) in ~1 ms.
mount -t tmpfs none /odm/firmware 2>/dev/null || echo mount_failed

link() { [ -e "$1" ] || { echo "missing $1"; return; }; ln -sf "$1" "$2"; }

# flat layout
for d in /vendor/firmware_mnt/image/qca6390 /vendor/firmware/wlan/qca_cld/qca6390; do
  for f in "$d"/*; do
    [ -e "$f" ] || continue
    ln -sf "$f" "/odm/firmware/$(basename "$f")"
  done
done

# the driver's hardcoded ini path
mkdir -p /odm/firmware/wlan/qca_cld/qca_cld3_wlan
link /vendor/firmware/wlan/qca_cld/qca6390/WCNSS_qcom_cfg.ini \
     /odm/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini
link /vendor/firmware/wlan/qca_cld/qca6390/wlan_mac.bin \
     /odm/firmware/wlan/qca_cld/qca_cld3_wlan/wlan_mac.bin

# the per-chip layout as well
mkdir -p /odm/firmware/wlan/qca_cld/qca6390
for f in /vendor/firmware/wlan/qca_cld/qca6390/*; do
  [ -e "$f" ] || continue
  ln -sf "$f" "/odm/firmware/wlan/qca_cld/qca6390/$(basename "$f")"
done

echo "flat=$(ls /odm/firmware | wc -l)"
ls -l /odm/firmware/wlan/qca_cld/qca_cld3_wlan/
ls -l /odm/firmware/amss20.bin 2>&1 | tail -1
