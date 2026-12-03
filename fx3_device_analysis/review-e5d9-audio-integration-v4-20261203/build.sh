#!/usr/bin/env bash
# E5D9-audio v4 build: rebuilds qcom_glink.ko (validated-UP hold v4) +
# pdr_interface.ko (validated-UP hook v4, timer-owned deadline) for the
# three pinned variants (hold / delay / bypass) on the
# pristine+E5BV+E5C7+E5C9 stack, and stages the hold pair for pack.py.
# Performs ZERO phone/boot/flash/commit operations.
#
# Modes:
#   --self-test   offline checks only: patch dry-runs on the reviewed
#                 stack, Kbuild + no-new-import/no-param asserts, marker
#                 asserts, and the ELF assertion logic exercised on the
#                 donor pair.  Needs no toolchain, no built modules.
#   --full        the reviewed rebuild (needs the kernel tree + clang
#                 prebuilts): three glink variants + two pdr flavors,
#                 full metadata asserts, all artifacts preserved under
#                 work/ (git-ignored) for the next audit.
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

# --- 1. Patch dry-runs onto the reviewed stack. ---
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

# --- 2. Kbuild: pair direct, -D arm/timing selection, no self-dependency. ---
grep -q '^obj-m += qcom_glink.o pdr_interface.o$' "$review/src/audio.Kbuild" || { log "Kbuild obj-m line wrong"; exit 1; }
grep -q '^pdr_interface-y' "$review/src/audio.Kbuild" && { log "Kbuild still carries the PDR self-dependency"; exit 1; }
for var in FX3_E5D9_HOLD_BYPASS FX3_E5D9_UP_DELAY_MS FX3_E5D9_TIMEOUT_MS; do
  grep -q -- "-D$var=" "$review/src/audio.Kbuild" || { log "Kbuild missing -D$var arm selection"; exit 1; }
done
log "Kbuild: obj-m pair direct, -D arm/timing selection, no self-dependency: PASS"

# --- 3. FAIL-4 gates: no msleep / module_param / param_ops_* in added CODE
#      (comment mentions excluded), no jiffies.h/delay.h includes. ---
added_code() { grep '^+' "$1" | grep -v '^+++' | grep -vE '^\+\s*\*'; }
if added_code "$review/src/qcom_glink_native-e5d9.patch" | grep -qE 'msleep\s*\(|module_param|param_ops_'; then
  log "glink patch adds msleep/module_param/param_ops (donor lacks them; new imports forbidden)"; exit 1;
fi
if added_code "$review/src/pdr_interface-e5d9.patch" | grep -qE 'msleep\s*\(|module_param|param_ops_'; then
  log "pdr patch adds msleep/module_param/param_ops"; exit 1;
fi
if grep -qE '^\+#include <linux/(jiffies|delay).h>' "$review/src/qcom_glink_native-e5d9.patch"; then
  log "glink patch adds jiffies.h/delay.h include"; exit 1;
fi
# No pre-validation sender registration anywhere in the v4 patches.
if grep -q 'fx3_e5d9_register_sender' "$review/src/"*.patch; then
  log "v4 must not contain register_sender (latch-inside-validated-UP only)"; exit 1;
fi
log "no msleep/module_param/param_ops in added code, no pre-validation sender registration: PASS"

# --- 4. Literal marker asserts (emitted by the patches; --full asserts ELF). ---
grep -q 'FX3E5D9 audio_pd_up path=%s state=%u gen=%u origin=listener-result' "$review/src/pdr_interface-e5d9.patch" || { log "listener-result literal missing"; exit 1; }
grep -q 'FX3E5D9 audio_pd_up path=%s state=%u gen=%u origin=indication' "$review/src/pdr_interface-e5d9.patch" || { log "indication literal missing"; exit 1; }
for marker in 'FX3E5D9 apr_hold' 'FX3E5D9 apr_allow reason=remote-up' 'FX3E5D9 apr_allow reason=timeout-no-up' 'FX3E5D9 apr_resume' 'FX3E5D9 listener_first' 'FX3E5D9 rxd_first' 'FX3E5D9 glink_hold gate=start' 'FX3E5D9 glink_hold gate=armed' 'FX3E5D9 first_frame_tx' 'FX3E5D9 deadline_fire' 'FX3E5D9 delay_armed' 'FX3E5D9 ssr_reset' 'FX3E5D9 audio_pd_peer_mismatch' 'FX3E5D9 arm=hold' 'FX3E5D9 arm=bypass'; do
  grep -q "$marker" "$review/src/qcom_glink_native-e5d9.patch" "$review/src/pdr_interface-e5d9.patch" || { log "marker missing from patches: $marker"; exit 1; }
done
# New UP entry signature: edge + arrival generation + sender + defer flag.
grep -q 'fx3_e5d9_audio_pd_up(const char \*edge, unsigned int arrival_gen,' "$review/src/qcom_glink_native-e5d9.patch" || { log "UP entry signature wrong"; exit 1; }
grep -q 'fx3_e5d9_timed_open(unsigned int arrival_gen' "$review/src/qcom_glink_native-e5d9.patch" || { log "timed_open entry missing"; exit 1; }
grep -q 'fx3_e5d9_ssr_event(const char \*why)' "$review/src/qcom_glink_native-e5d9.patch" || { log "ssr_event entry missing"; exit 1; }
grep -q 'fx3_e5d9_get_gen(void)' "$review/src/qcom_glink_native-e5d9.patch" || { log "get_gen entry missing"; exit 1; }
log "patch literals (UP strings, hold/resume/timeout/deadline/delay/peer/arm markers, entries): PASS"

# --- 5. ELF assertion logic soundness, exercised on the donor pair. ---
python3 - "$e5d1" <<'PYEOF'
import runpy, subprocess, sys
from pathlib import Path
e5d1 = Path(sys.argv[1])
E5D1 = runpy.run_path(str(e5d1 / "pack.py"))
GATE = E5D1["BUILD"]["GATE"]
def undef(path):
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
    # modinfo must expose the parmtype pin surface (donor pair: no parm lines).
    import subprocess as sp
    mi = sp.run(["modinfo", str(e5d1 / "modules" / name)], capture_output=True, text=True).stdout
    assert "\nparm:" not in "\n" + mi and "\nparmtype:" not in "\n" + mi, f"{name}: donor unexpectedly has params"
print("import/export checker sound on donor pair (exports set + CRC map + nm -u + __versions + parm absence): PASS")
PYEOF
[ $? -ne 0 ] && { log "ELF checker self-test FAIL"; exit 1; }
log "ELF import/export assertion logic (nm -u delta + __versions CRC, parm Absence): PASS"

if [ "$mode" = "--self-test" ]; then
  log "SELF-TEST PASS (no toolchain, no modules, no image, no phone)"
  exit 0
fi

# --- --full below: the reviewed rebuild (three variants + two pdr flavors). ---
out=$review/work/vendor-out
audio=$review/work/audio-build
mkdir -p "$review/logs" "$review/modules" "$review/work/tmp" "$review/staged-audio" \
         "$review/work/variants/hold" "$review/work/variants/delay" "$review/work/variants/bypass"

e5bv=$analysis/review-e5bv-audio-qrtr-20261203
e5bq=$analysis/review-e5bq-audio-pd-20261203
e5c9=$analysis/review-e5c9-audio-txn-20261203
if [[ ! -d $out ]]; then
    cp -a --reflink=auto "$e5bv/work/vendor-out" "$out"
fi
export TMPDIR="$review/work/tmp"
export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$platform/prebuilts/kernel-build-tools/linux-x86/bin:$PATH"
common=(O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-)

# Stage the E5D1 mechanism-c helper at work/ (image-ROOT file, carried
# byte-identical; asserted by pack.py against HELPER_SHA).
python3 - "$e5d1" "$review" <<'PYEOFH'
import runpy, sys
from pathlib import Path
e5d1, review = (Path(x) for x in sys.argv[1:3])
E5D1 = runpy.run_path(str(e5d1 / "pack.py"))
BUILD = E5D1["BUILD"]
baseline = BUILD["checked"](e5d1 / "E5D1-kona-audio-fifo.img",
                             (e5d1 / "SHA256SUMS").read_text().split()[0])
members = BUILD["blob_map"](BUILD["unpack"](baseline)["ramdisk"])
assert b"fx3-drm-test" in members, "donor helper not at CPIO root"
(review / "work" / "fx3-drm-test").write_bytes(members[b"fx3-drm-test"])
print("helper staged (must be 97eef80b…; asserted by pack.py).")
PYEOFH

build_variant() {
  # $1 = variant name (hold|delay|bypass), $2 = BYPASS, $3 = DELAY_MS
  local name=$1 bypass=$2 delay=$3
  local dir=$review/work/audio-build-$name
  rm -rf "$dir"; mkdir -p "$dir"
  cp "$e5bq/work/module-build/"{adsprpc,adsprpc_rpmsg,adsprpc_compat}.c "$dir/"
  cp "$kernel/drivers/rpmsg/"qcom_glink_{native,ssr,memshare}.c "$dir/"
  cp "$kernel/drivers/soc/qcom/pdr_interface.c" "$dir/"
  for source in adsprpc qcom_glink_native pdr_interface; do
      patch --fuzz=0 -d "$dir" -p1 < "$e5bv/src/$source.patch"
  done
  cp "$review/src/audio.Kbuild" "$dir/Kbuild"
  peers=$e5bq/work/module-build/peer.Module.symvers
  awk '$3 != "qcom_glink" && $3 != "pdr_interface"' "$peers" > "$dir/peer.Module.symvers"
  make -C "$kernel" "${common[@]}" M="$dir" \
      KBUILD_EXTRA_SYMBOLS="$dir/peer.Module.symvers" -j4 modules \
      2>&1 | tee "$review/logs/audio-provenance-$name.log"
  patch --fuzz=0 -d "$dir" -p1 < "$e5d4/src/qcom_glink_native-e5c7.patch"
  patch --fuzz=0 -d "$dir" -p1 < "$e5d4/src/pdr_interface-e5c7.patch"
  patch --fuzz=0 -d "$dir" -p1 < "$e5d4/src/qcom_glink_native-e5c9.patch"
  patch --fuzz=0 -d "$dir" -p1 < "$e5d4/src/pdr_interface-e5c9.patch"
  patch --fuzz=0 -d "$dir" -p1 < "$review/src/qcom_glink_native-e5d9.patch"
  patch --fuzz=0 -d "$dir" -p1 < "$review/src/pdr_interface-e5d9.patch"
  make -C "$kernel" "${common[@]}" M="$dir" \
      KBUILD_EXTRA_SYMBOLS="$dir/peer.Module.symvers" \
      FX3_E5D9_HOLD_BYPASS="$bypass" FX3_E5D9_UP_DELAY_MS="$delay" \
      -j4 modules \
      2>&1 | tee "$review/logs/audio-e5d9-$name.log"
  # NOTE: the second build MUST be a full `modules` build (not explicit
  # `qcom_glink.ko pdr_interface.ko` targets): with explicit .ko targets
  # kbuild stops after MODPOST and never relinks the .ko files, silently
  # shipping the pre-patch (E5BV-only) binaries.  The full build recompiles
  # only what changed and always relinks.
  cp -a --reflink=auto "$dir/qcom_glink.ko" "$review/work/variants/$name/qcom_glink.ko"
  cp -a --reflink=auto "$dir/pdr_interface.ko" "$review/work/variants/$name/pdr_interface.ko"
  cp -a --reflink=auto "$dir/Module.symvers" "$review/work/variants/$name/Module.symvers"
  LLVM_NM=$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-nm
  "$LLVM_NM" -u "$dir/qcom_glink.ko" | sort > "$review/work/nm-u.qcom_glink.$name.txt"
  "$LLVM_NM" -u "$dir/pdr_interface.ko" | sort > "$review/work/nm-u.pdr_interface.$name.txt"
  echo "variant $name built (bypass=$bypass delay_ms=$delay)."
}

build_variant hold 0 0
build_variant delay 0 6000
build_variant bypass 1 0

# Stage the hold pair as the pack default (same bytes as the variant tree).
cp -a --reflink=auto "$review/work/variants/hold/qcom_glink.ko" "$review/modules/qcom_glink.ko"
cp -a --reflink=auto "$review/work/variants/hold/pdr_interface.ko" "$review/modules/pdr_interface.ko"

# v4 metadata asserts per variant (run after ALL builds so pins are stable).
python3 - "$e5d1" "$review" <<'PYEOF3'
import runpy, subprocess, sys
from pathlib import Path
e5d1, review = (Path(x) for x in sys.argv[1:3])
E5D1 = runpy.run_path(str(e5d1 / "pack.py"))
BUILD = E5D1["BUILD"]
GATE = BUILD["GATE"]
LLVM_NM = "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-nm"
def undef(path):
    out = subprocess.run([LLVM_NM, "-u", str(path)], capture_output=True, text=True, check=True)
    return {l.split()[-1] for l in out.stdout.splitlines() if l.split()}
NEW_EXPORTS = {"fx3_e5d9_audio_pd_up", "fx3_e5d9_get_gen",
               "fx3_e5d9_ssr_event", "fx3_e5d9_timed_open"}
old_ge, old_gc = GATE["symbols"](e5d1 / "modules" / "qcom_glink.ko")
old_pu = undef(e5d1 / "modules" / "pdr_interface.ko")
import subprocess as sp
for variant, arm, delay_lit in (("hold", b"FX3E5D9 arm=hold", None),
                                ("delay", b"FX3E5D9 arm=hold", b"delay_armed"),
                                ("bypass", b"FX3E5D9 arm=bypass", None)):
    vdir = review / "work" / "variants" / variant
    glink = (vdir / "qcom_glink.ko").read_bytes()
    pdr = (vdir / "pdr_interface.ko").read_bytes()
    for keep in (b"glink_hold gate=", b"listener_first", b"FX3E5D9 apr_hold",
                 b"FX3E5D9 apr_allow", b"FX3E5D9 audio_pd_up",
                 b"FX3E5D9 first_frame_tx", b"FX3E5D9 ssr_reset"):
        assert keep in glink or keep in pdr, f"{variant}: marker missing {keep!r}"
    assert arm in glink, f"{variant}: baked arm string missing"
    for drop in (b"fifo_throttle", b"rxd_throttle", b"adsprpc_throttle",
                 b"FX3E5D1 fifo_tx", b"FX3E5D1 rx_done_raw",
                 b"FX3E5D1 intent_sel", b"FX3E5D1 intent_dsp",
                 b"FX3E5D4 ", b"fx3_e5d4_"):
        assert drop not in glink and drop not in pdr, f"{variant}: stripped residue {drop!r}"
    # No new-import surface in EITHER module beyond the pinned set.
    assert b"msleep" not in glink, f"{variant}: msleep string in glink ELF"
    new_ge, new_gc = GATE["symbols"](vdir / "qcom_glink.ko")
    assert set(new_ge) - set(old_ge) == NEW_EXPORTS, f"{variant}: glink export delta {set(new_ge) - set(old_ge)}"
    assert set(old_ge) - set(new_ge) == set(), f"{variant}: glink lost exports"
    assert {k: v for k, v in dict(new_gc).items() if k not in NEW_EXPORTS} == dict(old_gc), f"{variant}: glink CRC drift"
    assert undef(vdir / "qcom_glink.ko") - undef(e5d1 / "modules" / "qcom_glink.ko") == set(), \
        f"{variant}: rebuilt glink gained undefined symbols (new imports forbidden)"
    new_pu = undef(vdir / "pdr_interface.ko")
    assert new_pu - old_pu == NEW_EXPORTS, f"{variant}: pdr import delta {new_pu - old_pu}"
    old_v = dict(GATE["versions"]((e5d1 / "modules" / "pdr_interface.ko").read_bytes()))
    new_v = dict(GATE["versions"](pdr))
    assert set(new_v) - set(old_v) == NEW_EXPORTS, f"{variant}: __versions delta wrong"
    assert all(new_v[k] == v for k, v in old_v.items()), f"{variant}: pdr CRC drift beyond added imports"
    for sym in NEW_EXPORTS:
        assert new_v[sym] == dict(new_gc)[sym], f"{variant}: {sym} import CRC != export CRC"
        print(f"{variant}: {sym} CRC={new_v[sym]:#x}")
    # UP literals present in the rebuilt pdr ELF.
    assert b"FX3E5D9 audio_pd_up path=" in pdr, f"{variant}: UP literal missing from pdr ELF"
    # Delay flavor carries delay code; zero flavors must not.
    if delay_lit:
        assert delay_lit in pdr, f"{variant}: delay code missing from delay pdr ELF"
    else:
        assert b"delay_armed" not in pdr, f"{variant}: zero build leaks delay code"
    # modinfo: NO parm/par-type lines (FAIL 4 fix: params dropped, not allow-listed).
    for mod in (vdir / "qcom_glink.ko", vdir / "pdr_interface.ko"):
        mi = sp.run(["modinfo", str(mod)], capture_output=True, text=True, check=True).stdout
        assert "\nparm:" not in "\n" + mi and "\nparmtype:" not in "\n" + mi, f"{variant}: {mod.name} carries params"
        assert "vermagic:       5.15.197-" in mi, f"{variant}: {mod.name} vermagic drift"
    # this_module 960 (5.15), not 896 (4.19 stock).
    for mod in (vdir / "qcom_glink.ko", vdir / "pdr_interface.ko"):
        sec = subprocess.run([LLVM_NM.replace("llvm-nm", "llvm-readelf"), "-S", str(mod)],
                             capture_output=True, text=True, check=True).stdout
        line = [l for l in sec.splitlines() if ".gnu.linkonce.this_module" in l and "PROGBITS" in l]
        assert len(line) == 1, f"{variant}: {mod.name} this_module section missing"
        size = int(line[0].split()[5], 16)
        assert size == 0x3C0, f"{variant}: {mod.name} this_module size {size:#x} != 0x3c0"
    print(f"v4 metadata {variant}: +4 exports/+4 imports (nm -u + __versions, CRCs match), zero new glink imports, no params: PASS")
PYEOF3
printf 'v4 build logged.\n' | tee "$review/logs/build.log"
