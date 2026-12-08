#!/system/bin/sh
# Find X3 (PEDM00, 5.15.197) - Prevent s2idle sleep-death until QCA6390 WoW
# suspend (NETDEV WATCHDOG / ll_stats target hang) and hs_uart_wakeup (IRQ 453/454)
# 300ms wakeup storm are permanently fixed in vendor modules.
#
# Rollback:
#   rm -f /data/adb/service.d/fx3-s2idle-guard.sh
#   echo fx3_s2idle_guard > /sys/power/wake_unlock

echo fx3_s2idle_guard > /sys/power/wake_lock
