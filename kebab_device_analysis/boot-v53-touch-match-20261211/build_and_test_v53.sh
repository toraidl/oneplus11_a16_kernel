#!/usr/bin/env bash
set -euo pipefail
export PATH="/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:/usr/sbin:/sbin:$PATH"
ROOT=/home/bruce/kernel_build
WORK="$ROOT/kebab_device_analysis/boot-v53-touch-match-20261211"
SRC="$WORK/src"
OUT="$WORK/out"
CAP="$WORK/capture"
mkdir -p "$SRC" "$OUT" "$CAP"

echo "=== 1. Prepare touch_custom source with Find X3 + OnePlus 8T (19805/oplus20828/amb655x) support ==="
cp "$ROOT/oneplus11_a16/vendor/oplus/kernel/touchpanel/oplus_touchscreen_v2/touch_custom/touch.c" "$SRC/touch.c"
cp "$ROOT/oneplus11_a16/vendor/oplus/kernel/touchpanel/oplus_touchscreen_v2/touch_custom/touch.h" "$SRC/touch.h"
patch -p0 "$SRC/touch.c" < "$ROOT/fx3_device_analysis/review-touch-geni-20261205/touch-neon2/touch-custom-s3908-match.patch"

python3 - "$SRC/touch.c" << 'EOF'
from pathlib import Path
import sys
p = Path(sys.argv[1])
text = p.read_text()

old_fb = '''\t\tif (prj_id == 20061 || prj_id == 20062) {
\t\t\tstrlcpy(tp_dsi_display_primary,
\t\t\t\t"mdss_dsi_oplus20061_samsung_1440_3216",
\t\t\t\tMAX_CMDLINE_PARAM_LEN);
\t\t\tpr_info("[TP] fx3 fallback dsi_display0=%s (prj=%d)\\n",
\t\t\t\ttp_dsi_display_primary, prj_id);
\t\t}'''
new_fb = old_fb + ''' else if (prj_id == 19805) {
\t\t\tstrlcpy(tp_dsi_display_primary,
\t\t\t\t"qcom,mdss_dsi_oplus20828samsung_amb655x_1080_2400_cmd:",
\t\t\t\tMAX_CMDLINE_PARAM_LEN);
\t\t\tpr_info("[TP] kebab fallback dsi_display0=%s (prj=%d)\\n",
\t\t\t\ttp_dsi_display_primary, prj_id);
\t\t}'''
assert old_fb in text, "old_fb not found"
text = text.replace(old_fb, new_fb, 1)

old_match = '''\tif (strstr("synaptics-s3908", tp_ic_name) &&
\t    (prj_id == 20061 || prj_id == 20062 ||
\t     strstr(tp_dsi_display_primary, "oplus20061"))) {'''
new_match = '''\tif (strstr("synaptics-s3908", tp_ic_name) &&
\t    (prj_id == 20061 || prj_id == 20062 || prj_id == 19805 ||
\t     strstr(tp_dsi_display_primary, "oplus20061") ||
\t     strstr(tp_dsi_display_primary, "oplus20828") ||
\t     strstr(tp_dsi_display_primary, "amb655x"))) {'''
assert old_match in text, "old_match not found"
text = text.replace(old_match, new_match, 1)

old_cmd = '''\tfx3_populate_dsi_display_primary();
\tprj_id = get_project();'''
new_cmd = '''\tfx3_populate_dsi_display_primary();
\tprj_id = get_project();
\tif (prj_id == 0 &&
\t    (strstr(tp_dsi_display_primary, "oplus20828") ||
\t     strstr(tp_dsi_display_primary, "amb655x"))) {
\t\tprj_id = 19805;
\t\tpr_info("[TP] kebab fallback prj_id=19805 from dsi_display0\\n");
\t}'''
assert old_cmd in text, "old_cmd not found"
text = text.replace(old_cmd, new_cmd, 1)

p.write_text(text)
print("Patched touch.c cleanly!")
EOF

cat > "$SRC/Kbuild" << 'EOF'
oplus_bsp_tp_custom-y := touch.o
obj-m := oplus_bsp_tp_custom.o
ccflags-y += -Wall -Werror -I/home/bruce/kernel_build/oneplus11_a16/vendor/oplus/kernel/touchpanel/oplus_touchscreen_v2 -I/home/bruce/kernel_build/fx3_device_analysis/reserve5-writer-offline/source/vendor-includes -I/home/bruce/kernel_build/fx3_device_analysis/charging-gauge-kbuild-20261208/module/include -I/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/stage1/oplus-overlay/include
EOF

printf "0x5a239a4c\tget_project\t/home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/oplus_project\tEXPORT_SYMBOL\t\n" > "$WORK/extra.symvers"

echo "=== 2. Build oplus_bsp_tp_custom.ko against e5-src ==="
make -C "$ROOT/.kernel-sources/e5-src" -j8 M="$SRC" O="$ROOT/.kernel-sources/e5d9-v8-kernel-out" \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  CONFIG_ARCH_KONA=y CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y \
  KBUILD_EXTRA_SYMBOLS="$WORK/extra.symvers" \
  modules

cp "$SRC/oplus_bsp_tp_custom.ko" "$OUT/oplus_bsp_tp_custom.ko"
llvm-strip --strip-debug "$OUT/oplus_bsp_tp_custom.ko"
sha256sum "$OUT/oplus_bsp_tp_custom.ko"

echo "=== 3. Verify 8/8 export CRCs match original oplus_bsp_tp_custom.ko ==="
VDIR=/home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15
diff -u <(modprobe --show-exports "$VDIR/oplus_bsp_tp_custom.ko" | sort) \
        <(modprobe --show-exports "$OUT/oplus_bsp_tp_custom.ko" | sort)
echo "EXPORT CRC CHECK: 8/8 EXACT MATCH!"

echo "=== 4. Verify cohort-reconcile against v52-pure ==="
python3 "$ROOT/fx3_device_analysis/review-dwc3-lpm-smbfix-20261210/cohort-reconcile.py" \
  --boot /home/bruce/kernel_sm8250_5.15/out/kebab/boot-kebab-v52-pure.img \
  --module "$OUT/oplus_bsp_tp_custom.ko" \
  --kernel-symvers "$ROOT/fx3_device_analysis/review-ksu-20261205/impl/vmlinux.symvers-ksu-v3.2.2" \
  --json "$OUT/reconcile.json"

echo "=== 5. Replace oplus_bsp_tp_custom.ko in v52-pure -> boot-kebab-v53-pure.img ==="
OUT_IMG=/home/bruce/kernel_sm8250_5.15/out/kebab/boot-kebab-v53-pure.img
python3 - /home/bruce/kernel_sm8250_5.15/out/kebab/boot-kebab-v52-pure.img "$OUT/oplus_bsp_tp_custom.ko" "$OUT_IMG" << 'EOF'
import hashlib, struct, subprocess, sys, zlib
from pathlib import Path
in_img, new_ko, out_img = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
PAGE = 4096; TRAILER = b"TRAILER!!!"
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
assert footer.endswith(b"#BOOTCONFIG\n")
entries = []; pos = 0; replaced = False
ko_bytes = new_ko.read_bytes()
while pos + 110 <= len(cpio):
    fields = [int(cpio[pos+6+i*8:pos+14+i*8], 16) for i in range(13)]
    fsz, nsz = fields[6], fields[11]
    name = cpio[pos+110:pos+110+nsz-1]
    d0 = align(pos+110+nsz, 4)
    data = cpio[d0:d0+fsz]
    pos = align(d0+fsz, 4)
    if name == TRAILER: break
    if name == b"lib/modules/5.15/oplus_bsp_tp_custom.ko":
        data = ko_bytes
        replaced = True
    entries.append((name, fields, data))
assert replaced, "oplus_bsp_tp_custom.ko not found in v52!"
def build_rec(name, fields, data):
    f = list(fields); f[6] = len(data); f[11] = len(name) + 1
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

echo "=== 6. fastboot boot v53-pure on 50a390b0 ==="
if ! fastboot devices | grep -q "^50a390b0"; then
  if adb devices | grep -q "^50a390b0"; then
    echo "50a390b0 is in ADB mode; rebooting to bootloader..."
    adb -s 50a390b0 reboot bootloader
    for i in $(seq 1 30); do
      if fastboot devices | grep -q "^50a390b0"; then
        break
      fi
      sleep 1
    done
  fi
fi
fastboot devices
fastboot -s 50a390b0 boot "$OUT_IMG"
T0=$(date +%s)
adb -s 50a390b0 wait-for-device
T1=$(date +%s)
echo "ADB ONLINE at +$((T1 - T0))s!"

adb -s 50a390b0 shell '
echo "=== LIVE TOUCH CHECK ==="
echo "uname: $(uname -r) enforce: $(getenforce)"
echo "9-004b -> $(readlink /sys/bus/i2c/devices/9-004b/driver 2>/dev/null || echo UNBOUND)"
ls -la /sys/bus/i2c/drivers/ | grep -iE "syna|s3908|tcm|tp" || true
echo "--- getevent -il ---"
getevent -il 2>&1 | grep -E "add device|name:|ABS_MT_POSITION" | head -n 30
echo "--- /proc/touchpanel ---"
ls -la /proc/touchpanel/ 2>&1 | head -n 15 || true
' 2>&1 | tee "$CAP/touch-check.txt"

for i in $(seq 1 45); do
  BC=$(adb -s 50a390b0 shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
  NOW=$(date +%s)
  if [ "$BC" = "1" ]; then
    echo ">>> BOOT COMPLETED at +$((NOW - T0))s! <<<"
    break
  fi
  sleep 2
done

adb -s 50a390b0 shell '
echo "=== FINAL CHECK ==="
echo "sys.boot_completed=$(getprop sys.boot_completed) bootanim.exit=$(getprop service.bootanim.exit) enforce=$(getenforce)"
echo "9-004b -> $(readlink /sys/bus/i2c/devices/9-004b/driver 2>/dev/null || echo UNBOUND)"
getevent -il 2>&1 | grep -E "add device|name:"
dumpsys window displays 2>&1 | grep -iE "mCurrentFocus|mFocusedApp" | head -n 6
' 2>&1 | tee -a "$CAP/touch-check.txt"
