#!/system/bin/sh
# E5ar OTG run on the OnePlus 8T (KB2000) host, root.
# The Find X3 is the USB device. One temporary fastboot boot only.
# T0 is the fastboot invocation; 34 s capture / 90 s stock recovery.
# Untouched reserve5/pstore are archived BEFORE the tail is cleared.
set -u

BASE=/data/local/tmp/fx3-e5ax
IMG=$BASE/E5ax-qcom-heap.img
IMG_SHA=187e664d489c803366a22bb2fab738b400f76aaf5522845a60c67105d1d623ae
ADB=/data/adb/modules/adb-ndk/system/bin/adb
FB=/data/adb/modules/adb-ndk/system/bin/fastboot
export HOME=/data/local/tmp/fx3host
export LD_LIBRARY_PATH=/data/adb/modules/adb-ndk/system/lib64:/data/adb/modules/adb-ndk/system/lib
S=7f95dee9
RUN=$BASE/run-e5ax-$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$RUN"
log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*" | tee -a "$RUN/run.log"; }
die() { log "ABORT: $*"; exit 2; }
elapsed() { echo $(( $(date +%s) - T0 )); }
cap_left() { N=$(( 50 - ( $(date +%s) - T0 ) )); [ "$N" -lt 1 ] && N=1; echo "$N"; }
rec_left() { N=$(( 90 - ( $(date +%s) - T0 ) )); [ "$N" -lt 1 ] && N=1; echo "$N"; }
tmo() { [ "$2" -lt "$1" ] && echo "$2" || echo "$1"; }

[ -x "$ADB" ] || die "adb missing"
[ -x "$FB" ] || die "fastboot missing"
[ -f "$IMG" ] || die "image missing"
[ "$(sha256sum "$IMG" | awk '{print $1}')" = "$IMG_SHA" ] || die "image sha mismatch"
[ -f "$BASE/ALLOW_RUN" ] || die "ALLOW_RUN missing"
grep -q "$IMG_SHA" "$BASE/ALLOW_RUN" || die "ALLOW_RUN does not name this image"
[ -f "$HOME/.android/adbkey" ] || die "8T host key missing"

log "image=$IMG_SHA"
log "VIDEO MUST BE RECORDING NOW: whole Find X3 panel + bezel, stopwatch in frame"
"$ADB" kill-server >/dev/null 2>&1
"$ADB" start-server >/dev/null 2>&1 || die "adb start-server failed"

MODEL=$("$ADB" -s "$S" shell getprop ro.product.model 2>/dev/null | tr -d '\r')
DEVICE=$("$ADB" -s "$S" shell getprop ro.product.device 2>/dev/null | tr -d '\r')
KERNEL=$("$ADB" -s "$S" shell uname -r 2>/dev/null | tr -d '\r')
BOOT=$("$ADB" -s "$S" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
VSTATE=$("$ADB" -s "$S" shell cat /proc/cmdline 2>/dev/null | tr ' ' '\n' | grep '^androidboot.vbmeta.device_state=' | cut -d= -f2 | tr -d '\r')
[ "$MODEL" = PEDM00 ] && [ "$DEVICE" = OP4E5D ] || die "not the Find X3: $MODEL/$DEVICE"
case "$KERNEL" in 4.19*) : ;; *) die "stock kernel not 4.19: $KERNEL" ;; esac
[ "$BOOT" = 1 ] || die "stock boot_completed=$BOOT"
[ "$VSTATE" = unlocked ] || die "bootloader not unlocked: $VSTATE"
BOOTID=$("$ADB" -s "$S" shell cat /proc/sys/kernel/random/boot_id 2>/dev/null | tr -d '\r')
printf 'serial=%s\nmodel=%s\ndevice=%s\nkernel=%s\nboot_completed=%s\nvbmeta=%s\nboot_id=%s\n' \
  "$S" "$MODEL" "$DEVICE" "$KERNEL" "$BOOT" "$VSTATE" "$BOOTID" | tee "$RUN/identity-pre.txt"
log "stock verified boot_id=$BOOTID"

RESTORE=0
ENF=$("$ADB" -s "$S" shell su -c 'getenforce' 2>/dev/null | tr -d '\r')
log "findx3 selinux=$ENF"
if [ "$ENF" = "Enforcing" ]; then
  "$ADB" -s "$S" shell su -c 'setenforce 0' || die "setenforce 0 failed"
  RESTORE=1
fi
trap 'if [ "${RESTORE:-0}" = 1 ]; then "$ADB" -s "$S" shell su -c "setenforce 1" 2>/dev/null; fi' EXIT

BLK=$("$ADB" -s "$S" shell su -c 'readlink -f /dev/block/by-name/oplusreserve5 2>/dev/null' | tr -d '\r')
[ -n "$BLK" ] || BLK=/dev/block/sdf17
SIZE=$("$ADB" -s "$S" shell su -c "blockdev --getsize64 $BLK" | tr -d '\r')
[ "$SIZE" = 67108864 ] || die "reserve5 size $SIZE"

# 1. Preserve the untouched previous evidence before any preparation.
log "capture untouched reserve5/pstore"
timeout 90 "$ADB" -s "$S" exec-out su -c "cat $BLK" > "$RUN/reserve5-pre-untouched.img" || die "untouched pre image failed"
[ -s "$RUN/reserve5-pre-untouched.img" ] || die "empty untouched pre image"
sha256sum "$RUN/reserve5-pre-untouched.img" > "$RUN/pre-untouched.sha256"
timeout 15 "$ADB" -s "$S" exec-out su -c 'tar -C /sys/fs/pstore -cf - . 2>/dev/null' > "$RUN/pstore-pre-untouched.tar" 2>/dev/null || true

# 2. Authorized tail preparation after the untouched dump.
TAIL_MB=$((SIZE / 1048576 - 2))
log "reserve5=$BLK size=$SIZE clear tail_mb=$TAIL_MB"
timeout 8 "$ADB" -s "$S" shell su -c "dd if=/dev/zero of=$BLK bs=1048576 seek=$TAIL_MB count=2 conv=notrunc 2>/dev/null" || die "tail clear failed"

timeout 8 "$ADB" -s "$S" reboot bootloader || die "reboot bootloader failed"
FS=""
for _ in $(seq 1 40); do
  FS=$("$FB" devices 2>/dev/null | sed -n '1p' | awk '{print $1}')
  [ -n "$FS" ] && break
  sleep 1
done
[ -n "$FS" ] || die "Find X3 not in fastboot on the 8T host port"
log "fastboot serial=$FS (getvar skipped)"

T0=$(date +%s)
timeout 30 "$FB" -s "$FS" boot "$IMG" > "$RUN/fastboot-boot.txt" 2>&1
FB_RC=$?
log "fastboot boot rc=$FB_RC elapsed=$(elapsed)s output=$(tr '\n' ' ' < "$RUN/fastboot-boot.txt")"

LIVE=0
while [ "$(elapsed)" -lt 28 ]; do
  T=$(tmo 3 "$(cap_left)")
  R=$(timeout "$T" "$ADB" -s "$S" shell uname -r 2>/dev/null | tr -d '\r')
  case "$R" in
    5.15*) LIVE=1; log "5.15 ADB up at $(elapsed)s"; break ;;
    4.19*) : ;;
  esac
  sleep 1
done

FAULT=0
if [ "$LIVE" = 1 ]; then
  TMO=0
  while [ "$(elapsed)" -lt 50 ]; do
    T=$(tmo 4 "$(cap_left)")
    O="$RUN/poll-$(elapsed)s.txt"
    timeout "$T" "$ADB" -s "$S" shell '
      dmesg | grep -aE "FX3SEL E5AI|underflow|rcg didn|PANEL_DEAD|wr_ptr|kickoff timed|reg-dump|debug-bus|Kernel panic|guard|initial|setcrtc|commit|post_commit|master_release|takeover|dispcc|bit clk|PLL turned|pclk|FX3SEL E5AO|cold|boot_ctl|boot_link|boot_pll|link_request|panel_reset|pps_first|stream_first|fifo_first|delayed_status|pll_on|clock_count|intf_te_fallback|backlight|mismatch|qsee_ion|qcom_dma|mem_buf|dma_heap" | tail -100
      echo ---
      cat /proc/uptime
      getprop sys.boot_completed
      cat /sys/class/drm/card0-DSI-1/status 2>/dev/null
      echo ---
      cat /sys/class/backlight/panel0-backlight/brightness 2>/dev/null
      cat /sys/class/backlight/panel0-backlight/actual_brightness 2>/dev/null
      cat /sys/class/backlight/panel0-backlight/bl_power 2>/dev/null
      echo ---
      ls -l /dev/dma_heap /dev/ion 2>&1
      echo ---
      cat /proc/misc 2>/dev/null | grep -i ion
      dmesg | grep -aE "qsee_ion|qcom_dma|mem_buf" | tail -40
      echo ---
      logcat -d -b all -t 300 2>/dev/null | grep -iE "composer|allocator|SurfaceFlinger|HWComposer|drm|display|present|gralloc|ion|mapper|kgsl|qcom_dma|mem_buf" | tail -60
      echo ---
      dmesg | tail -20' > "$O" 2>&1
    rc=$?
    if [ "$rc" -eq 124 ]; then TMO=$((TMO + 1)); else TMO=0; fi
    if grep -v 'FX3ADB ev=adbd_stderr' "$O" | grep -qE 'cold_takeover_abort|kickoff_blocked|boot_link_dropped.*pll_on=1|FX3SEL E5AO fifo_first|missing tearcheck ops|handle DSI FIFO underflow|vblank.*failed ret:-110|PANEL_DEAD|mismatch: 0x|read status failed|rcg didn.t update|PLL turned on before configuring PHY|kickoff timed out|reg-dump logging time|debug-bus logging|Kernel panic|Internal error: Oops|loglevel'; then
      FAULT=1; log "FAULT marker at $(elapsed)s"; break
    fi
    if [ "$TMO" -ge 2 ]; then FAULT=1; log "ADB shell timeout x2 at $(elapsed)s"; break; fi
    sleep 1
  done
  grep -aE 'FX3SEL E5AO (intf_te_fallback|boot_ctl|boot_ctl_stopped|boot_pll_on|boot_link_dropped|cold_takeover_ready|panel_reset|pps_first|stream_first|fifo_first|cold_dsi_enable|delayed_status|cold_post_on|cold_esd_read)|backlight_on|backlight_wait|evtlog_status' \
    "$RUN"/poll-*.txt > "$RUN/markers.txt" 2>/dev/null || true
  log "markers captured: $(wc -l < "$RUN/markers.txt") lines; fault=$FAULT"
  grep -aE 'qsee_ion|qcom_dma|mem_buf|dma_heap' "$RUN"/poll-*.txt > "$RUN/graphics.txt" 2>/dev/null || true
  log "graphics markers: $(wc -l < "$RUN/graphics.txt") lines"
else
  log "NO 5.15 ADB by 28 s; do not retransmit"
fi

# Recovery: bounded reboot if the candidate answers; fastboot reboot if it
# never left fastboot. Otherwise the operator force-resets.
REBOOT_ACK=0
if [ "$LIVE" = 1 ]; then
  T=$(tmo 5 "$(rec_left)")
  timeout "$T" "$ADB" -s "$S" reboot > "$RUN/reboot.txt" 2>&1 && REBOOT_ACK=1
  log "bounded adb reboot ack=$REBOOT_ACK at $(elapsed)s"
else
  if "$FB" devices 2>/dev/null | awk '{print $1}' | grep -qx "$FS"; then
    timeout 10 "$FB" -s "$FS" reboot > "$RUN/fastboot-reboot.txt" 2>&1 && REBOOT_ACK=1
    log "fastboot reboot ack=$REBOOT_ACK at $(elapsed)s"
  fi
fi

STOCK=0
PROMPTED=0
if [ "$REBOOT_ACK" = 0 ]; then
  PROMPTED=1
  log "REBOOT NOT ACKNOWLEDGED - FORCE RESET NOW (power 10-15 s) elapsed=$(elapsed)s"
fi
while [ "$(elapsed)" -lt 90 ]; do
  T=$(tmo 3 "$(rec_left)")
  R=$(timeout "$T" "$ADB" -s "$S" shell uname -r 2>/dev/null | tr -d '\r')
  T=$(tmo 3 "$(rec_left)")
  B=$(timeout "$T" "$ADB" -s "$S" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
  case "$R" in 4.19*) [ "$B" = 1 ] && { STOCK=1; break; } ;; esac
  if [ "$REBOOT_ACK" = 0 ] && [ $(( $(elapsed) % 8 )) -eq 0 ]; then
    log "STOCK NOT BACK - FORCE RESET NOW (power 10-15 s) elapsed=$(elapsed)s"
  fi
  sleep 1
done

FORCED=0
if [ "$STOCK" = 1 ] && [ "$REBOOT_ACK" = 0 ] && [ "$PROMPTED" = 1 ]; then FORCED=1; fi
if [ "$STOCK" = 1 ]; then
  NEWID=$("$ADB" -s "$S" shell cat /proc/sys/kernel/random/boot_id 2>/dev/null | tr -d '\r')
  log "stock returned boot_id=$NEWID live=$LIVE fault=$FAULT forced=$FORCED"
  printf 'serial=%s\nkernel=%s\nboot_completed=1\nboot_id=%s\n' "$S" \
    "$("$ADB" -s "$S" shell uname -r 2>/dev/null | tr -d '\r')" "$NEWID" > "$RUN/identity-post.txt"
  timeout 90 "$ADB" -s "$S" exec-out su -c "cat $BLK" > "$RUN/reserve5-post.img" || log "post image failed"
  if [ -s "$RUN/reserve5-post.img" ]; then
    sha256sum "$RUN/reserve5-post.img" > "$RUN/post.sha256"
    log "post=$(cat "$RUN/post.sha256")"
  fi
  timeout 15 "$ADB" -s "$S" exec-out su -c 'tar -C /sys/fs/pstore -cf - . 2>/dev/null' > "$RUN/pstore-post.tar" 2>/dev/null || true
else
  log "stock did not return within 90 s; preserve evidence and force-reset"
fi

if [ "$LIVE" = 1 ] && [ "$FAULT" = 0 ] && [ "$STOCK" = 1 ] && [ "$FORCED" = 0 ]; then
  echo 0 > "$RUN/result.code"
else
  echo 6 > "$RUN/result.code"
fi
log "run dir $RUN"
