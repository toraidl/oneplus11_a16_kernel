#!/system/bin/sh
# SDX55M MPSS stall watchdog. Recovers the case where ESOC/MHI report the
# modem up (rproc running, mhi1 mission mode, stage=amss_ready) but MPSS
# never registers its QMI services (DMS/NAS/WDS/UIM), so qcrild loops on
# qmi_client_init_instance(DMS) = -3 and the phone shows no signal.
# Recovery: remoteproc3 stop/start (warm SPMI reset), max 3 per boot.
D=/data/local/tmp/bbwatch
L=$D/recover.log
RP=/sys/class/remoteproc/remoteproc3/state
QL=/vendor/bin/qrtr-lookup
MAX=3
mkdir -p $D
log() { echo "$(date +%m%d-%H%M%S) up=$(cut -d' ' -f1 /proc/uptime) $*" >> $L; }
dms_up() { $QL 2>/dev/null | awk '$1==2 && $4!=1 {f=1} END {exit !f}'; }
link_ok() { [ -e /sys/bus/mhi/devices/mhi1_IPCR ]; }
capture() {
  O=$D/stall-$(date +%Y%m%d-%H%M%S); mkdir -p $O
  $QL > $O/qrtr.txt 2>&1
  cat /sys/kernel/debug/ipc_logging/esoc-mdm/log > $O/esoc_ipc.txt 2>&1
  cat /sys/kernel/debug/mhi/mhi1/states > $O/mhi1.txt 2>&1
  dmesg > $O/dmesg.txt
  logcat -d -b radio -v threadtime > $O/radio.txt 2>&1
  getprop > $O/getprop.txt
}
restart_modem() {
  log "restart #$1: stop"
  echo stop > $RP; sleep 3
  echo start > $RP
  log "restart #$1: start rc=$? state=$(cat $RP)"
}

until [ "$(getprop sys.boot_completed)" = 1 ]; do sleep 5; done
i=0
while [ "$(getprop vendor.radio.fx3_modem_stage)" != amss_ready ] && ! dms_up && [ $i -lt 240 ]; do sleep 5; i=$((i+5)); done
log "boot: stage=$(getprop vendor.radio.fx3_modem_stage) rproc=$(cat $RP)"

n=0; bad=0
while :; do
  if [ "$(cat $RP 2>/dev/null)" = running ] && link_ok && ! dms_up; then
    bad=$((bad+15))
  else
    [ $bad -gt 0 ] && log "dms ok after ${bad}s"
    bad=0
  fi
  if [ $bad -ge 45 ]; then
    if [ $n -ge $MAX ]; then
      log "dms missing ${bad}s, retry budget exhausted"; bad=-100000
    else
      n=$((n+1)); log "dms missing ${bad}s (bb='$(getprop gsm.version.baseband)')"
      capture; restart_modem $n; bad=0; sleep 30
    fi
  fi
  sleep 15
done
