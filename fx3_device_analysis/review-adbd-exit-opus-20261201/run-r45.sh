#!/usr/bin/env bash
# r45 single-run validation on a second PEDM00 over USB.
# Standing authorization: fx3_device_analysis/DEVICE_AUTHORIZATION.md.
# One run only: no flash, no slot/vbmeta change, no retries. STOP is restored on exit.
set -u

cd /home/bruce/kernel_build || exit 1
IMG=fx3_device_analysis/review-adbd-exit-opus-20261201/r45-offline/r40.img
IMG_SHA=5a068c910ee74643901ce33a04c42dacfdf8b1936c8e10f3239dcf5701553140
RUN=fx3_device_analysis/e4f-r45-run-$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$RUN/raw" "$RUN/logs"
STOP=fx3_device_analysis/exp-boot1/device-logs/STOP_ALL_TESTS
STOP_SHA=9fe56e437bed800b0b9b6f0d4bbf792a73452369a04840c4fb43ff9673496879
log() { printf '%s %s\n' "$(date -u +%H:%M:%SZ)" "$*" | tee -a "$RUN/logs/run.log"; }
die() { log "ABORT: $*"; exit 2; }

restore_stop() {
    if [ -f "$RUN/STOP_ALL_TESTS.archived" ]; then
        cp -p "$RUN/STOP_ALL_TESTS.archived" "$STOP"
        sha256sum "$STOP" >> "$RUN/logs/run.log"
    fi
    [ -n "${LSUSB_PID:-}" ] && kill "$LSUSB_PID" 2>/dev/null
    [ -n "${TRACK_PID:-}" ] && kill "$TRACK_PID" 2>/dev/null
}
trap restore_stop EXIT

[ -f "$IMG" ] || die "image missing: $IMG"
GOT=$(sha256sum "$IMG" | awk '{print $1}')
[ "$GOT" = "$IMG_SHA" ] || die "image sha mismatch: $GOT"
log "run=$RUN image=$IMG sha=$GOT"

# Exactly one adb device, already on stock and authorized.
mapfile -t DEVS < <(adb devices | awk 'NR>1 && $2=="device"{print $1}')
[ "${#DEVS[@]}" -eq 1 ] || die "expected exactly one authorized adb device, got ${#DEVS[@]}"
S=${DEVS[0]}
log "serial=$S"

KERNEL=$(timeout 15 adb -s "$S" shell uname -r | tr -d '\r')
BOOTSTATE=$(timeout 15 adb -s "$S" shell getprop ro.boot.verifiedbootstate | tr -d '\r')
FINGERPRINT=$(timeout 15 adb -s "$S" shell getprop ro.build.fingerprint | tr -d '\r')
RELEASE=$(timeout 15 adb -s "$S" shell getprop ro.build.version.release | tr -d '\r')
printf 'serial=%s\nkernel=%s\nrelease=%s\nverifiedbootstate=%s\nfingerprint=%s\n' \
    "$S" "$KERNEL" "$RELEASE" "$BOOTSTATE" "$FINGERPRINT" | tee "$RUN/identity-pre.txt"
[ "${KERNEL#4.19}" != "$KERNEL" ] || die "not stock 4.19: $KERNEL"
[ "$BOOTSTATE" = "orange" ] || die "verifiedbootstate is not orange: $BOOTSTATE"
case "$FINGERPRINT" in
    *OP4E5D:17/CP2A.260605.016*) : ;;
    *) log "WARN: fingerprint differs from the r44 source build: $FINGERPRINT" ;;
esac

# reserve5 block device and size.
BLK=$(timeout 20 adb -s "$S" shell su -c 'readlink -f /dev/block/by-name/oplusreserve5 2>/dev/null' | tr -d '\r')
[ -n "$BLK" ] || BLK=/dev/block/sdf17
SIZE=$(timeout 20 adb -s "$S" shell su -c "blockdev --getsize64 $BLK" | tr -d '\r')
case "$SIZE" in ''|*[!0-9]*) die "cannot read reserve5 size via $BLK (need stock root/su and the host adb key)";; esac
[ "$SIZE" -ge 67108864 ] || die "reserve5 too small: $SIZE bytes via $BLK"
TAIL_MB=$((SIZE / 1048576 - 2))
log "reserve5=$BLK size=$SIZE tail_seek_mb=$TAIL_MB"

# STOP + pre-image (only the tail is cleared).
if [ -f "$STOP" ]; then
    mv "$STOP" "$RUN/STOP_ALL_TESTS.archived"
else
    cp -p fx3_device_analysis/e4f-r44-run-20261201T100939Z/STOP_ALL_TESTS.archived "$RUN/STOP_ALL_TESTS.archived"
fi
sha256sum "$RUN/STOP_ALL_TESTS.archived" | tee -a "$RUN/logs/run.log"
[ "$(sha256sum "$RUN/STOP_ALL_TESTS.archived" | awk '{print $1}')" = "$STOP_SHA" ] || die "STOP hash mismatch"

timeout 90 adb -s "$S" shell su -c "dd if=/dev/zero of=$BLK bs=1048576 seek=$TAIL_MB count=2 conv=notrunc 2>/dev/null" || die "tail clear failed"
timeout 180 adb -s "$S" exec-out su -c "cat $BLK" > "$RUN/raw/oplusreserve5-pre.img" || die "pre-image capture failed"
[ -s "$RUN/raw/oplusreserve5-pre.img" ] || die "empty pre-image"
sha256sum "$RUN/raw/oplusreserve5-pre.img" > "$RUN/pre.sha256"
cat "$RUN/pre.sha256"

# Host-side USB / transport tracking before the boot.
( while true; do printf '%s %s\n' "$(date -u +%H:%M:%S.%3N)" "$(lsusb -d 22d9:2767 2>/dev/null)"; sleep 0.5; done ) > "$RUN/logs/lsusb.log" 2>&1 &
LSUSB_PID=$!
timeout 240 adb track-devices -l > "$RUN/logs/track-devices.log" 2>&1 &
TRACK_PID=$!

timeout 30 adb -s "$S" reboot bootloader || die "reboot bootloader failed"
for _ in $(seq 1 40); do fastboot devices | grep -q "$S" && break; sleep 1; done
fastboot devices | tee "$RUN/logs/fastboot-devices.txt"
timeout 180 fastboot -s "$S" boot "$IMG" 2>&1 | tee "$RUN/logs/fastboot-boot.txt" || die "fastboot boot failed"

LIVE=0; UNAUTH=0; STOCK=0
for _ in $(seq 1 260); do
    STATE=$(timeout 5 adb devices | awk -v s="$S" '$1==s{print $2}')
    if [ "$STATE" = "unauthorized" ]; then UNAUTH=1; break; fi
    if [ "$STATE" = "device" ]; then
        R=$(timeout 8 adb -s "$S" shell uname -r 2>/dev/null | tr -d '\r' | head -1)
        log "adb device, uname=$R"
        case "$R" in
            5.15*) LIVE=1 ;;
            4.19*) STOCK=1 ;;
            *)     LIVE=1 ;;
        esac
        break
    fi
    sleep 0.5
done

if [ "$LIVE" = 1 ]; then
    log "5.15 ADB transport is up; capturing proof"
    timeout 15 adb devices -l | tee "$RUN/logs/adb-devices-live.txt"
    timeout 20 adb -s "$S" shell 'id; uname -a; getprop ro.serialno; getprop ro.build.version.release; getprop sys.boot_completed; getprop init.svc.adbd; getprop sys.usb.config' 2>&1 | tee "$RUN/logs/live-identity.txt"
    timeout 20 adb -s "$S" shell 'cat /proc/cmdline 2>/dev/null | tr " " "\n" | grep fx3' 2>&1 | tee "$RUN/logs/live-cmdline.txt"
    timeout 20 adb -s "$S" shell 'ls -l /dev/usb-ffs/adb /dev/usb-ffs/adb/ep0 2>&1; ls -l /data/misc/adb/adb_keys 2>&1' 2>&1 | tee "$RUN/logs/live-usb.txt"
    timeout 10 lsusb -d 22d9:2767 2>&1 | tee "$RUN/logs/lsusb-live.txt"
elif [ "$UNAUTH" = 1 ]; then
    log "5.15 transport is unauthorized; not changing keys"
    timeout 10 adb devices -l | tee "$RUN/logs/adb-devices-unauth.txt"
    timeout 10 lsusb -d 22d9:2767 2>&1 | tee "$RUN/logs/lsusb-unauth.txt"
else
    log "no transport within 130 s (live=0 stock=$STOCK unauth=0)"
fi

# Wait for the stock fallback so reserve5 can be read (the 5.15 window ends first).
if [ "$STOCK" = 0 ]; then
    for _ in $(seq 1 360); do
        STATE=$(timeout 5 adb devices | awk -v s="$S" '$1==s{print $2}')
        if [ "$STATE" = "device" ]; then
            R=$(timeout 5 adb -s "$S" shell uname -r 2>/dev/null | tr -d '\r' | head -1)
            if [ "${R#4.19}" != "$R" ]; then STOCK=1; log "stock 4.19 is back"; break; fi
        fi
        sleep 0.5
    done
fi
[ "$STOCK" = 1 ] || die "no stock fallback; reserve5 post capture skipped (restore STOP manually if needed)"

timeout 30 adb -s "$S" shell 'getprop sys.boot_completed; uname -r; cat /proc/sys/kernel/random/boot_id' | tee "$RUN/identity-post.txt"
MARK_SKIP=$((SIZE / 4096 - 1))
timeout 30 adb -s "$S" exec-out su -c "dd if=$BLK bs=4096 skip=$MARK_SKIP count=1 2>/dev/null" > "$RUN/raw/marker-page.bin"
timeout 180 adb -s "$S" exec-out su -c "cat $BLK" > "$RUN/raw/oplusreserve5-post.img"
TAIL_SKIP=$((SIZE / 4096 - 512))
dd if="$RUN/raw/oplusreserve5-post.img" of="$RUN/raw/tail-post.bin" bs=4096 skip=$TAIL_SKIP count=512 status=none
sha256sum "$RUN/raw/oplusreserve5-post.img" "$RUN/raw/tail-post.bin" "$RUN/raw/marker-page.bin" | tee "$RUN/post.sha256"
strings -n 6 "$RUN/raw/marker-page.bin" | head -6 | tee "$RUN/logs/marker.txt"
python3 fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py "$RUN/raw/tail-post.bin" -o "$RUN/tail-parse" > "$RUN/logs/parse.txt" 2>&1 || true
tail -8 "$RUN/logs/parse.txt"
rg -n 'FX3ADB|EARLY_ADB' "$RUN/tail-parse/reserve5-log.txt" | tee "$RUN/logs/fx3adb.txt" | tail -80

if [ "$LIVE" = 1 ]; then
    log "RESULT: authenticated 5.15 ADB observed"
else
    log "RESULT: no authenticated 5.15 ADB in this run"
fi
log "DONE run=$RUN"
