#!/system/bin/sh
# Stock post-mortem collector. Run in STOCK #155 immediately after a
# 5.15 "sleep death", BEFORE the next 5.15 boot (the next boot overwrites
# capture state). Read-only: copies small text evidence to a timestamped
# dir under /data/local/tmp/stock-postmortem-<date>/ and lists it.
# reserve5 itself must be dd'ed + parsed by the coordinator (see guide).

D=/data/local/tmp/stock-postmortem-$(date -u +%FT%TZ)
mkdir -p "$D" 2>/dev/null || exit 1

{
echo "=== stock post-mortem $(date -u +%FT%TZ) ==="
uname -a; cat /proc/sys/kernel/random/boot_id; cat /proc/uptime
echo "--- boot reason props ---"
getprop ro.boot.bootreason
getprop persist.sys.system.abnormalboot
getprop persist.sys.oplus.abnormalreboot_type
getprop persist.sys.oplus.total_abnormalreboot_count
getprop sys.oplus.abnormal_reboot_record
echo "--- cmdline ---"; cat /proc/cmdline; echo
echo "--- pmic pon (if present) ---"
ls /sys/pmic_info/ 2>&1 | head
cat /sys/pmic_info/pon_reason 2>&1 | head -5
echo "--- pstore ---"
ls -l /sys/fs/pstore/ 2>&1
} > "$D/props.txt" 2>&1

# pstore console survives only warm reboots; PS_HOLD hard reset loses DDR.
tar -C /sys/fs/pstore -cf "$D/pstore.tar" . 2>/dev/null
cp /data/debugging/last_kmsg.txt "$D/last_kmsg.txt" 2>/dev/null

# 5.15 FX3 capture logs persist on /data across boots.
cp /data/local/tmp/fx3log/heartbeat.log "$D/heartbeat.log" 2>/dev/null
cp /data/local/tmp/fx3log/boot.txt "$D/boot.txt" 2>/dev/null
cp /data/local/tmp/fx3log/modload.log "$D/modload.log" 2>/dev/null
tail -c 4000000 /data/local/tmp/fx3log/kmsg.txt > "$D/kmsg-tail.txt" 2>/dev/null

echo "--- dropbox/tombstones (names only) ---" > "$D/crashes.txt" 2>&1
ls -lt /data/system/dropbox/ 2>&1 | head -20 >> "$D/crashes.txt"
ls -lt /data/tombstones/ 2>&1 | head -20 >> "$D/crashes.txt"

dmesg 2>/dev/null | grep -aiE "PMIC|PON|PS_HOLD|HARD RESET|watchdog|panic" | tail -30 > "$D/stock-dmesg-pon.txt" 2>&1

echo "collected: $D"
ls -l "$D"
