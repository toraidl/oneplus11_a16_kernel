#!/bin/sh
# Read-only live verification for boot-integrated-29-sensors.img on PEDM00
# serial 7f95dee9.  NOT executed by the packaging step; run it by hand after
# the reviewed boot image is in place.
#
#   ./live-test-boot29.sh            # prints markers + expected values
#
# The script never writes to the device.  Rollback image:
#   boot-28-enforcing  sha256 802db247a7b23a16d6d40e386b0aad2a139d076d7ba402e0514ef45619b3857d
set -u

SERIAL="${SERIAL:-7f95dee9}"
A="adb -s $SERIAL"
EXPECT_IMG="0aa30e7934a2fd1c34d2f28f2340f9d0cffc24d264cee9365b49301370920d3d"

say() { printf '\n=== %s ===\n' "$1"; }
sh_() { $A shell "$1"; }

$A wait-for-device
sh_ 'getprop sys.boot_completed; getprop ro.boot.slot_suffix'

say "BOOT DIGEST (expect $EXPECT_IMG)"
sh_ 'sha256sum /dev/block/by-name/boot$(getprop ro.boot.slot_suffix) 2>/dev/null || \
     sha256sum /dev/block/bootdevice/by-name/boot'

say "DT PROPERTY (expect both files; slpi file size 0)"
sh_ 'ls -l /proc/device-tree/soc/qcom,msm_fastrpc/ | grep fastrpc'

say "FASTRPC PDR: registration + PD up (expect slpi/sensor_pd lines)"
sh_ 'dmesg | grep -E "adsprpc:.*(pdr_add_lookup|fastrpc_pdr_cb|ispdup)" | tail -20'

say "FASTRPC PDR: failure signature (expect nothing for slpi/sensor_pd)"
sh_ 'dmesg | grep -E "pdr_locate|service lookup" | grep -i sensor | tail -10'

say "SSCRPCD (expect no fastrpc_check_pd_status; rpc fd open)"
sh_ 'for p in $(pidof sscrpcd); do echo "$p $(cat /proc/$p/wchan)"; done'
sh_ 'ls -l /proc/$(pidof -s sscrpcd)/fd 2>/dev/null | grep -Ei "rpc|sensor"'

say "REMOTEPROCS (expect lpass, ssc, turing all running)"
sh_ 'for r in /sys/class/remoteproc/remoteproc*; do echo "$r -> $(cat $r/state)"; done'

say "SENSORSERVICE (expect a populated list)"
sh_ 'dumpsys sensorservice | head -60'

say "DISPLAY LIGHT SENSOR (expect mLightSensor non-null, mAmbientLux >= 0)"
sh_ 'dumpsys display | grep -E "mLightSensor|mRegisteredLightSensor|mAmbientLux" | head -20'

say "SENSOR HAL / SSC LOGS (expect no new sns_client / qmi failures)"
sh_ 'logcat -d -b all | grep -iE "sensors\.qti|sscrpcd|multihal|sns_client|libssc" | tail -40'

say "SELINUX (expect no sensor/fastrpc avc denials)"
sh_ 'dmesg | grep avc | grep -iE "sensor|fastrpc|sdsprpc|ssc" | tail -20'

say "REGRESSION SPOT CHECK (audio, battery, wifi)"
sh_ 'dumpsys media.audio_flinger 2>/dev/null | head -5'
sh_ 'dumpsys battery | grep -E "level|status|present"'
sh_ 'ip -brief addr show wlan0 2>/dev/null'

say "DONE"
cat <<'NOTE'
Pass criteria
  * DT: qcom,fastrpc-slpi-sensors-pdr present alongside the adsp property.
  * dmesg: "pdr_add_lookup enabled ... (sensors_pdr_sdsprpc, msm/slpi/sensor_pd)"
           then "fastrpc_pdr_cb: msm/slpi/sensor_pd (sensors_pdr_sdsprpc) is up for PDR on dsps".
  * sscrpcd: wchan is NOT fastrpc_check_pd_status.
  * dumpsys sensorservice lists sensors; mLightSensor non-null; mAmbientLux chages with light.
  * No new avc denials; remoteproc0/1/2 running; audio/battery/wifi unchanged.

If sensors stay empty while the PDR "is up" line is present, capture:
  dmesg | grep -E "adsprpc|pdr|fastrpc|sdsprpc" 
  for p in $(pidof sscrpcd); do cat /proc/$p/wchan; done
  dumpsys sensorservice
and revert the boot partition to boot-28.
NOTE
