#!/usr/bin/env bash
# E5D4 build: GLINK-held ordering stimulus on the verified E5D1 base.
# Rebuild qcom_glink.ko (GLINK APR hold + listener gate + FIFO/RX throttling)
# and frpc-adsprpc.ko (TRACE ONLY throttling, no behavior change).
# Carry q6core.ko byte-identical to E5D1 (original, NOT E5D3 patched) plus
# the 4 E5D1 trace modules. Mechanism (c), 6s start floor, +15/+20 retries,
# +130s watchdog retained. Zero fstab/vendor/system/Image/DTB/cmdline change.
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
workspace=$(dirname "$analysis")
platform=$workspace/oneplus11_a16/kernel_platform
kernel=$platform/msm-kernel
e5bq=$analysis/review-e5bq-audio-pd-20261203
e5bv=$analysis/review-e5bv-audio-qrtr-20261203
e5c9=$analysis/review-e5c9-audio-txn-20261203
e5d1=$analysis/review-e5d1-audio-fifo-20261203
base_img=$e5d1/E5D1-kona-audio-fifo.img
base_sha=1748aed485d0e453a2eae32e2cde5cd185123e6a7e482087a1dca5aa2fdd5fe7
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
# 1. The E5D1 base image must be the reviewed one (verified E5D1 base).
echo "$base_sha  $base_img" | sha256sum -c -
# 2. Carry forward E5D1 modules byte-identically as starting point;
#    qcom_glink.ko + frpc-adsprpc.ko will be overwritten by the rebuild.
#    q6core.ko stays byte-identical to E5D1 (original, NOT E5D3).
for name in qcom_glink.ko pdr_interface.ko qrtr.ko qcom_sysmon.ko frpc-adsprpc.ko qrtr-smd.ko q6core.ko; do
    if [[ -f "$e5d1/modules/$name" ]]; then
        cp -a --reflink=auto "$e5d1/modules/$name" "$review/modules/$name"
        cmp "$e5d1/modules/$name" "$review/modules/$name"
    else
        # q6core.ko lives in the E5D1 ramdisk (not in E5D1/modules); extract later via image.
        true
    fi
done
# Extract q6core.ko from the E5D1 image to prove it is the original lineage.
python3 - "$e5d1" "$review" <<'PYEOF0'
import runpy, sys
from pathlib import Path
e5d1, review = (Path(x) for x in sys.argv[1:3])
E5D1 = runpy.run_path(str(e5d1 / "pack.py"))
BUILD = E5D1["BUILD"]
baseline = BUILD["checked"](e5d1 / "E5D1-kona-audio-fifo.img",
                             "1748aed485d0e453a2eae32e2cde5cd185123e6a7e482087a1dca5aa2fdd5fe7")
members = BUILD["blob_map"](BUILD["unpack"](baseline)["ramdisk"])
base_q6 = members[BUILD["path_key"]("q6core.ko")]
(review / "work" / "e5d1-q6core.ko").write_bytes(base_q6)
(review / "modules" / "q6core.ko").write_bytes(base_q6)
print("q6core PASS: extracted E5D1 ramdisk q6core.ko (original lineage).")
PYEOF0
# 3. E5D1 helper carried forward byte-identically (mechanism (c) unchanged).
cmp "$e5d1/work/fx3-drm-test" "$review/work/fx3-drm-test" 2>/dev/null || \
    cp -a --reflink=auto "$e5d1/work/fx3-drm-test" "$review/work/fx3-drm-test"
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
# 5. Provenance: without any E5C7/E5C9/E5D1/E5D4 deltas the tree must reproduce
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
#    reproduces the reviewed E5C9 qcom_glink.ko behavior exactly.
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

# 7. Apply the E5D1 delta, rebuild, and prove the intermediate reproduces
#    the reviewed E5D1 qcom_glink.ko + frpc-adsprpc.ko behavior exactly.
patch --fuzz=0 -d "$audio" -p1 < "$review/src/qcom_glink_native-e5d1.patch"
make -C "$kernel" "${common[@]}" M="$audio" \
    KBUILD_EXTRA_SYMBOLS="$audio/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/audio-e5d1.log"
python3 - "$e5d1" "$audio/qcom_glink.ko" "$audio/frpc-adsprpc.ko" <<'PYEOF26'
import runpy, sys
from pathlib import Path
e5d1, new_glink, new_ads = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
E5D1 = runpy.run_path(str(e5d1 / "pack.py"))
GATE = E5D1["GATE"]
def modinfo(path):
    blob = Path(path).read_bytes()
    info = GATE["modinfo"](blob)
    for key in ("intree", "scmversion"):
        info.pop(key, None)
    return info
for name, new_mod in (("qcom_glink.ko", new_glink), ("frpc-adsprpc.ko", new_ads)):
    old_blob = (e5d1 / "modules" / name).read_bytes()
    new_blob = Path(new_mod).read_bytes()
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".ko", delete=False) as f:
        f.write(old_blob)
        old_path = f.name
    assert modinfo(old_path) == modinfo(new_mod), f"{name}: modinfo drift vs E5D1"
    assert GATE["symbols"](old_path) == GATE["symbols"](new_mod), f"{name}: exports drift vs E5D1"
    import subprocess
    old = sorted(subprocess.run(["nm", "-u", old_path], capture_output=True, text=True).stdout.split())
    new = sorted(subprocess.run(["nm", "-u", str(new_mod)], capture_output=True, text=True).stdout.split())
    assert old == new, f"{name}: imports drift vs E5D1"
    assert dict(GATE["versions"](old_blob)) == dict(GATE["versions"](new_blob)), f"{name}: CRC drift vs E5D1"
    print(f"intermediate PASS: E5D1 {name} reproduced exactly.")
assert b"FX3E5D1 fifo_tx" in Path(new_glink).read_bytes(), "E5D1 marker missing in intermediate"
assert b"FX3E5D4" not in Path(new_glink).read_bytes(), "E5D4 leaked into E5D1 intermediate"
assert b"FX3E5D4" not in Path(new_ads).read_bytes(), "E5D4 leaked into E5D1 intermediate"
PYEOF26

# 8. Apply the E5D4 deltas (GLINK hold + throttling, adsprpc TRACE ONLY) and rebuild.
patch --fuzz=0 -d "$audio" -p1 < "$review/src/qcom_glink_native-e5d4.patch"
patch --fuzz=0 -d "$audio" -p1 < "$review/src/adsprpc-e5d4.patch"
make -C "$kernel" "${common[@]}" M="$audio" \
    KBUILD_EXTRA_SYMBOLS="$audio/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/audio-build.log"
cp "$audio/qcom_glink.ko" "$review/modules/"
cp "$audio/frpc-adsprpc.ko" "$review/modules/"

# 9. Invariants vs E5D1: no added/removed undefined imports, exports
#    unchanged, CRCs unchanged, markers retained plus E5D4 in the two rebuilt modules only.
for mod in qcom_glink.ko frpc-adsprpc.ko; do
    old=$(nm -u "$e5d1/modules/$mod" | awk '{print $NF}' | sort -u)
    new=$(nm -u "$review/modules/$mod" | awk '{print $NF}' | sort -u)
    if [[ "$old" != "$new" ]]; then
        printf 'import set changed for %s\nold: %s\nnew: %s\n' "$mod" "$old" "$new" >&2
        exit 1
    fi
    printf 'imports unchanged for %s vs E5D1: PASS\n' "$mod" | tee -a "$review/logs/build.log"
done
python3 - "$e5d1" "$review" <<'PYEOF3'
import runpy, sys
from pathlib import Path
e5d1, review = (Path(x) for x in sys.argv[1:3])
E5D1 = runpy.run_path(str(e5d1 / "pack.py"))
GATE = E5D1["GATE"]
def modinfo(path):
    blob = Path(path).read_bytes()
    info = GATE["modinfo"](blob)
    for key in ("intree", "scmversion"):
        info.pop(key, None)
    return info
for name in ("qcom_glink.ko", "frpc-adsprpc.ko"):
    old_p, new_p = e5d1 / "modules" / name, review / "modules" / name
    old_blob, new_blob = old_p.read_bytes(), new_p.read_bytes()
    assert modinfo(old_p) == modinfo(new_p), f"{name}: modinfo drift"
    assert GATE["symbols"](old_p) == GATE["symbols"](new_p), f"{name}: exports drift"
    assert dict(GATE["versions"](old_blob)) == dict(GATE["versions"](new_blob)), f"{name}: CRC drift"
    print(f"exports/CRCs unchanged for {name} vs E5D1: PASS")
PYEOF3
# E5D1 markers retained + E5D4 markers present in the two rebuilt modules.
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
for marker in 'FX3E5D4 glink_hold gate=start' 'FX3E5D4 glink_hold gate=armed' \
    'FX3E5D4 apr_hold' 'FX3E5D4 apr_allow' 'FX3E5D4 listener_match' \
    'FX3E5D4 fifo_throttle' 'FX3E5D4 rxd_throttle'; do
    grep -qaF "$marker" "$review/modules/qcom_glink.ko" || { printf 'E5D4 marker missing in qcom_glink.ko: %s\n' "$marker" >&2; exit 1; }
done
grep -qaF 'FX3E5D4 adsprpc_throttle' "$review/modules/frpc-adsprpc.ko" || { printf 'E5D4 marker missing in frpc-adsprpc.ko\n' >&2; exit 1; }
# E5BV/E5BQ carried markers retained in adsprpc; PDR markers untouched (always logged).
for marker in 'FX3E5BV pg_tx' 'FX3E5BV pdr_state' 'FX3E5BV pdr_gate' 'FX3E5BQ attach_done'; do
    grep -qaF "$marker" "$review/modules/frpc-adsprpc.ko" || { printf 'carried marker missing in frpc-adsprpc.ko: %s\n' "$marker" >&2; exit 1; }
done
# E5D4 markers must NOT leak into carried modules (delta scoped to glink+adsprpc).
for mod in "$review/modules/pdr_interface.ko" "$review/modules/qrtr.ko" "$review/modules/qcom_sysmon.ko" \
           "$review/modules/qrtr-smd.ko" "$review/modules/q6core.ko"; do
    if grep -qaF 'FX3E5D4' "$mod"; then printf 'E5D4 marker leaked into %s\n' "$mod" >&2; exit 1; fi
done
for mod in "$review/modules/qcom_glink.ko" "$review/modules/frpc-adsprpc.ko"; do
    if grep -qaF 'FX3E5D3' "$mod"; then printf 'E5D3 marker leaked into %s\n' "$mod" >&2; exit 1; fi
done
# Carried E5D1/E5C9/E5C7 markers still present somewhere.
for marker in 'FX3E5D1 fifo_tx' 'FX3E5C9 pdr_listener_send' 'FX3E5C9 qrtr_data_ingress' 'FX3E5C9 ssctl_new_server'; do
    found=0
    for mod in "$review/modules/"*.ko; do grep -qaF "$marker" "$mod" && found=1; done
    [[ $found == 1 ]] || { printf 'carried marker missing: %s\n' "$marker" >&2; exit 1; }
done
# q6core.ko byte-identical to E5D1 (original lineage, NOT E5D3).
cmp "$review/work/e5d1-q6core.ko" "$review/modules/q6core.ko" || { printf 'q6core.ko differs from E5D1 base\n' >&2; exit 1; }
printf 'q6core.ko byte-identical to E5D1 (original, NOT E5D3): PASS\n' | tee -a "$review/logs/build.log"
printf 'E5D1 carried + E5D4 glink+adsprpc-only markers present: PASS\n' | tee -a "$review/logs/build.log"
for path in .config Module.symvers include/config/kernel.release include/generated/autoconf.h; do
    cmp "$e5d1/work/vendor-out/$path" "$out/$path"
done
sha256sum "$review/modules/"*.ko "$review/work/fx3-drm-test" | tee -a "$review/logs/build.log"
