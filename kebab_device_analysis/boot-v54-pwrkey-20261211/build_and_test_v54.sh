#!/usr/bin/env bash
set -euo pipefail
export PATH="/usr/sbin:/sbin:$PATH"
ROOT=/home/bruce/kernel_build
WORK="$ROOT/kebab_device_analysis/boot-v54-pwrkey-20261211"
OUT="$WORK/out"
CAP="$WORK/capture"
mkdir -p "$OUT" "$CAP"

IN_IMG=/home/bruce/kernel_sm8250_5.15/out/kebab/boot-kebab-v53-pure.img
OUT_IMG=/home/bruce/kernel_sm8250_5.15/out/kebab/boot-kebab-v54-pure.img
PON_KO=/home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/qpnp_power_on.ko

echo "=== 1. Cohort-reconcile gate for qpnp_power_on.ko against v53-pure ==="
python3 "$ROOT/fx3_device_analysis/review-dwc3-lpm-smbfix-20261210/cohort-reconcile.py" \
  --boot "$IN_IMG" \
  --module "$PON_KO" \
  --kernel-symvers "$ROOT/fx3_device_analysis/review-ksu-20261205/impl/vmlinux.symvers-ksu-v3.2.2" \
  --json "$OUT/reconcile.json"

echo "=== 2. Pack boot-kebab-v54-pure.img (v53-pure + qpnp_power_on.ko) ==="
python3 - "$IN_IMG" "$PON_KO" "$OUT_IMG" << 'EOF'
import hashlib, struct, subprocess, sys, zlib
from pathlib import Path

in_img, pon_ko, out_img = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
PAGE = 4096
TRAILER = b"TRAILER!!!"
align = lambda v, p=PAGE: (v + p - 1) & ~(p - 1)

blob = in_img.read_bytes()
magic, ksize, kaddr, rsize, raddr, ssize, saddr, tags, psize, hver, osver = struct.unpack("<8s10I", blob[:48])
rec_sz = struct.unpack("<I", blob[1632:1636])[0]
dtb_sz, dtb_addr = struct.unpack("<IQ", blob[1648:1660])
off_k = psize
off_r = off_k + align(ksize, psize)
off_s = off_r + align(rsize, psize)
off_rec = off_s + align(ssize, psize)
off_dtb = off_rec + align(rec_sz, psize)

header = bytearray(blob[:psize])
dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
cpio = dec.decompress(blob[off_r:off_r+rsize])
footer = dec.unused_data
assert footer.endswith(b"#BOOTCONFIG\n"), "Missing #BOOTCONFIG footer"

entries = []
pos = 0
max_ino = 0
template_fields = None
already_has_pon = False

while pos + 110 <= len(cpio):
    fields = [int(cpio[pos+6+i*8:pos+14+i*8], 16) for i in range(13)]
    fsz, nsz = fields[6], fields[11]
    name = cpio[pos+110:pos+110+nsz-1]
    d0 = align(pos+110+nsz, 4)
    data = cpio[d0:d0+fsz]
    pos = align(d0+fsz, 4)
    if name == TRAILER:
        break
    if fields[0] > max_ino:
        max_ino = fields[0]
    if name == b"lib/modules/5.15/oplus_bsp_tp_custom.ko":
        template_fields = list(fields)
    if name == b"lib/modules/5.15/qpnp_power_on.ko":
        already_has_pon = True
        data = pon_ko.read_bytes()
    elif name == b"lib/modules/5.15/modules.load":
        txt = data.decode()
        if "qpnp_power_on.ko" not in txt.splitlines():
            if not txt.endswith("\n"):
                txt += "\n"
            txt += "qpnp_power_on.ko\n"
        data = txt.encode()
    elif name == b"lib/modules/5.15/modules.dep":
        txt = data.decode()
        if not any(l.startswith("qpnp_power_on.ko:") for l in txt.splitlines()):
            if not txt.endswith("\n"):
                txt += "\n"
            txt += "qpnp_power_on.ko:\n"
        data = txt.encode()
    entries.append((name, fields, data))

assert template_fields is not None, "template ko not found"
if not already_has_pon:
    f = list(template_fields)
    f[0] = max_ino + 1
    entries.append((b"lib/modules/5.15/qpnp_power_on.ko", f, pon_ko.read_bytes()))

def build_rec(name, fields, data):
    f = list(fields)
    f[6] = len(data)
    f[11] = len(name) + 1
    rec = b"070701" + "".join(f"{v:08x}" for v in f).encode() + name + b"\x00"
    rec += b"\x00" * (-len(rec) % 4) + data + b"\x00" * (-len(data) % 4)
    return rec

tf = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(TRAILER)+1, 0]
new_cpio = b"".join(build_rec(n, f, d) for n, f, d in entries) + build_rec(TRAILER, tf, b"")
new_rd = subprocess.run(["gzip", "-9", "-n", "-c"], input=new_cpio, stdout=subprocess.PIPE, check=True).stdout + footer
struct.pack_into("<I", header, 16, len(new_rd))
segs = (blob[off_k:off_k+ksize], new_rd, blob[off_s:off_s+ssize], blob[off_rec:off_rec+rec_sz], blob[off_dtb:off_dtb+dtb_sz])
packed = bytes(header) + b"".join(s + b"\x00" * (-len(s) % psize) for s in segs)
out_img.write_bytes(packed)
print(f"Packed {out_img}: {len(packed)} B sha256={hashlib.sha256(packed).hexdigest()}")
EOF

echo "=== 3. fastboot boot v54-pure on 50a390b0 ==="
fastboot devices
fastboot -s 50a390b0 boot "$OUT_IMG"
T0=$(date +%s)
adb -s 50a390b0 wait-for-device
T1=$(date +%s)
echo "ADB ONLINE at +$((T1 - T0))s!"

adb -s 50a390b0 shell '
echo "=== EARLY LIVE CHECK ==="
echo "uname: $(uname -r) enforce: $(getenforce)"
echo "--- PON & Touch drivers ---"
ls -la /sys/bus/platform/drivers/qcom,qpnp-power-on/ 2>&1 || true
echo "9-004b -> $(readlink /sys/bus/i2c/devices/9-004b/driver 2>/dev/null || echo UNBOUND)"
echo "--- getevent -il (devices + KEY_POWER + ABS_MT) ---"
getevent -il 2>&1 | grep -E "add device|name:|KEY_POWER|KEY_VOLUME|ABS_MT_POSITION" | head -n 45
echo "--- backlight & panel ---"
for f in /sys/class/backlight/*/brightness /sys/class/backlight/*/actual_brightness /sys/class/backlight/*/max_brightness /sys/class/backlight/*/bl_power; do
  [ -e "$f" ] && echo "$f = $(cat "$f" 2>&1)"
done
echo "--- battery / power_supply ---"
for d in /sys/class/power_supply/*; do
  [ -d "$d" ] || continue
  echo "PSU $(basename "$d"): status=$(cat "$d/status" 2>/dev/null) cap=$(cat "$d/capacity" 2>/dev/null) volt=$(cat "$d/voltage_now" 2>/dev/null) online=$(cat "$d/online" 2>/dev/null)"
done
' 2>&1 | tee "$CAP/v54-live.txt"

for i in $(seq 1 60); do
  BC=$(adb -s 50a390b0 shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
  NOW=$(date +%s)
  if [ "$BC" = "1" ]; then
    echo ">>> BOOT COMPLETED at +$((NOW - T0))s! <<<"
    break
  fi
  sleep 2
done

echo "=== 4. Force stay-on + wakeup + inspect display/power/touch/pon ==="
adb -s 50a390b0 shell '
svc power stayon true
settings put system screen_off_timeout 1800000
input keyevent KEYCODE_WAKEUP
sleep 1
echo "=== FINAL CHECK ==="
echo "sys.boot_completed=$(getprop sys.boot_completed) bootanim.exit=$(getprop service.bootanim.exit) enforce=$(getenforce)"
echo "--- backlight after wakeup ---"
for f in /sys/class/backlight/*/brightness /sys/class/backlight/*/actual_brightness /sys/class/backlight/*/max_brightness /sys/class/backlight/*/bl_power; do
  [ -e "$f" ] && echo "$f = $(cat "$f" 2>&1)"
done
echo "--- dumpsys power ---"
dumpsys power 2>&1 | grep -E "mWakefulness=|Display Power:|mScreenBrightness|mStayOn=|mBatteryLevel=|mIsPowered=|mLowPowerMode" | head -n 25
echo "--- dumpsys display ---"
dumpsys display 2>&1 | grep -E "Display State=|mScreenState=|mBrightness=|mActiveModeId=|DisplayDeviceInfo" | head -n 15
echo "--- dumpsys window focus ---"
dumpsys window displays 2>&1 | grep -iE "mCurrentFocus|mFocusedApp" | head -n 6
echo "--- ps display/ui ---"
ps -A | grep -E "surfaceflinger|composer|systemui|launcher|bootanim" | head -n 12
echo "--- dmesg pon/drm/backlight/tp (if readable) ---"
dmesg 2>&1 | grep -iE "qpnp_pon|power-on|pwrkey|backlight|sde|dsi|touchpanel|synaptics" | tail -n 30 || true
' 2>&1 | tee -a "$CAP/v54-live.txt"
