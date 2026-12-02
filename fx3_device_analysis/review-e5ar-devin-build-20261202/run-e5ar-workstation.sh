#!/usr/bin/env bash
# E5ap one reviewed boot: corrected cold takeover (Neon 0001 + 0002 + 0003).
# Every ADB call is bounded. Capture ends at 34 s; stock must be back by
# 90 s from the fastboot invocation. No second boot. No flash.
set -u

D=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$D")
IMG=$D/E5ar-helper-backlight.img
IMG_SHA=49a5d4f08dfb1da446ab71bdadfb87d85993347563fe3ad4b025c6f0d8d02f34
ADB=${ADB:-/home/bruce/platform-tools/adb}
FB=${FB:-/home/bruce/platform-tools/fastboot}
KEYDIR=${KEYDIR:-/tmp/fx3-8t-host-key}
KEY_SHA=d0b8bb1d8adb59b143fc3c358a5f7ff863f0ae66d70677c41d097b68e4c1c383
export ANDROID_USER_HOME="$KEYDIR"
export ADB_VENDOR_KEYS="$KEYDIR/.android/adbkey"

RUN=$F/e4f-e5ar-run-$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$RUN"
log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*" | tee -a "$RUN/run.log"; }
die() { log "ABORT: $*"; exit 2; }
elapsed() { echo $(( $(date +%s) - T0 )); }

[ -x "$ADB" ] || die "adb missing"
[ -x "$FB" ] || die "fastboot missing"
[ -f "$IMG" ] || die "image missing"
[ "$(sha256sum "$IMG" | awk '{print $1}')" = "$IMG_SHA" ] || die "image sha mismatch"
[ -f "$D/ALLOW_RUN" ] || die "ALLOW_RUN missing (user approval not recorded)"
grep -q "$IMG_SHA" "$D/ALLOW_RUN" || die "ALLOW_RUN does not name this image"
[ -f "$KEYDIR/.android/adbkey" ] || die "host key missing"
K=$(awk '{print $1}' "$KEYDIR/.android/adbkey.pub" | base64 -d 2>/dev/null | sha256sum | awk '{print $1}')
[ "$K" = "$KEY_SHA" ] || die "host key hash mismatch"
log "image=$IMG_SHA key=$K"

"$ADB" kill-server >/dev/null 2>&1
"$ADB" start-server >/dev/null 2>&1 || die "adb start-server failed"

S=""
for t in $(timeout 5 "$ADB" devices | awk 'NR>1 && $2=="device"{print $1}'); do
  M=$(timeout 4 "$ADB" -s "$t" shell getprop ro.product.model 2>/dev/null | tr -d '\r')
  DV=$(timeout 4 "$ADB" -s "$t" shell getprop ro.product.device 2>/dev/null | tr -d '\r')
  if [ "$M" = PEDM00 ] && [ "$DV" = OP4E5D ]; then
    [ -n "$S" ] && die "multiple Find X3 devices"
    S=$t
  fi
done
[ -n "$S" ] || die "no authorized Find X3"

MODEL=$(timeout 4 "$ADB" -s "$S" shell getprop ro.product.model | tr -d '\r')
DEVICE=$(timeout 4 "$ADB" -s "$S" shell getprop ro.product.device | tr -d '\r')
KERNEL=$(timeout 4 "$ADB" -s "$S" shell uname -r | tr -d '\r')
BOOT=$(timeout 4 "$ADB" -s "$S" shell getprop sys.boot_completed | tr -d '\r')
VSTATE=$(timeout 4 "$ADB" -s "$S" shell cat /proc/cmdline | tr ' ' '\n' | grep '^androidboot.vbmeta.device_state=' | cut -d= -f2 | tr -d '\r')
[ "$MODEL" = PEDM00 ] && [ "$DEVICE" = OP4E5D ] || die "not the Find X3"
case "$KERNEL" in 4.19*) : ;; *) die "stock kernel not 4.19: $KERNEL" ;; esac
[ "$BOOT" = 1 ] || die "stock boot_completed=$BOOT"
[ "$VSTATE" = unlocked ] || die "bootloader not unlocked: $VSTATE"
BOOTID=$(timeout 4 "$ADB" -s "$S" shell cat /proc/sys/kernel/random/boot_id | tr -d '\r')
printf 'serial=%s\nmodel=%s\ndevice=%s\nkernel=%s\nboot_completed=%s\nvbmeta=%s\nboot_id=%s\n' \
  "$S" "$MODEL" "$DEVICE" "$KERNEL" "$BOOT" "$VSTATE" "$BOOTID" | tee "$RUN/identity-pre.txt"
log "stock verified boot_id=$BOOTID"

BLK=$(timeout 5 "$ADB" -s "$S" shell su -c 'readlink -f /dev/block/by-name/oplusreserve5 2>/dev/null' | tr -d '\r')
[ -n "$BLK" ] || BLK=/dev/block/sdf17
SIZE=$(timeout 5 "$ADB" -s "$S" shell su -c "blockdev --getsize64 $BLK" | tr -d '\r')
[ "$SIZE" = 67108864 ] || die "reserve5 size $SIZE"
log "reserve5=$BLK size=$SIZE clear tail_mb=62"
timeout 8 "$ADB" -s "$S" shell su -c "dd if=/dev/zero of=$BLK bs=1048576 seek=62 count=2 conv=notrunc 2>/dev/null" || die "tail clear failed"
timeout 90 "$ADB" -s "$S" exec-out su -c "cat $BLK" > "$RUN/oplusreserve5-pre.img" || die "pre image failed"
[ -s "$RUN/oplusreserve5-pre.img" ] || die "empty pre image"
sha256sum "$RUN/oplusreserve5-pre.img" > "$RUN/pre.sha256"
log "pre $(cat "$RUN/pre.sha256")"

timeout 8 "$ADB" -s "$S" reboot bootloader || die "reboot bootloader failed"
FS=""
for _ in $(seq 1 40); do
  if timeout 4 "$FB" devices 2>/dev/null | awk '{print $1}' | grep -qx "$S"; then FS=$S; break; fi
  sleep 1
done
[ -n "$FS" ] || die "device did not reach fastboot"
log "fastboot serial=$FS"

T0=$(date +%s)
timeout 60 "$FB" -s "$FS" boot "$IMG" > "$RUN/fastboot-boot.txt" 2>&1
FB_RC=$?
log "fastboot boot rc=$FB_RC elapsed=$(elapsed)s output=$(tr '\n' ' ' < "$RUN/fastboot-boot.txt")"

LIVE=0
while [ "$(elapsed)" -lt 28 ]; do
  R=$(timeout 3 "$ADB" -s "$S" shell uname -r 2>/dev/null | tr -d '\r')
  case "$R" in
    5.15*) LIVE=1; log "5.15 ADB up serial=$S at $(elapsed)s"; break ;;
    4.19*) : ;;
  esac
  sleep 1
done

FAULT=0
if [ "$LIVE" = 1 ]; then
  TMO=0
  while [ "$(elapsed)" -lt 34 ]; do
    O="$RUN/poll-$(elapsed)s.txt"
    timeout 4 "$ADB" -s "$S" shell '
      dmesg | grep -aE "FX3SEL E5AI|underflow|rcg didn|PANEL_DEAD|wr_ptr|kickoff timed|reg-dump|debug-bus|Kernel panic|guard|initial|setcrtc|commit|post_commit|master_release|takeover|dispcc|bit clk|PLL turned|pclk|FX3SEL E5AO|cold|boot_ctl|boot_link|boot_pll|link_request|panel_reset|pps_first|stream_first|fifo_first|delayed_status|pll_on|clock_count|intf_te_fallback|backlight" | tail -60
      echo ---
      cat /proc/uptime
      getprop sys.boot_completed
      cat /sys/class/drm/card0-DSI-1/status 2>/dev/null
      echo ---
      cat /sys/module/msm_drm/parameters/fx3_cold_takeover 2>/dev/null
      cat /sys/bus/platform/devices/af00000.qcom,dispcc/state_synced 2>/dev/null
      echo ---
      dmesg | tail -20' > "$O" 2>&1
    rc=$?
    if [ "$rc" -eq 124 ]; then TMO=$((TMO + 1)); else TMO=0; fi
    if grep -v 'FX3ADB ev=adbd_stderr' "$O" | grep -qE 'cold_takeover_abort|kickoff_blocked|boot_link_dropped.*pll_on=1|FX3SEL E5AO fifo_first|missing tearcheck ops|handle DSI FIFO underflow|vblank.*failed ret:-110|PANEL_DEAD|mismatch: 0x|read status failed|rcg didn.t update|PLL turned on before configuring PHY|kickoff timed out|reg-dump logging time|debug-bus logging|Kernel panic|Internal error: Oops|loglevel'; then
      FAULT=1; log "FAULT marker at $(elapsed)s"; break
    fi
    if [ "$TMO" -ge 2 ]; then FAULT=1; log "ADB shell timeout x2 at $(elapsed)s"; break; fi
    sleep 2
  done
  timeout 6 "$ADB" -s "$S" shell dmesg > "$RUN/live-dmesg.txt" 2>&1 || true
  grep -aE 'FX3SEL E5AO (intf_te_fallback|boot_ctl|boot_ctl_stopped|boot_pll_on|boot_link_dropped|cold_takeover_ready|panel_reset|pps_first|stream_first|fifo_first|cold_dsi_enable|delayed_status)|backlight_on' \
    "$RUN/live-dmesg.txt" > "$RUN/markers.txt" 2>/dev/null || true
  log "markers captured: $(wc -l < "$RUN/markers.txt") lines"
  if [ "$FAULT" = 0 ]; then
    timeout 5 "$ADB" -s "$S" reboot >/dev/null 2>&1 || log "bounded reboot did not return"
  fi
else
  log "NO 5.15 ADB by 28 s - likely early bind/panic; do not retransmit"
fi

STOCK=0
FORCED=0
while [ "$(elapsed)" -lt 90 ]; do
  R=$(timeout 3 "$ADB" -s "$S" shell uname -r 2>/dev/null | tr -d '\r')
  B=$(timeout 3 "$ADB" -s "$S" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
  case "$R" in 4.19*) [ "$B" = 1 ] && { STOCK=1; break; } ;; esac
  if [ "$(elapsed)" -ge 38 ] && [ $(( $(elapsed) % 6 )) -eq 0 ]; then
    FORCED=1; log "STOCK NOT BACK - FORCE RESET NOW (power 10-15 s) elapsed=$(elapsed)s"
  fi
  sleep 1
done

if [ "$STOCK" = 1 ]; then
  NEWID=$(timeout 4 "$ADB" -s "$S" shell cat /proc/sys/kernel/random/boot_id | tr -d '\r')
  log "stock returned boot_id=$NEWID live=$LIVE fault=$FAULT forced=$FORCED"
  printf 'serial=%s\nkernel=%s\nboot_completed=1\nboot_id=%s\n' "$S" \
    "$(timeout 4 "$ADB" -s "$S" shell uname -r | tr -d '\r')" "$NEWID" > "$RUN/identity-post.txt"
  timeout 90 "$ADB" -s "$S" exec-out su -c "cat $BLK" > "$RUN/oplusreserve5-post.img" || log "post image failed"
  if [ -s "$RUN/oplusreserve5-post.img" ]; then
    sha256sum "$RUN/oplusreserve5-post.img" > "$RUN/post.sha256"
    dd if="$RUN/oplusreserve5-post.img" of="$RUN/oplusreserve5-post-tail.img" bs=1048576 skip=62 count=2 status=none
    sha256sum "$RUN/oplusreserve5-post-tail.img" > "$RUN/post-tail.sha256"
    python3 "$F/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py" \
      "$RUN/oplusreserve5-post.img" > "$RUN/parse.json" 2> "$RUN/parse.err" || true
    log "post=$(cat "$RUN/post.sha256")"
  fi
  timeout 10 "$ADB" -s "$S" exec-out su -c 'tar -C /sys/fs/pstore -cf - . 2>/dev/null' > "$RUN/pstore.tar" 2>/dev/null || true
else
  log "stock did not return within 90 s; preserve evidence and force-reset"
fi

if [ "$LIVE" = 1 ] && [ "$FAULT" = 0 ] && [ "$STOCK" = 1 ] && [ "$FORCED" = 0 ]; then
  echo 0 > "$RUN/result.code"
else
  echo 6 > "$RUN/result.code"
fi
log "run dir $RUN"
