#!/usr/bin/env bash
# E5C9 build: rebuild qcom_glink.ko, pdr_interface.ko, qrtr.ko and
# qcom_sysmon.ko with addressed-transaction tracing on top of the reviewed
# E5C7 sources, reusing every other E5BV module binary byte-identically.
# Helper stays the E5C4 spawn build. Zero fstab/vendor/system/Image/DTB/
# cmdline change.
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
workspace=$(dirname "$analysis")
platform=$workspace/oneplus11_a16/kernel_platform
kernel=$platform/msm-kernel
e5bq=$analysis/review-e5bq-audio-pd-20261203
e5bv=$analysis/review-e5bv-audio-qrtr-20261203
e5c4=$analysis/review-e5c4-audio-pdmapper-20261203
base_img=$e5c4/E5C4-kona-audio-pdmapper.img
base_sha=2671e3f16237bf8614b52eaa9c73f4335d0e52204c16c1822ada1b111d5a4632
out=$review/work/vendor-out
audio=$review/work/audio-build
qrtr=$review/work/qrtr-build
sysmon=$review/work/sysmon-build
mode=${1:---full}
case "$mode" in
    --full) ;;
    *) printf 'usage: %s [--full]\n' "$0" >&2; exit 2 ;;
esac
mkdir -p "$review/logs" "$review/modules" "$review/work/tmp"
# Fresh source staging on re-run (never reuse a previously patched tree).
rm -rf "$audio" "$qrtr" "$sysmon"
mkdir -p "$audio" "$qrtr" "$sysmon"
# 0. Pristine kernel sources pinned to the E5BV inputs (+ E5C9 sysmon inputs).
(cd "$workspace" && sha256sum -c "$review/src/build-inputs.sha256")
# 1. The E5C4 base image must be the reviewed one (carries mechanism (c)).
echo "$base_sha  $base_img" | sha256sum -c -
# 2. Unchanged modules reused byte-identically from E5BV.
for name in frpc-adsprpc.ko qrtr-smd.ko; do
    cp -a --reflink=auto "$e5bv/modules/$name" "$review/modules/$name"
    cmp "$e5bv/modules/$name" "$review/modules/$name"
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

# 4. Stage pristine sources exactly as E5BV did, plus sysmon.
cp "$e5bq/work/module-build/"{adsprpc,adsprpc_rpmsg,adsprpc_compat}.c "$audio/"
cp "$kernel/drivers/rpmsg/"qcom_glink_{native,ssr,memshare}.c "$audio/"
cp "$kernel/drivers/soc/qcom/pdr_interface.c" "$audio/"
for source in adsprpc qcom_glink_native pdr_interface; do
    patch --fuzz=0 -d "$audio" -p1 < "$e5bv/src/$source.patch"
done
cp "$review/src/audio.Kbuild" "$audio/Kbuild"
peers=$e5bq/work/module-build/peer.Module.symvers
awk '$3 != "qcom_glink" && $3 != "pdr_interface"' "$peers" > "$audio/peer.Module.symvers"
cp "$kernel/net/qrtr/"{af_qrtr,ns,smd}.c "$kernel/net/qrtr/qrtr.h" "$qrtr/"
patch --fuzz=0 -d "$qrtr" -p1 < "$e5bv/src/smd.patch"
cp "$review/src/qrtr.Kbuild" "$qrtr/Kbuild"
cp "$kernel/drivers/remoteproc/qcom_sysmon.c" "$kernel/drivers/remoteproc/qcom_common.h" "$sysmon/"
cp "$review/src/sysmon.Kbuild" "$sysmon/Kbuild"
awk '$3 != "qcom_sysmon"' "$peers" > "$sysmon/peer.Module.symvers"
make -C "$kernel" "${common[@]}" M="$audio" \
    KBUILD_EXTRA_SYMBOLS="$audio/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/audio-provenance.log"
make -C "$kernel" "${common[@]}" M="$qrtr" KBUILD_EXTRA_SYMBOLS="$peers" -j4 modules \
    2>&1 | tee "$review/logs/qrtr-provenance.log"
make -C "$kernel" "${common[@]}" M="$sysmon" \
    KBUILD_EXTRA_SYMBOLS="$sysmon/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/sysmon-provenance.log"
# 5. Provenance: without the E5C7/E5C9 deltas the tree must reproduce E5BV
#    module behavior exactly (audio + qrtr), and the pristine sysmon build
#    must reproduce the E5C4 ramdisk sysmon behavior exactly. Byte comparison
#    is invalid: debug_str embeds the absolute M=/O= dirs (which legitimately
#    differ per review dir) and the scmversion label is opaque (E5BV's own
#    audit_modules pops scmversion before comparing). The project standard is
#    therefore applied here: modinfo (minus intree/scmversion), exported
#    symbols, undefined imports and modversion CRC maps must match exactly.
python3 - "$e5bv" "$audio" "$qrtr" "$sysmon" "$e5c4" "$base_img" "$base_sha" <<'PYEOF2'
import runpy, sys
from pathlib import Path
e5bv, audio, qrtr, sysmon, e5c4 = (Path(x) for x in sys.argv[1:6])
base_img, base_sha = sys.argv[6], sys.argv[7]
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
         ("frpc-adsprpc.ko", audio / "frpc-adsprpc.ko"),
         ("qrtr.ko", qrtr / "qrtr.ko"),
         ("qrtr-smd.ko", qrtr / "qrtr-smd.ko")]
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
# Sysmon provenance against the E5C4 ramdisk payload (stock vendor build).
E5C4 = runpy.run_path(str(e5c4 / "pack.py"))
B4 = E5C4["BUILD"]
baseline = B4["checked"](Path(base_img), base_sha)
members = B4["blob_map"](B4["unpack"](baseline)["ramdisk"])
old_blob = members[B4["path_key"]("qcom_sysmon.ko")]
new_blob = (sysmon / "qcom_sysmon.ko").read_bytes()
tmp_old = Path(sysmon) / "provenance-old-qcom_sysmon.ko"
tmp_old.write_bytes(old_blob)
assert modinfo(tmp_old) == modinfo(sysmon / "qcom_sysmon.ko"), "qcom_sysmon.ko: modinfo drift"
assert GATE["symbols"](tmp_old) == GATE["symbols"](sysmon / "qcom_sysmon.ko"), "qcom_sysmon.ko: exports drift"
old_u = {r[-1] for r in GATE["nm"](tmp_old, "-u")}
new_u = {r[-1] for r in GATE["nm"](sysmon / "qcom_sysmon.ko", "-u")}
assert old_u == new_u, f"qcom_sysmon.ko: imports added={sorted(new_u-old_u)} removed={sorted(old_u-new_u)}"
assert dict(GATE["versions"](old_blob)) == dict(GATE["versions"](new_blob)), "qcom_sysmon.ko: CRC drift"
print("provenance qcom_sysmon.ko: modinfo/exports/imports/CRCs identical to E5C4 ramdisk")
print("provenance PASS: pristine sources reproduce E5BV/E5C4 module behavior exactly.")
PYEOF2
printf 'provenance PASS logged.\n' | tee "$review/logs/build.log"

# 6. Apply the E5C7 delta (DSP-side tracing + PDR retry), then the E5C9
#    addressed-transaction delta, and rebuild.
patch --fuzz=0 -d "$audio" -p1 < "$review/src/qcom_glink_native-e5c7.patch"
patch --fuzz=0 -d "$audio" -p1 < "$review/src/pdr_interface-e5c7.patch"
patch --fuzz=0 -d "$qrtr" -p1 < "$review/src/ns-e5c7.patch"
patch --fuzz=0 -d "$audio" -p1 < "$review/src/qcom_glink_native-e5c9.patch"
patch --fuzz=0 -d "$audio" -p1 < "$review/src/pdr_interface-e5c9.patch"
patch --fuzz=0 -d "$qrtr" -p1 < "$review/src/af_qrtr-e5c9.patch"
patch --fuzz=0 -d "$sysmon" -p1 < "$review/src/qcom_sysmon-e5c9.patch"
make -C "$kernel" "${common[@]}" M="$audio" \
    KBUILD_EXTRA_SYMBOLS="$audio/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/audio-build.log"
make -C "$kernel" "${common[@]}" M="$qrtr" KBUILD_EXTRA_SYMBOLS="$peers" -j4 modules \
    2>&1 | tee "$review/logs/qrtr-build.log"
make -C "$kernel" "${common[@]}" M="$sysmon" \
    KBUILD_EXTRA_SYMBOLS="$sysmon/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/sysmon-build.log"
cp "$audio/"{qcom_glink,pdr_interface}.ko "$qrtr/qrtr.ko" "$sysmon/qcom_sysmon.ko" "$review/modules/"

# 7. Invariants vs E5BV/E5C4: no added/removed undefined imports, exports
#    unchanged, E5C7 + E5C9 markers present.
for name in qcom_glink.ko pdr_interface.ko qrtr.ko; do
    old=$(nm -u "$e5bv/modules/$name" | awk '{print $NF}' | sort -u)
    new=$(nm -u "$review/modules/$name" | awk '{print $NF}' | sort -u)
    if [[ "$old" != "$new" ]]; then
        printf 'import set changed for %s\nold: %s\nnew: %s\n' "$name" "$old" "$new" >&2
        exit 1
    fi
done
printf 'imports unchanged for qcom_glink/pdr_interface/qrtr vs E5BV: PASS\n' | tee -a "$review/logs/build.log"
python3 - "$e5c4" "$base_img" "$base_sha" "$review/modules/qcom_sysmon.ko" <<'PYEOF3'
import runpy, sys
from pathlib import Path
e5c4, base_img, base_sha, new_mod = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
E5C4 = runpy.run_path(str(Path(e5c4) / "pack.py"))
B4 = E5C4["BUILD"]
baseline = B4["checked"](Path(base_img), base_sha)
members = B4["blob_map"](B4["unpack"](baseline)["ramdisk"])
import tempfile
old_blob = members[B4["path_key"]("qcom_sysmon.ko")]
with tempfile.NamedTemporaryFile(suffix=".ko", delete=False) as f:
    f.write(old_blob)
    old_path = f.name
from pathlib import Path as P
import subprocess
old = sorted(subprocess.run(["nm", "-u", old_path], capture_output=True, text=True).stdout.split())
new = sorted(subprocess.run(["nm", "-u", str(new_mod)], capture_output=True, text=True).stdout.split())
assert old == new, "qcom_sysmon.ko import set changed"
print("imports unchanged for qcom_sysmon.ko vs E5C4 ramdisk: PASS")
PYEOF3
for marker in 'FX3E5C7 glink trace gate=apr_audio_svc+IPCRTR' \
    'FX3E5C7 pdr_retry' 'FX3E5C7 qrtr_ns new_server'; do
    found=0
    for mod in "$review/modules/"*.ko; do grep -qaF "$marker" "$mod" && found=1; done
    [[ $found == 1 ]] || { printf 'marker missing: %s\n' "$marker" >&2; exit 1; }
done
for marker in 'FX3E5C9 glink_tx_corr' 'FX3E5C9 glink_rx_done_corr' \
    'FX3E5C9 qrtr_data_ingress' 'FX3E5C9 qrtr_data_route' \
    'FX3E5C9 pdr_listener_send' 'FX3E5C9 pdr_listener_result' \
    'FX3E5C9 pdr_notifier_match' 'FX3E5C9 pdr_indication' \
    'FX3E5C9 ssctl_new_server' 'FX3E5C9 ssctl_match' \
    'FX3E5C9 sysmon_lookup_add' 'FX3E5C9 sysmon_notify_attempt' \
    'FX3E5C9 sysmon_send_event'; do
    found=0
    for mod in "$review/modules/"*.ko; do grep -qaF "$marker" "$mod" && found=1; done
    [[ $found == 1 ]] || { printf 'marker missing: %s\n' "$marker" >&2; exit 1; }
done
printf 'E5C7 + E5C9 markers present: PASS\n' | tee -a "$review/logs/build.log"
for path in .config Module.symvers include/config/kernel.release include/generated/autoconf.h; do
    cmp "$e5bv/work/vendor-out/$path" "$out/$path"
done
sha256sum "$review/modules/"*.ko "$review/work/fx3-drm-test" | tee -a "$review/logs/build.log"
