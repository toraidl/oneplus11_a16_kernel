#!/system/bin/sh
# KSU runs this early (post-fs-data). Only prepare the directory here; the
# capture itself starts from service.sh once /data is fully usable.
MODDIR=${0%/*}
D=/data/adb/fx3log
mkdir -p "$D"
cp -f "$MODDIR/capture.sh" "$D/capture.sh" 2>/dev/null
chmod 755 "$D/capture.sh" 2>/dev/null
