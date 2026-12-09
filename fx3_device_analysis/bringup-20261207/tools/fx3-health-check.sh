#!/system/bin/sh
# fx3-health-check.sh — Find X3 (PEDM00) 5.15 Modem/RMNET/WiFi Read-Only Health Check
# Strictly read-only: NO svc data, NO stop/start, NO module ops, NO sysctl writes.

TS=$(date +%Y%m%d-%H%M%S 2>/dev/null || echo "unknown")
OUT_DIR="/data/local/tmp/fx3_health"
mkdir -p "$OUT_DIR" 2>/dev/null
OUT_FILE="$OUT_DIR/health-$TS.txt"

FAIL=0
WARN=0

log() { echo "$1" | tee -a "$OUT_FILE"; }
pass() { log "[PASS] $1"; }
warn() { WARN=$((WARN + 1)); log "[WARN] $1"; }
fail() { FAIL=$((FAIL + 1)); log "[FAIL] $1"; }

log "=== FX3 READ-ONLY HEALTH CHECK @ $TS (uptime: $(cat /proc/uptime 2>/dev/null)) ==="

# 1. Basic OS & SELinux
BOOT=$(getprop sys.boot_completed)
ENF=$(getenforce 2>/dev/null)
[ "$BOOT" = "1" ] && pass "boot_completed=1" || fail "boot_completed=$BOOT"
[ "$ENF" = "Enforcing" ] && pass "SELinux=Enforcing" || warn "SELinux=$ENF"

# 2. ESOC & MHI
RPROC3=$(cat /sys/class/remoteproc/remoteproc3/state 2>/dev/null)
MHI_CNT=$(ls /sys/bus/mhi/devices/ 2>/dev/null | wc -l | tr -d ' ')
[ "$RPROC3" = "running" ] && pass "remoteproc3(esoc0)=running" || fail "remoteproc3(esoc0)=$RPROC3"
if [ "${MHI_CNT:-0}" -ge 28 ] && [ -e /sys/bus/mhi/devices/mhi1_IP_HW0 ] && [ -e /sys/bus/mhi/devices/mhi1_RMNET_CTL ]; then
    pass "MHI_devices=$MHI_CNT (IP_HW0 + RMNET_CTL present)"
else
    fail "MHI_devices=$MHI_CNT (missing IP_HW0 or RMNET_CTL)"
fi

# 3. Baseband / SIM / qcrild init lock
BB=$(getprop gsm.version.baseband)
SIM=$(getprop gsm.sim.state)
LOCK=$(getprop vendor.radio.qcril_pre_init_lock_held)
[ "$LOCK" = "0" ] && pass "qcril_pre_init_lock_held=0" || fail "qcril_pre_init_lock_held=$LOCK"
echo "$BB" | grep -q "Q_V1_P14" && pass "baseband=$BB" || fail "baseband=$BB"
echo "$SIM" | grep -qE "LOADED|READY" && pass "sim.state=$SIM" || fail "sim.state=$SIM"

# 4. RMNET & MHI UL ring backlog check (catches 512-TRE silent stall!)
if ip link show rmnet_mhi0 >/dev/null 2>&1; then
    QDISC=$(tc -s qdisc show dev rmnet_mhi0 2>/dev/null | tr '\n' ' ')
    BACKLOG=$(echo "$QDISC" | sed -n 's/.*backlog [0-9]*b \([0-9]*\)p.*/\1/p')
    DROPPED=$(echo "$QDISC" | sed -n 's/.*dropped \([0-9]*\).*/\1/p')
    RM_TX=$(awk '/^[[:space:]]*rmnet_mhi0:/{print $11}' /proc/net/dev)
    D2_TX=$(awk '/^[[:space:]]*rmnet_data2:/{print $11}' /proc/net/dev)
    D2_RX=$(awk '/^[[:space:]]*rmnet_data2:/{print $3}' /proc/net/dev)
    if [ "${BACKLOG:-0}" -eq 0 ] && [ "${DROPPED:-0}" -eq 0 ]; then
        pass "rmnet_mhi0 qdisc healthy (backlog=0p dropped=0 mhi_tx=${RM_TX:-0} data2_tx=${D2_TX:-0} data2_rx=${D2_RX:-0})"
    else
        fail "rmnet_mhi0 UL STALL/DROP (backlog=${BACKLOG:-?}p dropped=${DROPPED:-?} mhi_tx=${RM_TX:-0} data2_tx=${D2_TX:-0} data2_rx=${D2_RX:-0})"
    fi
else
    fail "rmnet_mhi0 missing"
fi

# 5. QMAP debugfs stats (Stage1b+ only; stub has no debugfs)
if [ -r /sys/kernel/debug/fx3_rmnet_ctl/stats ]; then
    STATS=$(cat /sys/kernel/debug/fx3_rmnet_ctl/stats | tr '\n' ' ')
    log "[INFO] fx3_rmnet_ctl/stats: $STATS"
    FB=$(echo "$STATS" | sed -n 's/.*tx_ctl_fallback[=: ]*\([0-9]*\).*/\1/p')
    RST=$(echo "$STATS" | sed -n 's/.*in_reset[=: ]*\([0-9]*\).*/\1/p')
    [ "${FB:-0}" -eq 0 ] && pass "qmap tx_ctl_fallback=0" || fail "qmap tx_ctl_fallback=$FB"
    [ "${RST:-0}" -eq 0 ] && pass "qmap in_reset=0" || fail "qmap in_reset=$RST"
else
    warn "fx3_rmnet_ctl/stats absent (stub module or debugfs unmounted)"
fi

# 6. Radio log fatal markers (WDS rc=-3 / 0xffff / DATA_STALL / 90s timer)
RADIO_ERR=$(logcat -b radio -d 2>/dev/null | grep -cE "qmi_client_send_msg_sync returns : -3|DataCallTimerExpiredMessage|reason=DATA_STALL|PENDING_TEAR_DOWN_ALL|respErr=5 cid=-1")
[ "${RADIO_ERR:-0}" -eq 0 ] && pass "radio_fatal_markers=0" || fail "radio_fatal_markers=$RADIO_ERR (check WDS rc=-3 / DATA_STALL / 0xffff)"

# 7. dmesg fatal markers (mdm_errfatal / vote drop / warm-SSR -25)
DMESG_ERR=$(dmesg 2>/dev/null | grep -cE "mdm sent errfatal interrupt|esoc0: power-up vote dropped|Recovery failed: -25|rproc_boot failed: -5")
[ "${DMESG_ERR:-0}" -eq 0 ] && pass "dmesg_modem_fatal=0" || fail "dmesg_modem_fatal=$DMESG_ERR"

# 8. WiFi invariants (factory b6adc329 + stock ini SELinux + /dev/wlan)
QCA_SHA=$(sha256sum /vendor/lib/modules/5.15/qca_cld3_wlan.ko 2>/dev/null | awk '{print $1}')
INI="/vendor/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini"
INI_CTX=$(ls -Z "$INI" 2>/dev/null | awk '{print $1}')
echo "$QCA_SHA" | grep -q "^b6adc329" && pass "qca_cld3_wlan=factory(b6adc329)" || warn "qca_cld3_wlan_sha=$QCA_SHA"
echo "$INI_CTX" | grep -q "vendor_firmware_file" && pass "WCNSS_ini_ctx=$INI_CTX" || fail "WCNSS_ini_ctx=$INI_CTX"
[ -L /dev/wlan ] && pass "/dev/wlan symlink present" || fail "/dev/wlan missing"

# 9. Module identity summary
log "[INFO] module_hashes:"
sha256sum /vendor/lib/modules/5.15/fx3_rmnet_ctl.ko /vendor/lib/modules/5.15/fx3_mhi_net.ko /vendor/lib/modules/5.15/rmnet.ko 2>/dev/null | while read -r line; do
    log "  $line"
done

# Prune old logs (keep latest 10)
ls -1t "$OUT_DIR"/health-*.txt 2>/dev/null | tail -n +11 | xargs rm -f 2>/dev/null

if [ "$FAIL" -eq 0 ]; then
    log "=== SUMMARY: PASS (FAIL=0, WARN=$WARN) -> $OUT_FILE ==="
    exit 0
else
    log "=== SUMMARY: FAIL (FAIL=$FAIL, WARN=$WARN) -> $OUT_FILE ==="
    exit 1
fi
