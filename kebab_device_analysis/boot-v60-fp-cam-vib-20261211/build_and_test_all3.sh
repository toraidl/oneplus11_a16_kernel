#!/usr/bin/env bash
set -euo pipefail

ROOT=/home/bruce/kernel_build
PLATFORM="$ROOT/oneplus11_a16/kernel_platform"
KS="$PLATFORM/msm-kernel"
KOUT="$ROOT/.kernel-sources/e5d9-v8-kernel-out"
KONA_OUT="$PLATFORM/out/kona-thinlto/msm-kernel"
E5SRC="$ROOT/.kernel-sources/e5-src"
CLANG="$PLATFORM/prebuilts/clang/host/linux-x86/clang-r450784e/bin"
KERNEL_SYMVERS="$ROOT/fx3_device_analysis/review-ksu-20261205/impl/vmlinux.symvers-ksu-v3.2.2"
RECONCILE="$ROOT/fx3_device_analysis/review-dwc3-lpm-smbfix-20261210/cohort-reconcile.py"

BRINGUP="$ROOT/fx3_device_analysis/bringup-20261207"
BOOT52="$BRINGUP/display-wrptr-20261208/boot52-merged"
R5="$BRINGUP/fp-ofp-fix-20261211/r5"

USBPD_DIR="$ROOT/kebab_device_analysis/boot-v62-cam-fp-20261211/fix-usbpd-iio-bind"
AW_DIR="$ROOT/kebab_device_analysis/boot-v60-fp-cam-vib-20261211/src/aw8697"
OUT_DIR="$ROOT/kebab_device_analysis/boot-v60-fp-cam-vib-20261211/out"

IN_BOOT="$ROOT/out/sm8250-s2idle-baseline-20261213/boot-kebab-5.15-ksulkm-v3.3.2-vidc-r12-aw8697-r3-20261214.img"
OUT_BOOT="$ROOT/out/sm8250-s2idle-baseline-20261213/boot-kebab-5.15-ksulkm-v3.3.2-vidc-r12-aw8697-r5-usbpd-drm-qseed-20261214.img"

export PATH="$CLANG:/usr/sbin:/sbin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

echo "=== 1. Build usbpd.ko (rdo_h_show / received_pdos bounds fix) ==="
make -C "$KS" O="$KONA_OUT" M="$USBPD_DIR" KBUILD_EXTRA_SYMBOLS="$BRINGUP/all-exports.symvers" -j8 modules >"$OUT_DIR/usbpd-build-r2.log" 2>&1
llvm-strip --strip-debug -o "$OUT_DIR/usbpd.ko" "$USBPD_DIR/usbpd.ko"
sha256sum "$OUT_DIR/usbpd.ko"
python3 "$RECONCILE" --boot "$IN_BOOT" --module "$OUT_DIR/usbpd.ko" --kernel-symvers "$KERNEL_SYMVERS"

echo "=== 2. Build aw8697.ko r5 (AW8697 GO=1->prime FIFO + glb_state==0 re-arm + multi-chunk stream) ==="
make -C "$KS" O="$KONA_OUT" M="$AW_DIR" KBUILD_EXTRA_SYMBOLS="$BRINGUP/all-exports.symvers" -j8 modules >"$OUT_DIR/aw8697-build-r5.log" 2>&1
llvm-strip --strip-debug -o "$OUT_DIR/aw8697.ko" "$AW_DIR/aw8697.ko"
sha256sum "$OUT_DIR/aw8697.ko"
python3 "$RECONCILE" --boot "$IN_BOOT" --module "$OUT_DIR/aw8697.ko" --kernel-symvers "$KERNEL_SYMVERS"

echo "=== 3. Build msm_drm.ko (VIG CSC state-dup pointer fix + 4.19 SCALER_V2 compat + CSC reg dump) ==="
TMPWORK=$(mktemp -d /tmp/sm8250-drm-csc.XXXXXX)
trap 'rm -rf -- "$TMPWORK"' EXIT
BSRC="$TMPWORK/display-drivers"
cp -a "$BRINGUP/adfr-oplus-fix/work/ref-baseline" "$BSRC"

patches=(
    "$BRINGUP/adfr-oplus-fix/patches/0004-display-oplus-adfr-config.patch"
    "$BRINGUP/adfr-oplus-fix/patches/0005-kona-5.15-adfr-build-and-pinctrl-fixes.patch"
    "$BRINGUP/boot38-brightness/patches/0006-brightness-fallback.patch"
    "$BRINGUP/boot38-brightness/patches/0007-adfr-pre-switch-dms.patch"
    "$BRINGUP/display-60hz-garble/patches/0010-dms-fps-idle-and-te1-fix.patch"
    "$BOOT52/0012-s6e3hc3-resolution-switch-guard.patch"
    "$BOOT52/0014-s6e3hc3-seamless-switch.patch"
    "$BRINGUP/display-lp1-deadlock-20261208/0001-drain-sde-event-worker-outside-rc-lock.patch"
    "$BRINGUP/display-lp1-deadlock-20261208/0002-skip-stale-sde-idle-work-during-autorefresh.patch"
    "$BOOT52/0001-dsi-cmd-mode-no-async-soft-reset-and-throttle-underflow.patch"
    "$BOOT52/0002-dsi-fix-s6e3hc3-seamless-fallback-clk-phy-balance.patch"
    "$BOOT52/0003-dsi-propagate-dma-cmd-timeout-to-abort-cmd-set.patch"
    "$BOOT52/0004-sde-wait-tx-complete-before-dms-dce-disable.patch"
    "$R5/0005-ofp-legacy-fppress-isolated.patch"
)
for delta in "${patches[@]}"; do
    patch --batch --forward --fuzz=0 -d "$BSRC" -p1 -i "$delta"
done

python3 - "$BSRC" << 'EOF'
from pathlib import Path
import sys

bsrc = Path(sys.argv[1])

# 3a. Universal SM8250 10/11/12-bit DCS big-endian DBV
dp = bsrc / "msm/dsi/dsi_panel.c"
t = dp.read_text()
old_dbv = """\tif (!panel->bl_config.bl_inverted_dbv && panel->name &&
\t    strstr(panel->name, "S6E3HC3")) {
\t\tpanel->bl_config.bl_inverted_dbv = true;
\t\tDSI_INFO("FX3SEL E5BH S6E3HC3 big-endian DBV enabled\\n");
\t}"""
new_dbv = """\tif (!panel->bl_config.bl_inverted_dbv &&
\t    panel->bl_config.type == DSI_BACKLIGHT_DCS &&
\t    panel->bl_config.bl_max_level > 0xff) {
\t\tpanel->bl_config.bl_inverted_dbv = true;
\t\tDSI_INFO("[%s] SM8250 4.19-compat big-endian DBV enabled (bl_max=%u)\\n",
\t\t\t panel->name ? panel->name : "panel",
\t\t\t panel->bl_config.bl_max_level);
\t}"""
assert old_dbv in t, "old_dbv anchor not found"
dp.write_text(t.replace(old_dbv, new_dbv, 1))

# 3b. VIG SOLO (disable SmartDMA multirect on VIG while keeping DMA0..3 multirect)
cat_p = bsrc / "msm/sde/sde_hw_catalog.c"
ct = cat_p.read_text()
inc_anchor = "#include <soc/qcom/of_common.h>"
param_code = """#include <soc/qcom/of_common.h>
#include <linux/moduleparam.h>

static bool sm8250_vig_multirect;
module_param(sm8250_vig_multirect, bool, 0444);
MODULE_PARM_DESC(sm8250_vig_multirect,
\t\t "Allow SmartDMA multirect on VIG SSPPs (default false: VIG SOLO, DMA multirect)");"""
assert inc_anchor in ct, "of_common.h anchor not found"
ct = ct.replace(inc_anchor, param_code, 1)

old_sdma = """\t\tsspp->type = SSPP_TYPE_VIG;
\t\tset_bit(SDE_PERF_SSPP_QOS, &sspp->perf_features);"""
new_sdma = """\t\tsspp->type = SSPP_TYPE_VIG;
\t\tif (!sm8250_vig_multirect) {
\t\t\tsblk->smart_dma_priority = 0;
\t\t\tif (sde_cfg->smart_dma_rev)
\t\t\t\tclear_bit(sde_cfg->smart_dma_rev, &sspp->features);
\t\t}
\t\tset_bit(SDE_PERF_SSPP_QOS, &sspp->perf_features);"""
assert old_sdma in ct, "old_sdma anchor not found"
ct = ct.replace(old_sdma, new_sdma, 1)

# 3b2. Universal SM8250 fallback for qseed_hw_rev when 4.19 DTB lacks qcom,sde-qseed-scalar-version:
#      Without qseed_hw_rev (0x3000 on SM8250 QSEED3Lite), sde_init_scaler_blk() is skipped
#      (scaler_blk.version == 0 < 0x2004), so sde_hw_setup_scaler3() picks QSEED3 LUT loader
#      instead of QSEED3Lite LUT loader, leaving LUT RAM all-zero -> Y=U=V=0 -> pure green YV12!
old_qrev = """\t} else if (!strcmp(type, "qseedv3lite")) {
\t\tcfg->qseed_sw_lib_rev = SDE_SSPP_SCALER_QSEED3LITE;"""
new_qrev = """\t} else if (!strcmp(type, "qseedv3lite")) {
\t\tcfg->qseed_sw_lib_rev = SDE_SSPP_SCALER_QSEED3LITE;
\t\tif (!cfg->qseed_hw_rev)
\t\t\tcfg->qseed_hw_rev = 0x3000;"""
assert old_qrev in ct, "old_qrev anchor not found in sde_hw_catalog.c"
ct = ct.replace(old_qrev, new_qrev, 1)

cat_p.write_text(ct)

# 3c. Fix sde_plane_duplicate_state() dangling csc_usr_ptr/csc_ptr & 4.19 SCALER_V2 copy_from_user
sp = bsrc / "msm/sde/sde_plane.c"
st = sp.read_text()

old_dup = """\t/* duplicate value helper */
\tmsm_property_duplicate_state(&psde->property_info, old_state, pstate,
\t\t\t&pstate->property_state, pstate->property_values);"""
new_dup = """\t/* duplicate value helper */
\tmsm_property_duplicate_state(&psde->property_info, old_state, pstate,
\t\t\t&pstate->property_state, pstate->property_values);

\t/* Re-anchor self-referential CSC pointers copied by memcpy */
\tif (old_state->csc_usr_ptr == &old_state->csc_cfg)
\t\tpstate->csc_usr_ptr = &pstate->csc_cfg;
\tif (old_state->csc_ptr == &old_state->csc_cfg)
\t\tpstate->csc_ptr = &pstate->csc_cfg;"""
assert old_dup in st, "old_dup anchor not found in sde_plane.c"
st = st.replace(old_dup, new_dup, 1)

old_scl = """\tif (copy_from_user(&scale_v2, usr, sizeof(scale_v2))) {
\t\tSDE_ERROR_PLANE(psde, "failed to copy scale data\\n");
\t\treturn;
\t}"""
new_scl = """\tmemset(&scale_v2, 0, sizeof(scale_v2));
\tif (copy_from_user(&scale_v2, usr,
\t\t\toffsetof(struct sde_drm_scaler_v2, de_lpf_flags))) {
\t\tSDE_ERROR_PLANE(psde, "failed to copy scale data\\n");
\t\treturn;
\t}"""
assert old_scl in st, "old_scl anchor not found in sde_plane.c"
st = st.replace(old_scl, new_scl, 1)
sp.write_text(st)

# 3d. Register VIG csc_blk in sde_dbg dump ranges so 0xaa00/0xca00 are readable via debugfs
sspp = bsrc / "msm/sde/sde_hw_sspp.c"
sst = sspp.read_text()
old_dbg = """\t\tif (test_bit(SDE_SSPP_VIG_GAMUT, &hw_pipe->cap->features)) {
\t\t\tsde_dbg_reg_register_dump_range(SDE_DBG_NAME, cfg->sblk->gamut_blk.name,
\t\t\t\thw_pipe->hw.blk_off + cfg->sblk->gamut_blk.base,
\t\t\t\thw_pipe->hw.blk_off + cfg->sblk->gamut_blk.base + VIG_GAMUT_SIZE,
\t\t\t\thw_pipe->hw.xin_id);
\t\t}"""
new_dbg = """\t\tif (test_bit(SDE_SSPP_CSC, &hw_pipe->cap->features) ||
\t\t\t\ttest_bit(SDE_SSPP_CSC_10BIT, &hw_pipe->cap->features)) {
\t\t\tsde_dbg_reg_register_dump_range(SDE_DBG_NAME, cfg->sblk->csc_blk.name,
\t\t\t\thw_pipe->hw.blk_off + cfg->sblk->csc_blk.base,
\t\t\t\thw_pipe->hw.blk_off + cfg->sblk->csc_blk.base + 0x50,
\t\t\t\thw_pipe->hw.xin_id);
\t\t}

\t\tif (test_bit(SDE_SSPP_VIG_GAMUT, &hw_pipe->cap->features)) {
\t\t\tsde_dbg_reg_register_dump_range(SDE_DBG_NAME, cfg->sblk->gamut_blk.name,
\t\t\t\thw_pipe->hw.blk_off + cfg->sblk->gamut_blk.base,
\t\t\t\thw_pipe->hw.blk_off + cfg->sblk->gamut_blk.base + VIG_GAMUT_SIZE,
\t\t\t\thw_pipe->hw.xin_id);
\t\t}"""
assert old_dbg in sst, "old_dbg anchor not found in sde_hw_sspp.c"
sst = sst.replace(old_dbg, new_dbg, 1)
sspp.write_text(sst)
print("All msm_drm patches applied cleanly")
EOF

make -C "$KS" -j8 V=0 M="$BSRC/msm" \
    KBUILD_EXTRA_SYMBOLS="$BRINGUP/all-exports.symvers" CONFIG_ARCH_KONA=y \
    CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y \
    DISPLAY_ROOT="$BSRC" KERNEL_SRC="$KS" \
    O="$KOUT" modules >"$OUT_DIR/msm_drm-build-cscfix.log" 2>&1

llvm-strip --strip-debug -o "$OUT_DIR/msm_drm.ko" "$BSRC/msm/msm_drm.ko"
sha256sum "$OUT_DIR/msm_drm.ko"
python3 "$RECONCILE" --boot "$IN_BOOT" --module "$OUT_DIR/msm_drm.ko" --kernel-symvers "$KERNEL_SYMVERS"

echo "=== 4. Repack boot image with usbpd + aw8697 r4 + msm_drm ==="
python3 - "$IN_BOOT" "$OUT_DIR/usbpd.ko" "$OUT_DIR/aw8697.ko" "$OUT_DIR/msm_drm.ko" "$OUT_BOOT" << 'EOF'
import hashlib, struct, subprocess, sys, zlib
from pathlib import Path

in_boot, usbpd_ko, aw_ko, drm_ko, out_boot = map(Path, sys.argv[1:6])
PAGE = 4096
TRAILER = b"TRAILER!!!"
align = lambda v, p=PAGE: (v + p - 1) & ~(p - 1)

blob = in_boot.read_bytes()
magic, ksize, kaddr, rsize, raddr, ssize, saddr, tags, psize, hver, osver = struct.unpack("<8s10I", blob[:48])
rec_sz = struct.unpack("<I", blob[1632:1636])[0]
dtb_sz = struct.unpack("<I", blob[1648:1652])[0]
off_k = psize
off_r = off_k + align(ksize, psize)
off_s = off_r + align(rsize, psize)
off_rec = off_s + align(ssize, psize)
off_dtb = off_rec + align(rec_sz, psize)

header = bytearray(blob[:psize])
rd = blob[off_r:off_r + rsize]
assert rd.endswith(b"#BOOTCONFIG\n")
bc_size, bc_csum = struct.unpack("<II", rd[-20:-12])
bc_raw = rd[-20 - bc_size:]
assert sum(bc_raw[:bc_size]) == bc_csum

cpio = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(rd[:-20 - bc_size])
repl = {
    b"lib/modules/5.15/usbpd.ko": usbpd_ko.read_bytes(),
    b"lib/modules/5.15/aw8697.ko": aw_ko.read_bytes(),
    b"lib/modules/5.15/msm_drm.ko": drm_ko.read_bytes(),
}
seen = set()
entries = []
pos = 0
while pos + 110 <= len(cpio):
    fields = [int(cpio[pos + 6 + i * 8:pos + 14 + i * 8], 16) for i in range(13)]
    fsz, nsz = fields[6], fields[11]
    name = cpio[pos + 110:pos + 110 + nsz - 1]
    d0 = align(pos + 110 + nsz, 4)
    data = cpio[d0:d0 + fsz]
    pos = align(d0 + fsz, 4)
    if name == TRAILER:
        break
    if name in repl:
        data = repl[name]
        seen.add(name)
    entries.append((name, fields, data))
assert seen == set(repl), f"missing: {set(repl) - seen}"

def build_rec(name: bytes, fields: list[int], data: bytes) -> bytes:
    f = list(fields)
    f[6] = len(data)
    f[11] = len(name) + 1
    rec = b"070701" + "".join(f"{v:08x}" for v in f).encode() + name + b"\x00"
    rec += bytes(-len(rec) % 4) + data + bytes(-len(data) % 4)
    return rec

tf = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(TRAILER) + 1, 0]
new_cpio = b"".join(build_rec(n, f, d) for n, f, d in entries) + build_rec(TRAILER, tf, b"")
new_gz = subprocess.run(["gzip", "-9", "-n", "-c"], input=new_cpio, stdout=subprocess.PIPE, check=True).stdout
pad = bytes(-len(new_gz) % 4)
new_rd = new_gz + pad + bc_raw
assert len(new_rd) % 4 == 0

struct.pack_into("<I", header, 16, len(new_rd))
segs = (blob[off_k:off_k + ksize], new_rd, blob[off_s:off_s + ssize], blob[off_rec:off_rec + rec_sz], blob[off_dtb:off_dtb + dtb_sz])
packed = bytes(header) + b"".join(s + bytes(-len(s) % psize) for s in segs)
assert len(packed) <= 100663296
out_boot.write_bytes(packed)
print(f"PACKED OK: {out_boot} size={len(packed)} sha256={hashlib.sha256(packed).hexdigest()}")
EOF
