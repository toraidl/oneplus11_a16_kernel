#!/usr/bin/env bash
# E5D1 build: passive GLINK FIFO/doorbell trace on verified E5C9 base.
# Rebuild ONLY qcom_glink.ko; delta scoped to lpass in qcom_glink_native.c.
# Carry forward all four E5C9 trace modules (pdr/qrtr/sysmon reused
# byte-identically from E5C9). Mechanism (c), 6s floor, +15/+20 retries,
# +130s watchdog retained (E5C4 helper / E5C7 retry / E5C9 gate untouched).
# Zero fstab/vendor/system/Image/DTB/cmdline change.
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
workspace=$(dirname "$analysis")
platform=$workspace/oneplus11_a16/kernel_platform
kernel=$platform/msm-kernel
e5bq=$analysis/review-e5bq-audio-pd-20261203
e5bv=$analysis/review-e5bv-audio-qrtr-20261203
e5c4=$analysis/review-e5c4-audio-pdmapper-20261203
e5c9=$analysis/review-e5c9-audio-txn-20261203
base_img=$e5c9/E5C9-kona-audio-txn.img
base_sha=97ae2aebc7bdaa1d8a1b7b5bfbfe93d3b15b2b57b9135ce44215cd7984d4aca0
out=$review/work/vendor-out
audio=$review/work/audio-build
mode=${1:---full}
case "$mode" in
    --full) ;;
    *) printf 'usage: %s [--full]\n' "$0" >&2; exit 2 ;;
esac
mkdir -p "$review/logs" "$review/modules" "$review/work/tmp"
# Fresh source staging on re-run (never reuse a previously patched tree).
rm -rf "$audio"
mkdir -p "$audio"
# 0. Pristine kernel sources pinned to the E5BV inputs.
(cd "$workspace" && sha256sum -c "$review/src/build-inputs.sha256")
# 1. The E5C9 base image must be the reviewed one (verified E5C9 base).
echo "$base_sha  $base_img" | sha256sum -c -
# 2. Carry forward the three non-glink E5C9 modules byte-identically;
#    reused E5BV binaries carried via the E5C9 image (proven identical).
for name in pdr_interface.ko qrtr.ko qcom_sysmon.ko frpc-adsprpc.ko qrtr-smd.ko; do
    cp -a --reflink=auto "$e5c9/modules/$name" "$review/modules/$name"
    cmp "$e5c9/modules/$name" "$review/modules/$name"
done
# 3. E5C4 helper carried forward byte-identically (mechanism (c) unchanged).
cmp "$e5c4/work/fx3-drm-test" "$review/work/fx3-drm-test" 2>/dev/null || \
    cp -a --reflink=auto "$e5c4/work/fx3-drm-test" "$review/work/fx3-drm-test"
if [[ ! -d $out ]]; then
    cp -a --reflink=auto "$e5bv/work/vendor-out" "$out"
fi
export TMPDIR="$review/work/tmp"
export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$platform/prebuilts/kernel-build-tools/linux-x86/bin:$PATH"
common=(O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-)

# 4. Stage pristine sources exactly as E5BV did.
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
# 5. Provenance: without any E5C7/E5C9/E5D1 deltas the tree must reproduce
#    E5BV module behavior exactly (project standard: modinfo minus
#    intree/scmversion, exports, undefined imports, modversion CRCs).
python3 - "$e5bv" "$audio" <<'PYEOF2'
import runpy, sys
from pathlib import Path
e5bv, audio = (Path(x) for x in sys.argv[1:3])
UP = runpy.run_path(str(e5bv / "pack.py"))
GATE = UP["BUILD"]["GATE"]
def modinfo(path):
    blob = Path(path).read_bytes()
    info = GATE["modinfo"](blob)
    for key in ("intree", "scmversion"):
        info.pop(key, None)
    return info
pairs = [("qcom_glink.ko", audio / "qcom_glink.ko"),
         ("pdr_interface.ko", audio / "pdr_interface.ko"),
         ("frpc-adsprpc.ko", audio / "frpc-adsprpc.ko")]
for name, new_path in pairs:
    old_blob = (e5bv / "modules" / name).read_bytes()
    new_blob = new_path.read_bytes()
    assert modinfo(e5bv / "modules" / name) == modinfo(new_path), f"{name}: modinfo drift"
    assert GATE["symbols"](e5bv / "modules" / name) == GATE["symbols"](new_path), f"{name}: exports drift"
    old_u = {r[-1] for r in GATE["nm"](e5bv / "modules" / name, "-u")}
    new_u = {r[-1] for r in GATE["nm"](new_path, "-u")}
    assert old_u == new_u, f"{name}: imports added={sorted(new_u-old_u)} removed={sorted(old_u-new_u)}"
    assert dict(GATE["versions"](old_blob)) == dict(GATE["versions"](new_blob)), f"{name}: CRC drift"
    print(f"provenance {name}: modinfo/exports/imports/CRCs identical to E5BV")
print("provenance PASS: pristine sources reproduce E5BV module behavior exactly.")
PYEOF2
printf 'provenance PASS logged.\n' | tee "$review/logs/build.log"

# 6. Apply E5C7 + E5C9 deltas, rebuild, and prove the intermediate
#    reproduces the reviewed E5C9 qcom_glink.ko behavior exactly (same
#    modinfo/exports/imports/CRCs, E5C7+E5C9 markers, no E5D1 marker).
patch --fuzz=0 -d "$audio" -p1 < "$review/src/qcom_glink_native-e5c7.patch"
patch --fuzz=0 -d "$audio" -p1 < "$review/src/pdr_interface-e5c7.patch"
patch --fuzz=0 -d "$audio" -p1 < "$review/src/qcom_glink_native-e5c9.patch"
patch --fuzz=0 -d "$audio" -p1 < "$review/src/pdr_interface-e5c9.patch"
make -C "$kernel" "${common[@]}" M="$audio" \
    KBUILD_EXTRA_SYMBOLS="$audio/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/audio-e5c9.log"
python3 - "$e5c9" "$audio/qcom_glink.ko" <<'PYEOF25'
import runpy, sys
from pathlib import Path
e5c9, new_mod = Path(sys.argv[1]), Path(sys.argv[2])
E5C9 = runpy.run_path(str(e5c9 / "pack.py"))
GATE = E5C9["GATE"]
def modinfo(path):
    blob = Path(path).read_bytes()
    info = GATE["modinfo"](blob)
    for key in ("intree", "scmversion"):
        info.pop(key, None)
    return info
old_blob = (e5c9 / "modules" / "qcom_glink.ko").read_bytes()
new_blob = new_mod.read_bytes()
import tempfile
with tempfile.NamedTemporaryFile(suffix=".ko", delete=False) as f:
    f.write(old_blob)
    old_path = f.name
assert modinfo(old_path) == modinfo(new_mod), "qcom_glink.ko: modinfo drift vs E5C9"
assert GATE["symbols"](old_path) == GATE["symbols"](new_mod), "qcom_glink.ko: exports drift vs E5C9"
import subprocess
old = sorted(subprocess.run(["nm", "-u", old_path], capture_output=True, text=True).stdout.split())
new = sorted(subprocess.run(["nm", "-u", str(new_mod)], capture_output=True, text=True).stdout.split())
assert old == new, "qcom_glink.ko: imports drift vs E5C9"
assert dict(GATE["versions"](old_blob)) == dict(GATE["versions"](new_blob)), "qcom_glink.ko: CRC drift vs E5C9"
for marker in (b"FX3E5C7 glink trace gate=apr_audio_svc+IPCRTR",
               b"FX3E5C9 glink_tx_corr", b"FX3E5C9 glink_rx_done_corr",
               b"FX3E5C9 glink trace gate=txn"):
    assert marker in new_blob, f"E5C9 marker missing: {marker!r}"
assert b"FX3E5D1" not in new_blob, "E5D1 marker leaked into E5C9 intermediate"
print("intermediate PASS: E5C7+E5C9 tree reproduces reviewed E5C9 qcom_glink.ko exactly.")
PYEOF25

# 7. Apply the E5D1 passive FIFO/doorbell + intent/completion delta and rebuild.
patch --fuzz=0 -d "$audio" -p1 < "$review/src/qcom_glink_native-e5d1.patch"
make -C "$kernel" "${common[@]}" M="$audio" \
    KBUILD_EXTRA_SYMBOLS="$audio/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/audio-build.log"
cp "$audio/qcom_glink.ko" "$review/modules/"

# 8. Invariants vs E5C9: no added/removed undefined imports, exports
#    unchanged, E5C7+E5C9 markers retained plus E5D1 markers in qcom_glink only.
old=$(nm -u "$e5c9/modules/qcom_glink.ko" | awk '{print $NF}' | sort -u)
new=$(nm -u "$review/modules/qcom_glink.ko" | awk '{print $NF}' | sort -u)
if [[ "$old" != "$new" ]]; then
    printf 'import set changed for qcom_glink.ko\nold: %s\nnew: %s\n' "$old" "$new" >&2
    exit 1
fi
printf 'imports unchanged for qcom_glink.ko vs E5C9: PASS\n' | tee -a "$review/logs/build.log"
python3 - "$e5c9/modules/qcom_glink.ko" "$review/modules/qcom_glink.ko" <<'PYEOF3'
import runpy, sys
from pathlib import Path
old_p, new_p = Path(sys.argv[1]), Path(sys.argv[2])
old_blob, new_blob = old_p.read_bytes(), new_p.read_bytes()
import runpy as rp
# Reuse E5C9 pack GATE helpers via E5C9 review dir pack.
e5c9dir = old_p.parent.parent
E5C9 = rp.run_path(str(e5c9dir / "pack.py"))
GATE = E5C9["GATE"]
def modinfo(path):
    blob = Path(path).read_bytes()
    info = GATE["modinfo"](blob)
    for key in ("intree", "scmversion"):
        info.pop(key, None)
    return info
assert modinfo(old_p) == modinfo(new_p), "qcom_glink.ko: modinfo drift"
assert GATE["symbols"](old_p) == GATE["symbols"](new_p), "qcom_glink.ko: exports drift"
assert dict(GATE["versions"](old_blob)) == dict(GATE["versions"](new_blob)), "qcom_glink.ko: CRC drift"
print("exports/CRCs unchanged for qcom_glink.ko vs E5C9: PASS")
PYEOF3
for marker in 'FX3E5C7 glink trace gate=apr_audio_svc+IPCRTR' \
    'FX3E5C9 glink trace gate=txn corr=tx+iid+rx_done' \
    'FX3E5C9 glink_tx_corr' 'FX3E5C9 glink_rx_done_corr'; do
    grep -qaF "$marker" "$review/modules/qcom_glink.ko" || { printf 'marker missing in qcom_glink.ko: %s\n' "$marker" >&2; exit 1; }
done
for marker in 'FX3E5D1 fifo_tx' 'FX3E5D1 rx_done_raw' \
    'FX3E5D1 intent_dsp' 'FX3E5D1 intent_sel' 'FX3E5D1 glink_features' \
    'FX3E5D1 glink trace gate=fifo+intent'; do
    grep -qaF "$marker" "$review/modules/qcom_glink.ko" || { printf 'E5D1 marker missing: %s\n' "$marker" >&2; exit 1; }
done
# E5D1 markers must NOT leak into carried modules (delta scoped to glink).
for mod in "$review/modules/pdr_interface.ko" "$review/modules/qrtr.ko" "$review/modules/qcom_sysmon.ko"; do
    if grep -qaF 'FX3E5D1' "$mod"; then printf 'E5D1 marker leaked into %s\n' "$mod" >&2; exit 1; fi
done
# Carried E5C9 markers still present.
for marker in 'FX3E5C9 pdr_listener_send' 'FX3E5C9 qrtr_data_ingress' 'FX3E5C9 ssctl_new_server'; do
    found=0
    for mod in "$review/modules/"*.ko; do grep -qaF "$marker" "$mod" && found=1; done
    [[ $found == 1 ]] || { printf 'carried E5C9 marker missing: %s\n' "$marker" >&2; exit 1; }
done
printf 'E5C7 + E5C9 carried + E5D1 glink-only markers present: PASS\n' | tee -a "$review/logs/build.log"
for path in .config Module.symvers include/config/kernel.release include/generated/autoconf.h; do
    cmp "$e5bv/work/vendor-out/$path" "$out/$path"
done
sha256sum "$review/modules/"*.ko "$review/work/fx3-drm-test" | tee -a "$review/logs/build.log"
