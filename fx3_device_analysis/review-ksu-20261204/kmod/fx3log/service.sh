#!/system/bin/sh
# KSU runs this in late_start, as root. Start the capture once per boot.
D=/data/adb/fx3log
[ -x "$D/capture.sh" ] || exit 0
if ! pidof -s sh >/dev/null 2>&1 || ! pgrep -f "fx3log/capture.sh" >/dev/null 2>&1; then
  nohup "$D/capture.sh" >/dev/null 2>&1 &
fi
