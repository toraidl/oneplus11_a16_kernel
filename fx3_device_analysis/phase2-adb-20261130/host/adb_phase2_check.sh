#!/usr/bin/env bash
# phase2-adb host acceptance probe.
#
# DEVICE OPERATION: run this ONLY after an explicitly authorized `fastboot
# boot` of adb_r1/phase2-adb.img and only while the 60 s ADB window is open.
# It does not flash, unlock or write any partition; it only talks to the
# temporary gadget over ADB.
#
# Expected gadget:
#   VID:PID   18d1:4ee7   (udev 51-android.rules -> MODE 0660 GROUP plugdev)
#   iface     0xff/0x42/0x01, 2 bulk endpoints
#   serial    FX3ADB0001
#   window    ~60 s after UDC bind, then the init kexecs to the stock reader
#
# Exit: 0 all checks passed, 1 a check failed, 2 timeout/no gadget, 3 tooling.
set -u

SERIAL="${ADB_SERIAL:-FX3ADB0001}"
WAIT="${1:-45}"

fail=0
say() { printf '%s\n' "$*"; }
ok() { printf 'PASS  %s\n' "$*"; }
bad() { printf 'FAIL  %s\n' "$*"; fail=1; }

command -v adb >/dev/null 2>&1 || { say "adb not found in PATH"; exit 3; }

say "== waiting up to ${WAIT}s for 18d1:4ee7 / serial ${SERIAL} =="
deadline=$(( $(date +%s) + WAIT ))
seen=0
while [ "$(date +%s)" -lt "$deadline" ]; do
    if command -v lsusb >/dev/null 2>&1 && lsusb -d 18d1:4ee7 >/dev/null 2>&1; then
        seen=1
        break
    fi
    if adb devices 2>/dev/null | awk 'NR>1 {print $1}' | grep -qx "$SERIAL"; then
        seen=1
        break
    fi
    sleep 1
done
if [ "$seen" -eq 0 ]; then
    say "no 18d1:4ee7 / ${SERIAL}; current adb devices:"
    adb devices -l || true
    exit 2
fi
ok "gadget visible"

if command -v lsusb >/dev/null 2>&1; then
    lsusb -d 18d1:4ee7 || true
    # Interface fingerprint; needs read access (plugdev/root).
    if lsusb -d 18d1:4ee7 -v 2>/dev/null | grep -q 'bInterfaceClass.*Vendor Specific Class'; then
        ok "lsusb: vendor-specific interface present"
    fi
fi

say "== adb devices -l =="
adb devices -l || bad "adb devices failed"

state="$(adb -s "$SERIAL" get-state 2>&1 || true)"
[ "$state" = "device" ] && ok "transport state=device" || bad "transport state=${state}"

out="$(adb -s "$SERIAL" shell echo hello 2>&1 || true)"
printf '%s' "$out" | grep -qx 'hello' && ok "shell echo hello" \
    || bad "shell echo hello -> '${out}'"

out="$(adb -s "$SERIAL" shell uname 2>&1 || true)"
printf '%s' "$out" | grep -q '5\.15\.197' && ok "shell uname -> ${out}" \
    || bad "shell uname -> '${out}'"

out="$(adb -s "$SERIAL" shell id 2>&1 || true)"
printf '%s' "$out" | grep -q 'uid=0' && ok "shell id -> ${out}" \
    || bad "shell id -> '${out}'"

out="$(adb -s "$SERIAL" shell cat /proc/version 2>&1 | head -n 1 || true)"
[ -n "$out" ] && ok "shell cat /proc/version -> ${out}" \
    || bad "shell cat /proc/version empty"

say "== optional kernel view (last 15 kmsg records) =="
adb -s "$SERIAL" shell dmesg 2>&1 | tail -n 15 || true

say "== closing the window early so the init can kexec to the stock reader =="
adb -s "$SERIAL" shell phase2-exit 2>&1 || true

if [ "$fail" -ne 0 ]; then
    say ""
    say "Troubleshooting:"
    say "  ADB_TRACE=usb,transport,packets adb devices -l"
    say "  host sees 18d1:4ee7 but no serial  -> CNXN/descriptor issue; check FX3ADB dmesg lines"
    say "  serial present, state offline      -> CNXN version/banner or OKAY/WRTE id mismatch"
    say "  shell hangs                        -> ep1/ep2 direction or WRTE/OKAY framing"
    say "  device disconnects/reset           -> check for arm-smmu context fault"
    exit 1
fi
say "ALL CHECKS PASSED"
exit 0
