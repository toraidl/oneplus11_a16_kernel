#!/usr/bin/env bash
# Rebuild the E5D9 GLINK/PDR pair for hold / delay / bypass.
# --self-test checks source and the ELF reader against the donor.
# --full compiles and rechecks the pairs with pack.py's ABI verifier.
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
  log "glink patch adds msleep/module_param/param_ops (not part of the reviewed ABI)"; exit 1;
fi
if added_code "$review/src/pdr_interface-e5d9.patch" | grep -qE 'msleep\s*\(|module_param|param_ops_'; then
  log "pdr patch adds msleep/module_param/param_ops"; exit 1;
fi
if grep -qE '^\+#include <linux/(jiffies|delay).h>' "$review/src/qcom_glink_native-e5d9.patch"; then
  log "glink patch adds jiffies.h/delay.h include"; exit 1;
fi
# No pre-validation sender registration anywhere in the v5 patches.
if grep -q 'fx3_e5d9_register_sender' "$review/src/"*.patch; then
  log "v5 must not contain register_sender (latch-inside-validated-UP only)"; exit 1;
fi
log "no msleep/module_param/param_ops in added code, no pre-validation sender registration: PASS"

# --- 4. Readiness, trace and timer markers. ---
for marker in 'audio_pd_up path=' 'listener-result' 'origin=indication' 'apr_hold' 'apr_allow reason=remote-up' 'timeout-no-up' 'apr_resume' 'listener_first' 'rxd_first' 'glink_hold gate=start' 'glink_hold gate=armed' 'first_frame_tx' 'delay_armed' 'ssr_reset' 'audio_pd_peer_mismatch' 'arm=hold' 'arm=delay' 'arm=bypass'; do
  grep -q "$marker" "$review/src/"*.patch || { log "missing marker: $marker"; exit 1; }
done
for entry in fx3_e5d9_get_gen fx3_e5d9_audio_pd_up fx3_e5d9_audio_pd_down; do
  grep -q "EXPORT_SYMBOL($entry)" "$review/src/qcom_glink_native-e5d9.patch" || { log "missing export: $entry"; exit 1; }
done
log "patch markers and GLINK/PDR exports: PASS"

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

# --- --full below: build and audit the three variants. ---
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

# Packer and full builder share the same ELF audit.
python3 - "$review" <<'PYEOF3'
import runpy, sys
from pathlib import Path
review = Path(sys.argv[1])
for variant in ("hold", "delay", "bypass"):
    sys.argv = [str(review / "pack.py"), "--variant", variant]
    pack = runpy.run_path(sys.argv[0])
    _, _, _, checks, _ = pack["stage_inputs"](pack["load_bases"]())
    print(f"variant {variant}:")
    print("\n".join(checks))
PYEOF3
printf 'v5 build and ELF audit passed.\n' | tee "$review/logs/build.log"
