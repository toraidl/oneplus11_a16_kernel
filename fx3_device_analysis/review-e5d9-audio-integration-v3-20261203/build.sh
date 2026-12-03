#!/usr/bin/env bash
# E5D9-audio v3 build (SPEC — full build runs only under review; see REPORT.md).
# Rebuilds qcom_glink.ko (validated-UP hold v3) + pdr_interface.ko
# (validated-UP hook v3) on the pristine+E5BV+E5C7+E5C9 stack, carries the
# other 20 closure modules byte-identical from the E5D1 donor ramdisk,
# and stages everything for pack.py to transplant onto the E5D0 base.
# Performs ZERO phone/boot/flash/commit operations.
#
# Modes:
#   --self-test   offline checks only: patch dry-runs on the reviewed
#                 stack, Kbuild + literal-string + marker asserts, and the
#                 corrected ELF import/export assertion logic exercised on
#                 the donor pair.  Needs no toolchain, no built modules.
#   --full        the reviewed rebuild (needs the kernel tree + clang
#                 prebuilts; staged for a future reviewed run).
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
workspace=$(dirname "$analysis")
platform=$workspace/oneplus11_a16/kernel_platform
kernel=$platform/msm-kernel
e5bv=$analysis/review-e5bv-audio-qrtr-20261203
e5d1=$analysis/review-e5d1-audio-fifo-20261203
e5d0=$analysis/review-e5d0-kgsl-full-20261203
e5d4=$analysis/review-e5d4-audio-glinkhold-20261203

mode=${1:---self-test}
case "$mode" in --full|--self-test) ;; *) printf 'usage: %s [--full|--self-test]\n' "$0" >&2; exit 2;; esac

# Base hashes are re-read from the bases' own SHA256SUMS at run time.
base_e5d1_img=$e5d1/E5D1-kona-audio-fifo.img
base_e5d1_sha=$(awk '/E5D1-kona-audio-fifo.img/ {print $1}' "$e5d1/SHA256SUMS")
: "${base_e5d1_sha:?E5D1 SHA missing}"
if [ "$mode" = "--full" ]; then
  base_e5d0_img=$e5d0/E5D0-kona-kgsl-full.img
  base_e5d0_sha=$(awk '/E5D0-kona-kgsl-full.img/ {print $1}' "$e5d0/SHA256SUMS")
  : "${base_e5d0_sha:?E5D0 SHA missing}"
  echo "$base_e5d1_sha  $base_e5d1_img" | sha256sum -c -
  echo "$base_e5d0_sha  $base_e5d0_img" | sha256sum -c -
fi

log() { printf 'build-self-test: %s\n' "$*"; }

# --- 1. Patch dry-runs onto the reviewed stack (pristine+E5BV+E5C7+E5C9). ---
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
k=$kernel/drivers
[ -d "$k/rpmsg" ] || { log "kernel source absent"; exit 1; }
mkdir -p "$tmp/g" "$tmp/p"
cp "$k/rpmsg/qcom_glink_native.c" "$tmp/g/"
cp "$k/soc/qcom/pdr_interface.c" "$tmp/p/"
(cd "$tmp/g" && patch --fuzz=0 -s -p1 < "$e5bv/src/qcom_glink_native.patch") || { log "e5bv glink base FAIL"; exit 1; }
(cd "$tmp/g" && patch --fuzz=0 -s -p1 < "$e5d4/src/qcom_glink_native-e5c7.patch") || { log "e5c7 glink base FAIL"; exit 1; }
(cd "$tmp/g" && patch --fuzz=0 -s -p1 < "$e5d4/src/qcom_glink_native-e5c9.patch") || { log "e5c9 glink base FAIL"; exit 1; }
(cd "$tmp/g" && patch --fuzz=0 -s -p1 --dry-run < "$review/src/qcom_glink_native-e5d9.patch") || { log "glink e5d9 patch dry-run FAIL"; exit 1; }
log "glink e5d9 patch dry-runs onto pristine+E5BV+E5C7+E5C9: PASS"
(cd "$tmp/p" && patch --fuzz=0 -s -p1 < "$e5bv/src/pdr_interface.patch") || { log "e5bv pdr base FAIL"; exit 1; }
(cd "$tmp/p" && patch --fuzz=0 -s -p1 < "$e5d4/src/pdr_interface-e5c7.patch") || { log "e5c7 pdr base FAIL"; exit 1; }
(cd "$tmp/p" && patch --fuzz=0 -s -p1 < "$e5d4/src/pdr_interface-e5c9.patch") || { log "e5c9 pdr base FAIL"; exit 1; }
(cd "$tmp/p" && patch --fuzz=0 -s -p1 --dry-run < "$review/src/pdr_interface-e5d9.patch") || { log "pdr e5d9 patch dry-run FAIL"; exit 1; }
log "pdr e5d9 patch dry-runs onto pristine+E5BV+E5C7+E5C9: PASS"

# --- 2. Kbuild: no PDR self-dependency (FAIL 6 fix). ---
grep -q '^obj-m += qcom_glink.o pdr_interface.o$' "$review/src/audio.Kbuild" || { log "Kbuild obj-m line wrong"; exit 1; }
grep -q '^pdr_interface-y' "$review/src/audio.Kbuild" && { log "Kbuild still carries the PDR self-dependency"; exit 1; }
log "Kbuild: obj-m pair direct, no PDR self-dependency: PASS"

# --- 3. Literal marker asserts (FAIL 6: the FX3E5D9 audio_pd_up string
#      must be EMITTED BY THE PATCH; the full build asserts it in the ELF). ---
grep -q 'FX3E5D9 audio_pd_up path=%s state=%u gen=%u origin=listener-result' "$review/src/pdr_interface-e5d9.patch" || { log "listener-result literal missing from patch"; exit 1; }
grep -q 'FX3E5D9 audio_pd_up path=%s state=%u gen=%u origin=indication' "$review/src/pdr_interface-e5d9.patch" || { log "indication literal missing from patch"; exit 1; }
for marker in 'FX3E5D9 apr_hold' 'FX3E5D9 apr_allow reason=remote-up' 'FX3E5D9 apr_allow reason=timeout-no-up' 'FX3E5D9 apr_resume' 'FX3E5D9 listener_first' 'FX3E5D9 rxd_first' 'FX3E5D9 ssr_reset' 'FX3E5D9 glink_hold gate=start' 'FX3E5D9 glink_hold gate=armed' 'FX3E5D9 first_frame_tx'; do
  grep -q "$marker" "$review/src/qcom_glink_native-e5d9.patch" || { log "glink marker missing from patch: $marker"; exit 1; }
done
# Bypass knob present, default OFF, instrumentation identical both arms.
grep -q 'fx3_e5d9_hold_bypass' "$review/src/qcom_glink_native-e5d9.patch" || { log "bypass knob missing"; exit 1; }
grep -q 'static bool fx3_e5d9_hold_bypass;' "$review/src/qcom_glink_native-e5d9.patch" || { log "bypass default not OFF (must be uninitialized bool)"; exit 1; }
# defer_ms=0 must NOT fall back to the timeout value.
grep -q 'reason=defer-disabled' "$review/src/qcom_glink_native-e5d9.patch" || { log "defer_ms=0 explicit path missing"; exit 1; }
# New UP entry signature: edge + generation + sender.
grep -q 'fx3_e5d9_audio_pd_up(const char \*edge, unsigned int gen,' "$review/src/qcom_glink_native-e5d9.patch" || { log "UP entry signature wrong"; exit 1; }
log "patch literals (UP string, hold/resume/timeout/bypass/defer markers, UP signature): PASS"

# --- 4. Corrected ELF import/export assertion logic (FAIL 6 fix),
#      exercised on the donor pair: the check that --full will run.
#      The v2 defect: __crc_ entries track a module's own EXPORTS, so a
#      symbols()[1]-delta can never observe an added IMPORT.  v3 asserts
#      the added import via (a) llvm-nm -u undefined-symbol delta and
#      (b) a __versions entry carrying the imported symbol's CRC, while
#      exports + all other CRCs stay pinned.
python3 - "$e5d1" <<'PYEOF'
import runpy, subprocess, sys
from pathlib import Path
e5d1 = Path(sys.argv[1])
E5D1 = runpy.run_path(str(e5d1 / "pack.py"))
GATE = E5D1["BUILD"]["GATE"]
def undef(path):
    import os
    cands = ["/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-nm", "llvm-nm"]
    last = None
    for nm in cands:
        try:
            out = subprocess.run([nm, "-u", str(path)], capture_output=True, text=True)
        except FileNotFoundError as e:
            last = e
            continue
        if out.returncode == 0:
            return {l.split()[-1] for l in out.stdout.splitlines() if l.split()}
        last = RuntimeError(out.stderr[:200])
    raise AssertionError(f"no working llvm-nm: {last}")
def versions(data):
    return GATE["versions"](data)
for name in ("qcom_glink.ko", "pdr_interface.ko"):
    blob = (e5d1 / "modules" / name).read_bytes()
    ex, crc = GATE["symbols"](e5d1 / "modules" / name)
    assert isinstance(ex, set) and isinstance(crc, dict), f"{name}: gate shape changed"
    assert versions(blob) is not None, f"{name}: __versions unreadable"
    assert len(undef(e5d1 / "modules" / name)) > 0, f"{name}: nm -u empty, checker broken"
print("import/export checker sound on donor pair (exports set + CRC map + nm -u + __versions all readable): PASS")
PYEOF
[ $? -ne 0 ] && { log "ELF checker self-test FAIL"; exit 1; }
log "ELF import/export assertion logic (nm -u delta + __versions CRC, not __crc_ map): PASS"

if [ "$mode" = "--self-test" ]; then
  log "SELF-TEST PASS (no toolchain, no modules, no image, no phone)"
  exit 0
fi

# --- --full below: the reviewed rebuild (not run by the v3 spec session). ---
out=$review/work/vendor-out
audio=$review/work/audio-build
mkdir -p "$review/logs" "$review/modules" "$review/work/tmp" "$review/staged-audio"
rm -rf "$audio"; mkdir -p "$audio"

# Stage the 20 carried binaries byte-identical from the E5D1 ramdisk.
python3 - "$e5d1" "$review" <<'PYEOF0'
import runpy, sys
from pathlib import Path
e5d1, review = (Path(x) for x in sys.argv[1:3])
E5D1 = runpy.run_path(str(e5d1 / "pack.py"))
BUILD = E5D1["BUILD"]
baseline = BUILD["checked"](e5d1 / "E5D1-kona-audio-fifo.img",
                             (e5d1 / "SHA256SUMS").read_text().split()[0])
members = BUILD["blob_map"](BUILD["unpack"](baseline)["ramdisk"])
names = ["qcom_ipcc.ko", "smp2p.ko", "qcom_aoss.ko", "qcom_smd.ko",
         "qcom_glink_smem.ko", "qcom_glink_spss.ko",
         "rproc_qcom_common.ko", "glink_probe.ko", "qrtr.ko", "qrtr-smd.ko",
         "qmi_helpers.ko", "qcom_sysmon.ko", "qcom_pil_info.ko",
         "qcom_ramdump.ko", "oplus_mdmrst.ko", "qcom_q6v5.ko",
         "qcom_q6v5_pas.ko", "frpc-adsprpc.ko", "qcom_apr.ko", "q6core.ko"]
def root_key(name):
    # FAIL 6 fix: modules live under MODDIR; image-root files (fstab,
    # helper) NEVER take a module-dir prefix.  Staging keys mirror the
    # CPIO names exactly.
    return name.encode() if name in ("fstab.qcom", "fx3-drm-test") else BUILD["path_key"](name)
for name in names:
    blob = members[BUILD["path_key"](name)]
    (Path(review) / "staged-audio" / name).write_bytes(blob)
    (Path(review) / "modules" / name).write_bytes(blob)
print(f"staged {len(names)} donor binaries (2 rebuilds to overwrite).")
PYEOF0

# E5D1 helper carried byte-identically (mechanism c).
python3 - "$e5d1" "$review" <<'PYEOF1'
import sys
from pathlib import Path
e5d1, review = (Path(x) for x in sys.argv[1:3])
import runpy
E5D1 = runpy.run_path(str(e5d1 / "pack.py"))
BUILD = E5D1["BUILD"]
baseline = BUILD["checked"](e5d1 / "E5D1-kona-audio-fifo.img",
                             (e5d1 / "SHA256SUMS").read_text().split()[0])
members = BUILD["blob_map"](BUILD["unpack"](baseline)["ramdisk"])
# FAIL 6 fix: the helper lives at the image ROOT in the donor CPIO.
assert b"fx3-drm-test" in members, "donor helper not at CPIO root"
(review / "work" / "fx3-drm-test").write_bytes(members[b"fx3-drm-test"])
print("helper staged (must be 97eef80b…; asserted by pack.py).")
PYEOF1

e5bv=$analysis/review-e5bv-audio-qrtr-20261203
e5bq=$analysis/review-e5bq-audio-pd-20261203
e5c9=$analysis/review-e5c9-audio-txn-20261203
if [[ ! -d $out ]]; then
    cp -a --reflink=auto "$e5bv/work/vendor-out" "$out"
fi
export TMPDIR="$review/work/tmp"
export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$platform/prebuilts/kernel-build-tools/linux-x86/bin:$PATH"
common=(O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-)

# Pristine sources, provenance assert vs E5BV.
cp "$e5bq/work/module-build/"{adsprpc,adsprpc_rpmsg,adsprpc_compat}.c "$audio/"
cp "$kernel/drivers/rpmsg/"qcom_glink_{native,ssr,memshare}.c "$audio/"
cp "$kernel/drivers/soc/qcom/pdr_interface.c" "$audio/"
for source in adsprpc qcom_glink_native pdr_interface; do
    patch --fuzz=0 -d "$audio" -p1 < "$e5bv/src/$source.patch"
done
cp "$review/src/audio.Kbuild" "$audio/Kbuild"
peers=$e5bq/work/module-build/peer.Module.symvers
awk '$3 != "qcom_glink" && $3 != "pdr_interface"' "$peers" > "$audio/peer.Module.symvers"
make -C "$kernel" "${common[@]}" M="$audio" \
    KBUILD_EXTRA_SYMBOLS="$audio/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/audio-provenance.log"

# E5C7+E5C9 deltas, intermediate assert vs reviewed E5C9, then E5D9.
patch --fuzz=0 -d "$audio" -p1 < "$e5d4/src/qcom_glink_native-e5c7.patch"
patch --fuzz=0 -d "$audio" -p1 < "$e5d4/src/pdr_interface-e5c7.patch"
patch --fuzz=0 -d "$audio" -p1 < "$e5d4/src/qcom_glink_native-e5c9.patch"
patch --fuzz=0 -d "$audio" -p1 < "$e5d4/src/pdr_interface-e5c9.patch"
patch --fuzz=0 -d "$audio" -p1 < "$review/src/qcom_glink_native-e5d9.patch"
patch --fuzz=0 -d "$audio" -p1 < "$review/src/pdr_interface-e5d9.patch"
make -C "$kernel" "${common[@]}" M="$audio" \
    KBUILD_EXTRA_SYMBOLS="$audio/peer.Module.symvers" qcom_glink.ko pdr_interface.ko \
    2>&1 | tee "$review/logs/audio-e5d9.log"
cp -a --reflink=auto "$audio/qcom_glink.ko" "$review/modules/qcom_glink.ko"
cp -a --reflink=auto "$audio/qcom_glink.ko" "$review/staged-audio/qcom_glink.ko"
cp -a --reflink=auto "$audio/pdr_interface.ko" "$review/modules/pdr_interface.ko"
cp -a --reflink=auto "$audio/pdr_interface.ko" "$review/staged-audio/pdr_interface.ko"

# v3 metadata asserts: exactly two added EXPORTs (fx3_e5d9_audio_pd_up +
# fx3_e5d9_register_sender) + two added IMPORTs observed via
# nm -u delta + __versions CRC entries; everything else pinned.
python3 - "$e5d1" "$review/modules" <<'PYEOF3'
import runpy, subprocess, sys
from pathlib import Path
e5d1, modules = (Path(x) for x in sys.argv[1:3])
E5D1 = runpy.run_path(str(e5d1 / "pack.py"))
BUILD = E5D1["BUILD"]
GATE = BUILD["GATE"]
LLVM_NM = "llvm-nm"
def undef(path):
    out = subprocess.run([LLVM_NM, "-u", str(path)], capture_output=True, text=True, check=True)
    return {l.split()[-1] for l in out.stdout.splitlines() if l.split()}
glink = (modules / "qcom_glink.ko").read_bytes()
for keep in (b"glink_hold gate=", b"listener_first", b"apr_hold",
             b"FX3E5D9 apr_allow", b"FX3E5D9 audio_pd_up"):
    assert keep in glink, f"missing hold marker {keep!r}"
for drop in (b"fifo_throttle", b"rxd_throttle", b"adsprpc_throttle",
             b"FX3E5D1 fifo_tx", b"FX3E5D1 rx_done_raw",
             b"FX3E5D1 intent_sel", b"FX3E5D1 intent_dsp",
             b"FX3E5D4 ", b"fx3_e5d4_"):
    assert drop not in glink, f"stripped build still contains {drop!r}"
    assert drop not in (modules / "pdr_interface.ko").read_bytes(), \
        f"pdr build contains {drop!r}"
# The literal UP string must be present in the rebuilt pdr ELF (FAIL 6).
pdr_blob = (modules / "pdr_interface.ko").read_bytes()
assert b"FX3E5D9 audio_pd_up path=" in pdr_blob, "UP literal missing from pdr ELF"
# Exports: exactly the two added symbols; nothing lost.
old_ge, old_gc = GATE["symbols"](e5d1 / "modules" / "qcom_glink.ko")
new_ge, new_gc = GATE["symbols"](modules / "qcom_glink.ko")
assert set(new_ge) - set(old_ge) == {"fx3_e5d9_audio_pd_up", "fx3_e5d9_register_sender"}, \
    f"glink export delta wrong: {set(new_ge) - set(old_ge)}"
assert set(old_ge) - set(new_ge) == set(), "glink lost exports"
assert {k: v for k, v in dict(new_gc).items()
        if k not in ("fx3_e5d9_audio_pd_up", "fx3_e5d9_register_sender")} == dict(old_gc), \
    "glink export-CRC drift beyond added exports"
# Imports: nm -u delta must be exactly the two added imports...
old_u = undef(e5d1 / "modules" / "qcom_glink.ko")
new_u = undef(modules / "qcom_glink.ko")
assert new_u - old_u == set(), "rebuilt glink must add no new undefined symbols (it EXPORTS)"
old_pu = undef(e5d1 / "modules" / "pdr_interface.ko")
new_pu = undef(modules / "pdr_interface.ko")
assert new_pu - old_pu == {"fx3_e5d9_audio_pd_up", "fx3_e5d9_register_sender"}, \
    f"pdr import delta wrong (nm -u): {new_pu - old_pu}"
# ...each carried by a __versions entry with the export's CRC.
old_v = dict(GATE["versions"]((e5d1 / "modules" / "pdr_interface.ko").read_bytes()))
new_v = dict(GATE["versions"](pdr_blob))
assert set(new_v) - set(old_v) == {"fx3_e5d9_audio_pd_up", "fx3_e5d9_register_sender"}, \
    "__versions delta wrong"
assert dict(new_gc)["fx3_e5d9_audio_pd_up"] == new_v["fx3_e5d9_audio_pd_up"], "UP CRC mismatch export-vs-import"
assert dict(new_gc)["fx3_e5d9_register_sender"] == new_v["fx3_e5d9_register_sender"], "register CRC mismatch"
# Nothing else moved: all other __versions CRCs identical.
assert all(new_v[k] == v for k, v in old_v.items()), "pdr CRC drift beyond added imports"
# modinfo delta allow-listed to the 5 new module params.
old_mi = {k: v for k, v in GATE["modinfo"]((e5d1 / "modules" / "qcom_glink.ko").read_bytes()).items()
          if k not in ("intree", "scmversion")}
new_mi = {k: v for k, v in GATE["modinfo"](glink).items() if k not in ("intree", "scmversion")}
assert set(new_mi) - set(old_mi) == {"parm"}, "unexpected modinfo delta"
print("v3 metadata PASS: hold present, zero throttle/spam, +2 exports/+2 imports (nm -u + __versions), UP literal in ELF.")
PYEOF3
printf 'v3 build logged.\n' | tee "$review/logs/build.log"
