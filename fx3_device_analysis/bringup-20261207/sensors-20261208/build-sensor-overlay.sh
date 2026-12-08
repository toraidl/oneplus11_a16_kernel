#!/bin/sh
# Offline syntax/build check for the fallback overlay.  This does not flash or
# modify the device and is not a recommended boot51 fix; see ANALYSIS.md.
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
DTC=${DTC:-/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/scripts/dtc/dtc}
[ -x "$DTC" ] || DTC=dtc
SRC="$HERE/dt/oplus-sensor-devinfo-fallback-overlay.dts"
OUT="$HERE/dt/oplus-sensor-devinfo-fallback-overlay.dtbo"
"$DTC" -@ -I dts -O dtb -o "$OUT" "$SRC"
"$DTC" -I dtb -O dts -o "$HERE/dt/oplus-sensor-devinfo-fallback-overlay.readback.dts" "$OUT"
printf 'built %s\n' "$OUT"
sha256sum "$SRC" "$OUT"
