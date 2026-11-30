#!/bin/bash
# Read-only stock USB speed/control check. Does not reboot, flash or write.
# usage: stock_usb_speed.sh [output-file]
SER=7f95dee9
OUT=${1:-/tmp/stock-usb-speed.txt}
mkdir -p "$(dirname "$OUT")"
{
  echo "== $(date '+%Y-%m-%d %H:%M:%S%z')"
  echo "-- adb devices"
  adb devices -l 2>&1
  echo "-- stock identity"
  adb -s "$SER" shell 'getprop ro.product.model; getprop ro.build.version.release; getprop sys.boot_completed; getprop sys.usb.config; getprop sys.usb.state' 2>&1
  echo "-- lsusb -t"
  lsusb -t 2>&1
  echo "-- 22d9 sysfs"
  for usbdev in /sys/bus/usb/devices/*; do
    [ -r "$usbdev/idVendor" ] && [ -r "$usbdev/idProduct" ] || continue
    vid=$(cat "$usbdev/idVendor" 2>/dev/null | tr '[:upper:]' '[:lower:]')
    pid=$(cat "$usbdev/idProduct" 2>/dev/null | tr '[:upper:]' '[:lower:]')
    [ "$vid" = "22d9" ] || continue
    printf '%s %s:%s busnum=%s devnum=%s speed=%s version=%s\n' \
      "$usbdev" "$vid" "$pid" \
      "$(cat "$usbdev/busnum" 2>/dev/null)" \
      "$(cat "$usbdev/devnum" 2>/dev/null)" \
      "$(cat "$usbdev/speed" 2>/dev/null)" \
      "$(cat "$usbdev/version" 2>/dev/null)"
  done
} | tee "$OUT"

speed=$(awk '/22d9:/{for(i=1;i<=NF;i++) if($i ~ /^speed=/) {sub("speed=","",$i); print $i}}' "$OUT" | tail -1)
if [ "$speed" = "5000" ] || [ "$speed" = "10000" ]; then
  echo "PASS stock USB speed=$speed"
  exit 0
fi
echo "HS_OR_UNKNOWN stock USB speed=${speed:-unknown} (need USB3 cable / SS mode)"
exit 2
