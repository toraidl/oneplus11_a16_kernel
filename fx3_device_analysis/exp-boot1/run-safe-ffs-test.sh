#!/bin/bash
# Capture-aware twin of run-safe-test.sh. It preserves the same preflight and
# STOP_ALL_TESTS guard, but treats the expected 22d9:2767 FunctionFS reader as
# a capture phase and waits through its 150s watchdog plus stock reboot.
# usage: run-safe-ffs-test.sh <boot.img> <tag> [timeout_s]
SER=7f95dee9
IMG=$1
TAG=$2
TIMEOUT=${3:-300}
EXPECT_USB_SUPPLIERS=0
EXPECT_ACCEPTANCE="base-chain"
case "${4:-}" in
  require-usb-suppliers) EXPECT_USB_SUPPLIERS=1; EXPECT_ACCEPTANCE="usb-suppliers" ;;
  pre-tlmm-isolation) EXPECT_ACCEPTANCE="pre-tlmm-isolation" ;;
  pre-tlmm-no-smb5-isolation) EXPECT_ACCEPTANCE="pre-tlmm-no-smb5-isolation" ;;
  tlmm-only-isolation) EXPECT_ACCEPTANCE="tlmm-only-isolation" ;;
  msm-only-isolation) EXPECT_ACCEPTANCE="msm-only-isolation" ;;
  tlmm-nop-control) EXPECT_ACCEPTANCE="tlmm-nop-control" ;;
  kona-match-disabled) EXPECT_ACCEPTANCE="kona-match-disabled" ;;
  kona-probe-async) EXPECT_ACCEPTANCE="kona-probe-async" ;;
  kona-forced-probe) EXPECT_ACCEPTANCE="kona-forced-probe" ;;
  kona-forced-probe-late-kexec) EXPECT_ACCEPTANCE="kona-forced-probe-late-kexec" ;;
  kona-forced-probe-panic) EXPECT_ACCEPTANCE="kona-forced-probe-panic" ;;
  "") ;;
  *)
  echo "invalid fourth argument: ${4}" >&2
  exit 89
  ;;
esac
EXPECTED_BYTES=4194320
ROOT=/home/bruce/kernel_build/fx3_device_analysis
BASE=$ROOT/exp-boot1
D=$BASE/device-logs/$TAG
STOPFILE=$BASE/device-logs/STOP_ALL_TESTS
PYUSB=$ROOT/pyusb_read.py
VALIDATOR=$ROOT/validate_ffs_capture.py
mkdir -p "$D"
set +e
log(){ echo "$*" | tee -a "$D/test.log"; }
host_usb_snapshot(){
  {
    echo "== $(date '+%Y-%m-%d %H:%M:%S%z')"
    lsusb -t 2>/dev/null
    for usbdev in /sys/bus/usb/devices/*; do
      [ -r "$usbdev/idVendor" ] && [ -r "$usbdev/idProduct" ] || continue
      vid=$(cat "$usbdev/idVendor" 2>/dev/null | tr '[:upper:]' '[:lower:]')
      pid=$(cat "$usbdev/idProduct" 2>/dev/null | tr '[:upper:]' '[:lower:]')
      case "$vid:$pid" in
        1d6b:0104|18d1:4ee7|22d9:2767)
          printf '%s %s:%s speed=%s version=%s\n' "$usbdev" "$vid" "$pid" \
            "$(cat "$usbdev/speed" 2>/dev/null)" "$(cat "$usbdev/version" 2>/dev/null)"
          ;;
      esac
    done
  } >> "$D/host-usb-speed.txt"
}
log "== start $TAG $(date) img=$IMG timeout=${TIMEOUT}s =="
log "require_usb_suppliers_bound=$EXPECT_USB_SUPPLIERS"
log "isolation_acceptance_mode=$EXPECT_ACCEPTANCE"

if [ -f "$STOPFILE" ]; then
  log "ABORT: circuit breaker file exists: $STOPFILE"
  exit 90
fi
if [ ! -f "$IMG" ]; then log "ABORT: no image"; exit 91; fi
if [ ! -f "$PYUSB" ] || [ ! -f "$VALIDATOR" ]; then log "ABORT: FFS capture tools missing"; exit 92; fi

# Keep the original runner's strict identity, stock-kernel, boot-complete,
# and >=40% battery checks unchanged.
{
  echo "-- devices"; adb devices -l 2>&1
  st=$(adb -s "$SER" get-state 2>/dev/null | tr -d '\r')
  echo "state=$st"
  un=$(adb -s "$SER" shell uname -r 2>/dev/null | tr -d '\r')
  echo "uname=$un"
  bc=$(adb -s "$SER" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
  echo "boot_completed=$bc"
  cap=$(adb -s "$SER" shell 'dumpsys battery 2>/dev/null' 2>/dev/null | tr -d '\r' | awk '/^  level:/{print $2}' | head -1)
  echo "battery=$cap"
  chg=$(adb -s "$SER" shell 'dumpsys battery 2>/dev/null' 2>/dev/null | tr -d '\r' | awk '/PlugType/{print "plug="$2} /status:/{print "status="$2}' | tr '\n' ' ')
  echo "charge=$chg"
} > "$D/preflight.txt" 2>&1
cat "$D/preflight.txt" | tee -a "$D/test.log"

st=$(adb -s "$SER" get-state 2>/dev/null | tr -d '\r')
un=$(adb -s "$SER" shell uname -r 2>/dev/null | tr -d '\r')
bc=$(adb -s "$SER" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
cap=$(adb -s "$SER" shell 'dumpsys battery 2>/dev/null' 2>/dev/null | tr -d '\r' | awk '/^  level:/{print $2}' | head -1)
fail=''
[ "$st" = device ] || fail="not in adb device state ($st)"
echo "$un" | grep -q '4\.19' || fail="$fail uname-not-stock($un)"
[ "$bc" = 1 ] || fail="$fail boot_completed!=1"
[ -n "$cap" ] && [ "$cap" -ge 40 ] || fail="$fail battery-low-or-unknown($cap)"
if [ -n "$fail" ]; then log "ABORT preflight:$fail"; exit 93; fi
log "preflight ok"
host_usb_snapshot

adb -s "$SER" reboot bootloader >/dev/null 2>&1
fb=''
for i in $(seq 1 30); do fb=$(fastboot devices 2>/dev/null | awk -v s="$SER" '$1==s{print $1}'); [ -n "$fb" ] && break; sleep 1; done
if [ -z "$fb" ]; then
  log "ANOMALY: device did not enter fastboot; writing circuit breaker"
  date > "$STOPFILE"; echo "$TAG: no fastboot after reboot bootloader" >> "$STOPFILE"
  exit 94
fi
fastboot -s "$SER" boot "$IMG" > "$D/fastboot.txt" 2>&1; rc=$?
log "fastboot_rc=$rc"; cat "$D/fastboot.txt" | tee -a "$D/test.log"
if [ $rc -ne 0 ]; then
  log "ANOMALY: fastboot boot rc=$rc; attempting fastboot reboot; writing circuit breaker"
  fastboot -s "$SER" reboot >> "$D/fastboot.txt" 2>&1
  date > "$STOPFILE"; echo "$TAG: fastboot boot rc=$rc" >> "$STOPFILE"
  exit 95
fi

start=$(date +%s)
capture_tried=0
capture_ok=0
diag_ok=0
usb_captured=0
recovery_captured=0
final=none
while :; do
  now=$(date +%s); t=$((now-start))
  [ "$t" -gt "$TIMEOUT" ] && final=timeout && break
  adbst=$(adb -s "$SER" get-state 2>/dev/null | tr -d '\r')
  fb=$(fastboot devices 2>/dev/null | awk -v s="$SER" '$1==s{print "fastboot"}')
  edl=$(lsusb 2>/dev/null | grep -iE '05c6:(9008|900e)' | head -1)
  ffs=$(lsusb 2>/dev/null | grep -i '22d9:2767' | head -1)
  if [ "$usb_captured" -eq 0 ] && lsusb 2>/dev/null | grep -qiE '1d6b:0104|18d1:4ee7|22d9:2767'; then
    usb_captured=1
    host_usb_snapshot
  fi
  mode=none
  if [ -n "$adbst" ]; then
    rec=$(adb -s "$SER" shell 'test -f /init.recovery.qcom.rc && echo yes || echo no' 2>/dev/null | tr -d '\r' | tail -1)
    mode="adb_$([ "$rec" = yes ] && echo recovery || echo normal)"
  elif [ -n "$fb" ]; then mode=fastboot
  elif [ -n "$edl" ]; then mode=edl
  elif [ -n "$ffs" ]; then mode=ffs_reader
  fi
  log "t=${t}s mode=$mode"

  if [ "$mode" = edl ]; then final=edl; break; fi

  if [ -n "$ffs" ] && [ "$capture_tried" -eq 0 ]; then
    capture_tried=1
    log "-- FunctionFS reader 22d9:2767 detected at $(date '+%Y-%m-%d %H:%M:%S%z'); starting bounded PyUSB capture/retry loop"
    printf '%s\n' "$ffs" > "$D/ffs-usb-device.txt"
    for usbdev in /sys/bus/usb/devices/*; do
      [ -r "$usbdev/idVendor" ] && [ -r "$usbdev/idProduct" ] || continue
      vid=$(cat "$usbdev/idVendor" 2>/dev/null | tr '[:upper:]' '[:lower:]')
      pid=$(cat "$usbdev/idProduct" 2>/dev/null | tr '[:upper:]' '[:lower:]')
      if [ "$vid:$pid" = 22d9:2767 ]; then
        {
          echo "sysfs=$usbdev"
          for attr in busnum devnum bcdDevice idVendor idProduct serial; do
            [ -r "$usbdev/$attr" ] && printf '%s=%s\n' "$attr" "$(cat "$usbdev/$attr" 2>/dev/null)"
          done
        } >> "$D/ffs-usb-device.txt"
      fi
    done
    # This endpoint exposes a single sequential ramoops stream. A second read
    # starts at EOF; preserve the first attempt and never pretend it replays.
    for attempt in 1; do
      ffs_now=$(lsusb 2>/dev/null | grep -i '22d9:2767' | head -1)
      if [ -z "$ffs_now" ]; then
        log "-- capture attempt $attempt skipped: reader VID/PID no longer enumerated"
        break
      fi
      now=$(date +%s); elapsed=$((now-start)); remain=$((TIMEOUT-elapsed))
      [ "$remain" -gt 0 ] || { log "-- capture attempt $attempt skipped: overall timeout exhausted"; break; }
      attempt_timeout=35
      [ "$remain" -lt "$attempt_timeout" ] && attempt_timeout=$remain
      attempt_cap="$D/ffs-capture-attempt-$attempt.bin"
      attempt_read_log="$D/ffs-read-attempt-$attempt.log"
      attempt_validation="$D/ffs-validation-attempt-$attempt.txt"
      attempt_report="$D/ffs-validation-attempt-$attempt.json"
      log "-- capture attempt $attempt/3 begin at $(date '+%Y-%m-%d %H:%M:%S%z') timeout=${attempt_timeout}s device=$(cat "$D/ffs-usb-device.txt" | tr '\n' ' ')"
      timeout "${attempt_timeout}s" python3 "$PYUSB" "$attempt_cap" "$EXPECTED_BYTES" > "$attempt_read_log" 2>&1
      frc=$?
      log "capture_attempt=$attempt pyusb_rc=$frc"
      cat "$attempt_read_log" | tee -a "$D/test.log"
      python3 "$VALIDATOR" "$attempt_cap" --report "$attempt_report" > "$attempt_validation" 2>&1
      vrc=$?
      log "capture_attempt=$attempt validator_rc=$vrc"
      [ -f "$attempt_validation" ] && cat "$attempt_validation" | tee -a "$D/test.log"
      if [ "$frc" -eq 0 ] && [ "$vrc" -eq 0 ]; then
        capture_ok=1
        cp "$attempt_cap" "$D/ffs-capture.bin"
        cp "$attempt_report" "$D/ffs-validation.json"
        cp "$attempt_validation" "$D/ffs-validation.txt"
        diag_ok=$(python3 - "$D/ffs-validation.json" "$EXPECT_USB_SUPPLIERS" "$EXPECT_ACCEPTANCE" <<'PY'
import json,sys
try:
    d=json.load(open(sys.argv[1]))
    ok=bool(d.get('diagnostic_chain_verified'))
    mode=sys.argv[3]
    if mode in ('pre-tlmm-isolation', 'pre-tlmm-no-smb5-isolation'):
        mods=d.get('module_load_rc', {})
        tlmm=d.get('tlmm_device', {})
        tlmm_rc=d.get('tlmm_driver_module_rc', {})
        smb5_ok=(mods.get('qpnp-smb5-main.ko') == '0' and d.get('smb5_bound') is False
                 if mode == 'pre-tlmm-isolation'
                 else mods.get('qpnp-smb5-main.ko', 'MISSING') == 'MISSING')
        ok=(bool(d.get('capture_valid')) and bool(d.get('pdc_bound'))
            and d.get('module_load_rc', {}).get('qcom-pdc.ko') == '0'
            and bool(d.get('pmic_gpio_provider_verified'))
            and d.get('tlmm_bound') is False and tlmm.get('driver_registered') is False
            and tlmm_rc.get('pinctrl-msm.ko') == 'MISSING'
            and tlmm_rc.get('pinctrl-kona.ko') == 'MISSING'
            and d.get('smb5_bound') is False and smb5_ok
            and d.get('pdphy_bound') is False and d.get('usb_supplier_chain_verified') is False)
    elif mode == 'tlmm-only-isolation':
        mods=d.get('module_load_rc', {})
        tlmm_rc=d.get('tlmm_driver_module_rc', {})
        ok=(bool(d.get('capture_valid')) and bool(d.get('pdc_bound'))
            and mods.get('qcom-pdc.ko') == '0'
            and bool(d.get('pmic_gpio_provider_verified'))
            and d.get('tlmm_bound') is True
            and tlmm_rc.get('pinctrl-msm.ko') == '0'
            and tlmm_rc.get('pinctrl-kona.ko') == '0'
            and d.get('smb5_bound') is False
            and mods.get('qpnp-smb5-main.ko', 'MISSING') == 'MISSING'
            and d.get('pdphy_bound') is False and d.get('usb_supplier_chain_verified') is False)
    elif mode == 'msm-only-isolation':
        mods=d.get('module_load_rc', {})
        tlmm_rc=d.get('tlmm_driver_module_rc', {})
        tlmm=d.get('tlmm_device', {})
        ok=(bool(d.get('capture_valid')) and bool(d.get('pdc_bound'))
            and mods.get('qcom-pdc.ko') == '0'
            and bool(d.get('pmic_gpio_provider_verified'))
            and tlmm_rc.get('pinctrl-msm.ko') == '0'
            and tlmm_rc.get('pinctrl-kona.ko') == 'MISSING'
            and d.get('tlmm_bound') is False and tlmm.get('driver_registered') is False
            and mods.get('qpnp-smb5-main.ko', 'MISSING') == 'MISSING'
            and d.get('smb5_bound') is False and d.get('pdphy_bound') is False
            and d.get('usb_supplier_chain_verified') is False)
    elif mode == 'tlmm-nop-control':
        mods=d.get('module_load_rc', {})
        tlmm_rc=d.get('tlmm_driver_module_rc', {})
        tlmm=d.get('tlmm_device', {})
        ok=(bool(d.get('capture_valid')) and bool(d.get('pdc_bound'))
            and mods.get('qcom-pdc.ko') == '0'
            and bool(d.get('pmic_gpio_provider_verified'))
            and tlmm_rc.get('pinctrl-msm.ko') == '0'
            and tlmm_rc.get('pinctrl-kona.ko') == '0'
            and d.get('tlmm_bound') is False and tlmm.get('driver_registered') is True
            and mods.get('qpnp-smb5-main.ko', 'MISSING') == 'MISSING'
            and d.get('smb5_bound') is False and d.get('pdphy_bound') is False
            and d.get('usb_supplier_chain_verified') is False)
    elif mode == 'kona-match-disabled':
        mods=d.get('module_load_rc', {})
        tlmm_rc=d.get('tlmm_driver_module_rc', {})
        tlmm=d.get('tlmm_device', {})
        ok=(bool(d.get('capture_valid')) and bool(d.get('pdc_bound'))
            and mods.get('qcom-pdc.ko') == '0'
            and bool(d.get('pmic_gpio_provider_verified'))
            and tlmm_rc.get('pinctrl-msm.ko') == '0'
            and tlmm_rc.get('pinctrl-kona.ko') == '0'
            and tlmm.get('compatible') == 'qcom,kona-pinctrx'
            and d.get('tlmm_bound') is False and tlmm.get('driver_registered') is True
            and mods.get('qpnp-smb5-main.ko', 'MISSING') == 'MISSING'
            and d.get('smb5_bound') is False and d.get('pdphy_bound') is False
            and d.get('usb_supplier_chain_verified') is False)
    elif mode == 'kona-probe-async':
        mods=d.get('module_load_rc', {})
        tlmm_rc=d.get('tlmm_driver_module_rc', {})
        tlmm=d.get('tlmm_device', {})
        iso=d.get('isolation_markers', {})
        try:
            forked=int(iso.get('kona_child_fork_rc', '-1')) > 0
        except ValueError:
            forked=False
        ok=(bool(d.get('capture_valid')) and bool(d.get('pdc_bound'))
            and mods.get('qcom-pdc.ko') == '0'
            and bool(d.get('pmic_gpio_provider_verified'))
            and tlmm_rc.get('pinctrl-msm.ko') == '0'
            and tlmm.get('compatible') == 'qcom,kona-pinctrl'
            and tlmm.get('driver_registered') is True
            and iso.get('kona_child_before_load rc') == '0'
            and iso.get('kona_parent_wait_finished rc') == '1'
            and forked
            and d.get('smb5_bound') is False and d.get('pdphy_bound') is False
            and mods.get('qpnp-smb5-main.ko', 'MISSING') == 'MISSING'
            and d.get('usb_supplier_chain_verified') is False)
    elif mode == 'kona-forced-probe':
        mods=d.get('module_load_rc', {})
        tlmm_rc=d.get('tlmm_driver_module_rc', {})
        tlmm=d.get('tlmm_device', {})
        iso=d.get('isolation_markers', {})
        ok=(bool(d.get('capture_valid')) and bool(d.get('pdc_bound'))
            and mods.get('qcom-pdc.ko') == '0'
            and bool(d.get('pmic_gpio_provider_verified'))
            and tlmm_rc.get('pinctrl-msm.ko') == '0'
            and tlmm_rc.get('pinctrl-kona.ko') == '0'
            and tlmm.get('compatible') == 'qcom,kona-pinctrx'
            and tlmm.get('driver_registered') is True
            and tlmm.get('driver') == 'unbound'
            and iso.get('pre_kona_kexec_stage_rc') == '0'
            and iso.get('kexec_file_load_rc') == '0'
            and iso.get('kona_bind_child_started rc') == '0'
            and iso.get('kona_override_write_rc') == '13'
            and iso.get('kona_bind_before rc') == '0'
            and iso.get('kona_parent_wait_finished rc') == '1'
            and mods.get('qpnp-smb5-main.ko', 'MISSING') == 'MISSING'
            and d.get('smb5_bound') is False and d.get('pdphy_bound') is False
            and d.get('usb_supplier_chain_verified') is False)
    elif mode == 'kona-forced-probe-late-kexec':
        mods=d.get('module_load_rc', {})
        tlmm_rc=d.get('tlmm_driver_module_rc', {})
        tlmm=d.get('tlmm_device', {})
        iso=d.get('isolation_markers', {})
        ok=(bool(d.get('capture_valid')) and bool(d.get('pdc_bound'))
            and mods.get('qcom-pdc.ko') == '0'
            and bool(d.get('pmic_gpio_provider_verified'))
            and tlmm_rc.get('pinctrl-msm.ko') == '0'
            and tlmm_rc.get('pinctrl-kona.ko') == '0'
            and tlmm.get('compatible') == 'qcom,kona-pinctrx'
            and tlmm.get('driver_registered') is True
            and tlmm.get('driver') == 'unbound'
            and iso.get('kexec_file_load_rc') == '0'
            and iso.get('kona_bind_child_started rc') == '0'
            and iso.get('kona_override_write_rc') == '13'
            and iso.get('kona_bind_before rc') == '0'
            and iso.get('kona_parent_wait_finished rc') == '1'
            and mods.get('qpnp-smb5-main.ko', 'MISSING') == 'MISSING'
            and d.get('smb5_bound') is False and d.get('pdphy_bound') is False
            and d.get('usb_supplier_chain_verified') is False)
    elif mode == 'kona-forced-probe-panic':
        mods=d.get('module_load_rc', {})
        tlmm_rc=d.get('tlmm_driver_module_rc', {})
        tlmm=d.get('tlmm_device', {})
        iso=d.get('isolation_markers', {})
        ok=(bool(d.get('capture_valid')) and bool(d.get('pdc_bound'))
            and mods.get('qcom-pdc.ko') == '0'
            and bool(d.get('pmic_gpio_provider_verified'))
            and tlmm_rc.get('pinctrl-msm.ko') == '0'
            and tlmm_rc.get('pinctrl-kona.ko') == '0'
            and tlmm.get('compatible') == 'qcom,kona-pinctrx'
            and tlmm.get('driver_registered') is True
            and tlmm.get('driver') == 'unbound'
            and iso.get('kexec_file_load_rc') == '0'
            and iso.get('panic_on_oops_write_rc') == '1'
            and iso.get('panic_timeout_write_rc') == '1'
            and iso.get('kona_bind_child_started rc') == '0'
            and iso.get('kona_override_write_rc') == '13'
            and iso.get('kona_bind_before rc') == '0'
            and iso.get('kona_parent_wait_finished rc') == '1'
            and mods.get('qpnp-smb5-main.ko', 'MISSING') == 'MISSING'
            and d.get('smb5_bound') is False and d.get('pdphy_bound') is False
            and d.get('usb_supplier_chain_verified') is False)
    elif sys.argv[2] == '1':
        ok = (ok and d.get('pmic_gpio_provider_verified') is True
             and d.get('tlmm_bound') is True
             and d.get('smb5_bound') is True and d.get('pdphy_bound') is True)
    print(1 if ok else 0)
except Exception:
    print(0)
PY
)
        log "FFS capture structurally valid diagnostic_chain_ok=$diag_ok require_usb_suppliers_bound=$EXPECT_USB_SUPPLIERS; continuing until stock ADB recovery"
        # Keep polling after capture so the reader watchdog can restore stock
        # and the final identity/boot-complete checks can run.
      fi
      if [ "$capture_ok" -ne 1 ]; then
        log "capture_attempt=$attempt failed; preserving the one-shot stream artifact (no replay retry)"
      fi
    done
    [ "$capture_ok" -eq 1 ] || log "ANOMALY: no valid FFS capture after bounded retries"
  fi

  if [ "$mode" = adb_recovery ] && [ "$recovery_captured" -eq 0 ]; then
    recovery_captured=1
    log "-- capturing recovery evidence"
    adb -s "$SER" exec-out 'cat /proc/boot_dmesg' > "$D/rec-boot_dmesg.txt" 2>/dev/null
    adb -s "$SER" shell 'grep -a "PM: .*RESET" /proc/boot_dmesg 2>/dev/null | head -4; grep -a "Oppo Boot Reason\|Booting Into" /proc/boot_dmesg 2>/dev/null | head -4' > "$D/rec-resetlines.txt" 2>&1
    adb -s "$SER" shell 'mkdir -p /sys/fs/pstore 2>/dev/null; mount -t pstore pstore /sys/fs/pstore 2>/dev/null; ls -la /sys/fs/pstore' > "$D/rec-pstore-ls.txt" 2>&1
    for f in $(adb -s "$SER" shell 'ls /sys/fs/pstore 2>/dev/null' 2>/dev/null | tr -d '\r'); do
      case "$f" in ''|.) continue;; esac
      adb -s "$SER" exec-out "cat /sys/fs/pstore/$f" > "$D/rec-pstore-$f.bin" 2>/dev/null
    done
    adb -s "$SER" shell 'echo ---uname; uname -a; echo ---props; getprop ro.bootmode; getprop ro.boot.bootreason 2>/dev/null' > "$D/rec-props.txt" 2>&1
    adb -s "$SER" reboot >/dev/null 2>&1
    sleep 5
  elif [ "$mode" = adb_normal ]; then
    bc_now=$(adb -s "$SER" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
    if [ "$bc_now" = 1 ]; then
      final=normal
      break
    fi
    log "ADB normal is back but stock boot_completed='$bc_now'; waiting for completed boot"
  fi
  sleep 2
done

echo "$final" > "$D/final-mode.txt"
host_usb_snapshot
log "final=$final capture_ok=$capture_ok diagnostic_chain_ok=$diag_ok"

if [ "$final" = normal ]; then
  adb -s "$SER" shell 'echo ---uname; uname -a; echo ---bc; getprop sys.boot_completed' > "$D/final-state.txt" 2>&1
  cat "$D/final-state.txt" | tee -a "$D/test.log"
  un=$(adb -s "$SER" shell uname -r 2>/dev/null | tr -d '\r')
  bc=$(adb -s "$SER" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
  echo "$un" | grep -q '4\.19' || { log "ANOMALY: not stock kernel after test"; date > "$STOPFILE"; echo "$TAG: post-test kernel $un" >> "$STOPFILE"; exit 96; }
  [ "$bc" = 1 ] || { log "ANOMALY: stock boot incomplete ($bc)"; date > "$STOPFILE"; echo "$TAG: boot_completed=$bc" >> "$STOPFILE"; exit 97; }
  if [ "$capture_ok" -eq 1 ] && [ "$diag_ok" -eq 1 ]; then
    log "== done $TAG stock-restored FFS-and-module-chain-verified =="
    exit 0
  fi
  pmic_gpio_ok=$(python3 - "$D/ffs-validation.json" <<'PY'
import json,sys
try: print(int(bool(json.load(open(sys.argv[1])).get('pmic_gpio_provider_verified'))))
except Exception: print(0)
PY
)
  smb5_ok=$(python3 - "$D/ffs-validation.json" <<'PY'
import json,sys
try: print(int(bool(json.load(open(sys.argv[1])).get('smb5_bound'))))
except Exception: print(0)
PY
)
  pdphy_ok=$(python3 - "$D/ffs-validation.json" <<'PY'
import json,sys
try: print(int(bool(json.load(open(sys.argv[1])).get('pdphy_bound'))))
except Exception: print(0)
PY
)
  tlmm_ok=$(python3 - "$D/ffs-validation.json" <<'PY'
import json,sys
try: print(int(bool(json.load(open(sys.argv[1])).get('tlmm_bound'))))
except Exception: print(0)
PY
)
  log "STOP: stock restored; validation incomplete; preserving circuit-breaker evidence"
  date > "$STOPFILE"; echo "$TAG: stock restored capture_ok=$capture_ok diagnostic_chain_ok=$diag_ok pmic_gpio_core=$pmic_gpio_ok tlmm=$tlmm_ok smb5=$smb5_ok pdphy=$pdphy_ok" >> "$STOPFILE"
  exit 98
fi

if [ "$final" = fastboot ]; then
  log "device stuck in fastboot; fastboot reboot"
  fastboot -s "$SER" reboot >> "$D/fastboot.txt" 2>&1
fi
log "ANOMALY final=$final; writing circuit breaker"
date > "$STOPFILE"; echo "$TAG: final=$final" >> "$STOPFILE"
exit 99
