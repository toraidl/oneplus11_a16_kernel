#!/usr/bin/env bash
# E5D3 build: APR-hold ordering stimulus on the verified E5D1 base.
# Rebuild ONLY q6core.ko; delta holds every CORE query for 7 s after
# core diagnostic_start (existing jiffies clock) so the in-flight QMI
# listener txn 0 (normal 5 s wait) resolves before the first APR CORE
# DATA write. APR channel stays open, intent advertisement untouched.
# Carry forward the four E5D1 trace modules byte-identically
# (qcom_glink, pdr_interface, qrtr, qcom_sysmon) plus the two reused
# binaries (frpc-adsprpc, qrtr-smd). Mechanism (c), 6 s start floor,
# +15/+20 s PDR retries and +130 s watchdog retained (E5C4 helper /
# E5C7 retry / E5C9 gate untouched). Zero fstab/vendor/system/Image/
# DTB/cmdline change.
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
workspace=$(dirname "$analysis")
platform=$workspace/oneplus11_a16/kernel_platform
kernel=$platform/msm-kernel
e5bp=$analysis/review-e5bp-apr-wiretruth-20261203
e5d1=$analysis/review-e5d1-audio-fifo-20261203
base_img=$e5d1/E5D1-kona-audio-fifo.img
base_sha=1748aed485d0e453a2eae32e2cde5cd185123e6a7e482087a1dca5aa2fdd5fe7
out=$review/work/vendor-out
q6=$review/work/q6-build
mode=${1:---full}
case "$mode" in
    --full) ;;
    *) printf 'usage: %s [--full]\n' "$0" >&2; exit 2 ;;
esac
mkdir -p "$review/logs" "$review/modules" "$review/work/tmp"
# Fresh source staging on re-run (never reuse a previously patched tree).
rm -rf "$q6"
mkdir -p "$q6"
# 0. Pinned kernel/module/helper/vendor-out inputs (E5BP q6core lineage +
#    E5D1 carried modules, helper and frozen vendor-out files).
(cd "$workspace" && sha256sum -c "$review/src/build-inputs.sha256")
# 1. The E5D1 base image must be the reviewed one (verified E5D1 base).
echo "$base_sha  $base_img" | sha256sum -c -
# 2. Carry forward the E5D1 trace modules byte-identically: the four E5D1
#    trace modules plus the two reused binaries from the E5D1 image lineage.
for name in qcom_glink.ko pdr_interface.ko qrtr.ko qcom_sysmon.ko frpc-adsprpc.ko qrtr-smd.ko; do
    cp -a --reflink=auto "$e5d1/modules/$name" "$review/modules/$name"
    cmp "$e5d1/modules/$name" "$review/modules/$name"
done
# 3. E5D1 helper carried forward byte-identically (mechanism (c) unchanged).
cmp "$e5d1/work/fx3-drm-test" "$review/work/fx3-drm-test" 2>/dev/null || \
    cp -a --reflink=auto "$e5d1/work/fx3-drm-test" "$review/work/fx3-drm-test"
if [[ ! -d $out ]]; then
    cp -a --reflink=auto "$e5d1/work/vendor-out" "$out"
fi
export TMPDIR="$review/work/tmp"
export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$platform/prebuilts/kernel-build-tools/linux-x86/bin:$PATH"
common=(O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-)

# 4. Extract the base E5D1 q6core.ko from the reviewed image and prove the
#    pinned E5BP lineage file is byte-identical to it (E5D1 carried E5BP's
#    q6core; the Refs pin is review-e5bp-apr-wiretruth-20261203
#    work/module-build/q6core.c:134 for q6core_query and :231 for the
#    retry schedule).
python3 - "$e5d1" "$e5bp" "$review" <<'PYEOF1'
import runpy, sys
from pathlib import Path
e5d1, e5bp, review = (Path(x) for x in sys.argv[1:4])
E5D1 = runpy.run_path(str(e5d1 / "pack.py"))
BUILD = E5D1["BUILD"]
baseline = BUILD["checked"](e5d1 / "E5D1-kona-audio-fifo.img",
                             "1748aed485d0e453a2eae32e2cde5cd185123e6a7e482087a1dca5aa2fdd5fe7")
members = BUILD["blob_map"](BUILD["unpack"](baseline)["ramdisk"])
base_q6 = members[BUILD["path_key"]("q6core.ko")]
pinned_q6 = (e5bp / "modules" / "q6core.ko").read_bytes()
assert base_q6 == pinned_q6, "E5D1 ramdisk q6core.ko differs from pinned E5BP q6core.ko"
(review / "work" / "e5d1-q6core.ko").write_bytes(base_q6)
print("lineage PASS: E5D1 ramdisk q6core.ko byte-identical to pinned E5BP q6core.ko")
PYEOF1

# 5. Stage the pinned E5BP q6core sources exactly (q6core_query at
#    q6core.c:134, retry schedule at q6core.c:231) with a solo-module
#    Kbuild; peer symbols are the pinned E5BP peer set plus the qcom_apr
#    exports the joint E5BP build saw (same pattern as E5BK).
cp "$e5bp/work/module-build/"{q6core.c,q6core.h,q6dsp-errno.h} "$q6/"
cp "$e5bp/work/module-build/peer.Module.symvers" "$q6/peer.Module.symvers"
awk -F '\t' '$3 ~ /\/qcom_apr$/ { print }' \
    "$e5bp/work/module-build/Module.symvers" >> "$q6/peer.Module.symvers"
printf 'obj-m := q6core.o\n' > "$q6/Kbuild"
make -C "$kernel" "${common[@]}" M="$q6" \
    KBUILD_EXTRA_SYMBOLS="$q6/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/q6-provenance.log"
# 6. Provenance: without the E5D3 delta the staged tree must reproduce
#    the E5D1 base q6core.ko behavior exactly (project standard:
#    modinfo minus intree/scmversion, exported symbols, undefined
#    imports, modversion CRC maps; E5BP+E5BK markers, no E5D3 marker).
python3 - "$review" <<'PYEOF2'
import runpy, sys
from pathlib import Path
review = Path(sys.argv[1])
E5D1 = runpy.run_path(str(review.parent / "review-e5d1-audio-fifo-20261203" / "pack.py"))
GATE = E5D1["GATE"]
def modinfo(path):
    blob = Path(path).read_bytes()
    info = GATE["modinfo"](blob)
    for key in ("intree", "scmversion"):
        info.pop(key, None)
    return info
old_path = review / "work" / "e5d1-q6core.ko"
new_path = review / "work" / "q6-build" / "q6core.ko"
old_blob, new_blob = old_path.read_bytes(), new_path.read_bytes()
assert modinfo(old_path) == modinfo(new_path), "q6core.ko: modinfo drift vs E5D1 base"
assert GATE["symbols"](old_path) == GATE["symbols"](new_path), "q6core.ko: exports drift vs E5D1 base"
old_u = {r[-1] for r in GATE["nm"](old_path, "-u")}
new_u = {r[-1] for r in GATE["nm"](new_path, "-u")}
assert old_u == new_u, f"q6core.ko: imports changed vs E5D1 base added={sorted(new_u-old_u)} removed={sorted(old_u-new_u)}"
assert dict(GATE["versions"](old_blob)) == dict(GATE["versions"](new_blob)), "q6core.ko: CRC drift vs E5D1 base"
for marker in (b"FX3E5BP q6core_rx", b"FX3E5BP q6core_probe",
               b"FX3E5BK q6core_retry", b"FX3E5BK LSM_retry",
               b"FX3E5BH q6core_get_state", b"FX3E5BH LSM service version"):
    assert marker in new_blob, f"pinned marker missing in provenance build: {marker!r}"
assert b"FX3E5D3" not in new_blob, "E5D3 marker leaked into provenance build"
print("provenance PASS: pinned E5BP sources reproduce E5D1 base q6core.ko behavior exactly.")
PYEOF2
printf 'provenance PASS logged.\n' | tee "$review/logs/build.log"

# 7. Apply the E5D3 APR-hold ordering delta and rebuild.
patch --fuzz=0 -d "$q6" -p1 < "$review/src/q6core-e5d3.patch"
make -C "$kernel" "${common[@]}" M="$q6" \
    KBUILD_EXTRA_SYMBOLS="$q6/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/q6-build.log"
cp "$q6/q6core.ko" "$review/modules/"

# 8. Invariants vs E5D1 base: no added/removed undefined imports, exports
#    and modversion CRCs unchanged, pinned markers retained plus E5D3
#    hold/allow markers in q6core only.
old=$(nm -u "$review/work/e5d1-q6core.ko" | awk '{print $NF}' | sort -u)
new=$(nm -u "$review/modules/q6core.ko" | awk '{print $NF}' | sort -u)
if [[ "$old" != "$new" ]]; then
    printf 'import set changed for q6core.ko\nold: %s\nnew: %s\n' "$old" "$new" >&2
    exit 1
fi
printf 'imports unchanged for q6core.ko vs E5D1 base: PASS\n' | tee -a "$review/logs/build.log"
python3 - "$review" <<'PYEOF3'
import runpy, sys
from pathlib import Path
review = Path(sys.argv[1])
E5D1 = runpy.run_path(str(review.parent / "review-e5d1-audio-fifo-20261203" / "pack.py"))
GATE = E5D1["GATE"]
old_path = review / "work" / "e5d1-q6core.ko"
new_path = review / "modules" / "q6core.ko"
old_blob, new_blob = old_path.read_bytes(), new_path.read_bytes()
def modinfo(path):
    blob = Path(path).read_bytes()
    info = GATE["modinfo"](blob)
    for key in ("intree", "scmversion"):
        info.pop(key, None)
    return info
assert modinfo(old_path) == modinfo(new_path), "q6core.ko: modinfo drift"
assert GATE["symbols"](old_path) == GATE["symbols"](new_path), "q6core.ko: exports drift"
assert dict(GATE["versions"](old_blob)) == dict(GATE["versions"](new_blob)), "q6core.ko: CRC drift"
print("exports/CRCs unchanged for q6core.ko vs E5D1 base: PASS")
PYEOF3
for marker in 'FX3E5BP q6core_rx' 'FX3E5BP q6core_probe' \
    'FX3E5BK q6core_retry' 'FX3E5BK LSM_retry' \
    'FX3E5BH q6core_get_state' 'FX3E5BH LSM service version'; do
    grep -qaF "$marker" "$review/modules/q6core.ko" || { printf 'pinned marker missing in q6core.ko: %s\n' "$marker" >&2; exit 1; }
done
for marker in 'FX3E5D3 apr_core_hold' 'FX3E5D3 apr_core_allow'; do
    grep -qaF "$marker" "$review/modules/q6core.ko" || { printf 'E5D3 marker missing: %s\n' "$marker" >&2; exit 1; }
done
# E5D3 markers must NOT leak into carried modules (delta scoped to q6core).
for mod in "$review/modules/qcom_glink.ko" "$review/modules/pdr_interface.ko" \
           "$review/modules/qrtr.ko" "$review/modules/qcom_sysmon.ko" \
           "$review/modules/frpc-adsprpc.ko" "$review/modules/qrtr-smd.ko"; do
    if grep -qaF 'FX3E5D3' "$mod"; then printf 'E5D3 marker leaked into %s\n' "$mod" >&2; exit 1; fi
done
# Carried E5D1/E5C9/E5C7 markers still present.
for marker in 'FX3E5D1 fifo_tx' 'FX3E5C9 pdr_listener_send' 'FX3E5C9 qrtr_data_ingress' 'FX3E5C9 ssctl_new_server'; do
    found=0
    for mod in "$review/modules/"*.ko; do grep -qaF "$marker" "$mod" && found=1; done
    [[ $found == 1 ]] || { printf 'carried marker missing: %s\n' "$marker" >&2; exit 1; }
done
printf 'pinned + E5D1-carried + E5D3 q6core-only markers present: PASS\n' | tee -a "$review/logs/build.log"
for path in .config Module.symvers include/config/kernel.release include/generated/autoconf.h; do
    cmp "$e5d1/work/vendor-out/$path" "$out/$path"
done
sha256sum "$review/modules/"*.ko "$review/work/fx3-drm-test" | tee -a "$review/logs/build.log"
