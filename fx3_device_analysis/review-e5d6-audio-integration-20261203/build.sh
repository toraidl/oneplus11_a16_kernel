#!/usr/bin/env bash
# E5D6-audio v2 build (SPEC — not yet run; see REPORT.md).
# Rebuilds qcom_glink.ko (validated-UP hold) + pdr_interface.ko
# (validated-UP hook) on the pristine+E5BV+E5C7+E5C9 stack, carries the
# other 20 closure modules byte-identical from the E5D1 donor ramdisk,
# and stages everything for pack.py to transplant onto the E5D0 base.
# Performs ZERO phone/boot/flash/commit operations.
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
workspace=$(dirname "$analysis")
platform=$workspace/oneplus11_a16/kernel_platform
kernel=$platform/msm-kernel
e5bv=$analysis/review-e5bv-audio-qrtr-20261203
e5bq=$analysis/review-e5bq-audio-pd-20261203
e5c9=$analysis/review-e5c9-audio-txn-20261203
e5d1=$analysis/review-e5d1-audio-fifo-20261203
e5d0=$analysis/review-e5d0-kgsl-full-20261203
e5d4=$analysis/review-e5d4-audio-glinkhold-20261203

# Base hashes are re-read from the bases' own SHA256SUMS at run time.
base_e5d1_img=$e5d1/E5D1-kona-audio-fifo.img
base_e5d1_sha=$(awk '/E5D1-kona-audio-fifo.img/ {print $1}' "$e5d1/SHA256SUMS")
base_e5d0_img=$e5d0/E5D0-kona-kgsl-full.img
base_e5d0_sha=$(awk '/E5D0-kona-kgsl-full.img/ {print $1}' "$e5d0/SHA256SUMS")
: "${base_e5d1_sha:?E5D1 SHA missing}"
: "${base_e5d0_sha:?E5D0 SHA missing}"

out=$review/work/vendor-out
audio=$review/work/audio-build
mode=${1:---full}
case "$mode" in --full) ;; *) printf 'usage: %s [--full]\n' "$0" >&2; exit 2;; esac
mkdir -p "$review/logs" "$review/modules" "$review/work/tmp" "$review/staged-audio"
rm -rf "$audio"; mkdir -p "$audio"

echo "$base_e5d1_sha  $base_e5d1_img" | sha256sum -c -
echo "$base_e5d0_sha  $base_e5d0_img" | sha256sum -c -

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
(review / "work" / "fx3-drm-test").write_bytes(members[b"fx3-drm-test"])
print("helper staged (must be 97eef80b…; asserted by pack.py).")
PYEOF1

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
for name in ("qcom_glink.ko", "pdr_interface.ko"):
    new_path = audio / name
    assert modinfo(e5bv / "modules" / name) == modinfo(new_path), f"{name}: modinfo drift"
    assert GATE["symbols"](e5bv / "modules" / name) == GATE["symbols"](new_path), f"{name}: exports drift"
    old_u = {r[-1] for r in GATE["nm"](e5bv / "modules" / name, "-u")}
    new_u = {r[-1] for r in GATE["nm"](new_path, "-u")}
    assert old_u == new_u, f"{name}: imports drift"
    assert dict(GATE["versions"]((e5bv / "modules" / name).read_bytes())) == dict(GATE["versions"](new_path.read_bytes())), f"{name}: CRC drift"
print("provenance PASS: pristine sources reproduce E5BV exactly.")
PYEOF2

# E5C7+E5C9 deltas, intermediate assert vs reviewed E5C9.
patch --fuzz=0 -d "$audio" -p1 < "$e5d4/src/qcom_glink_native-e5c7.patch"
patch --fuzz=0 -d "$audio" -p1 < "$e5d4/src/pdr_interface-e5c7.patch"
patch --fuzz=0 -d "$audio" -p1 < "$e5d4/src/qcom_glink_native-e5c9.patch"
patch --fuzz=0 -d "$audio" -p1 < "$e5d4/src/pdr_interface-e5c9.patch"
make -C "$kernel" "${common[@]}" M="$audio" \
    KBUILD_EXTRA_SYMBOLS="$audio/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/audio-e5c9.log"
python3 - "$e5c9" "$audio" <<'PYEOF25'
import runpy, sys
from pathlib import Path
e5c9, audio = (Path(x) for x in sys.argv[1:3])
E5C9 = runpy.run_path(str(e5c9 / "pack.py"))
GATE = E5C9["BUILD"]["GATE"]
for name in ("qcom_glink.ko", "pdr_interface.ko"):
    new_blob = (audio / name).read_bytes()
    old_blob = (e5c9 / "modules" / name).read_bytes()
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".ko", delete=False) as f:
        f.write(old_blob)
        old_path = f.name
    def modinfo(path):
        info = GATE["modinfo"](Path(path).read_bytes())
        for key in ("intree", "scmversion"):
            info.pop(key, None)
        return info
    assert modinfo(old_path) == modinfo(audio / name), f"{name}: modinfo drift vs E5C9"
    assert GATE["symbols"](old_path) == GATE["symbols"](audio / name), f"{name}: exports drift vs E5C9"
    import subprocess
    old = sorted(subprocess.run(["nm", "-u", old_path], capture_output=True, text=True).stdout.split())
    new = sorted(subprocess.run(["nm", "-u", str(audio / name)], capture_output=True, text=True).stdout.split())
    assert old == new, f"{name}: imports drift vs E5C9"
    assert dict(GATE["versions"](old_blob)) == dict(GATE["versions"](new_blob)), f"{name}: CRC drift vs E5C9"
print("intermediate PASS: E5C7+E5C9 tree reproduces reviewed E5C9 pair exactly.")
PYEOF25

# E5D6 deltas ONLY (validated-UP hold + hook; no E5D1 fifo/intent trace,
# no E5D4 throttle, no E5D3 timer).
patch --fuzz=0 -d "$audio" -p1 < "$review/src/qcom_glink_native-e5d6.patch"
patch --fuzz=0 -d "$audio" -p1 < "$review/src/pdr_interface-e5d6.patch"
make -C "$kernel" "${common[@]}" M="$audio" \
    KBUILD_EXTRA_SYMBOLS="$audio/peer.Module.symvers" qcom_glink.ko pdr_interface.ko \
    2>&1 | tee "$review/logs/audio-e5d6.log"
cp -a --reflink=auto "$audio/qcom_glink.ko" "$review/modules/qcom_glink.ko"
cp -a --reflink=auto "$audio/qcom_glink.ko" "$review/staged-audio/qcom_glink.ko"
cp -a --reflink=auto "$audio/pdr_interface.ko" "$review/modules/pdr_interface.ko"
cp -a --reflink=auto "$audio/pdr_interface.ko" "$review/staged-audio/pdr_interface.ko"

# v2 metadata asserts: exactly +1 export/+1 import; everything else pinned.
python3 - "$e5d1" "$review/modules" <<'PYEOF3'
import runpy, sys
from pathlib import Path
e5d1, modules = (Path(x) for x in sys.argv[1:3])
E5D1 = runpy.run_path(str(e5d1 / "pack.py"))
GATE = E5D1["BUILD"]["GATE"]
glink = (modules / "qcom_glink.ko").read_bytes()
for keep in (b"glink_hold gate=", b"listener_first", b"apr_hold",
             b"FX3E5D6 apr_allow", b"FX3E5D6 audio_pd_up"):
    assert keep in glink, f"missing hold marker {keep!r}"
for drop in (b"fifo_throttle", b"rxd_throttle", b"adsprpc_throttle",
             b"FX3E5D1 fifo_tx", b"FX3E5D1 rx_done_raw",
             b"FX3E5D1 intent_sel", b"FX3E5D1 intent_dsp",
             b"FX3E5D4 ", b"fx3_e5d4_"):
    assert drop not in glink, f"stripped build still contains {drop!r}"
    assert drop not in (modules / "pdr_interface.ko").read_bytes(), \
        f"pdr build contains {drop!r}"
old_ge, old_gc = GATE["symbols"](e5d1 / "modules" / "qcom_glink.ko")
new_ge, new_gc = GATE["symbols"](modules / "qcom_glink.ko")
assert set(new_ge) - set(old_ge) == {"fx3_e5d6_audio_pd_up"}, "glink export delta wrong"
assert set(old_ge) - set(new_ge) == set(), "glink lost exports"
assert {k: v for k, v in dict(new_gc).items() if k != "fx3_e5d6_audio_pd_up"} == dict(old_gc), "glink CRC drift beyond added export"
old_pe, old_pc = GATE["symbols"](e5d1 / "modules" / "pdr_interface.ko")
new_pe, new_pc = GATE["symbols"](modules / "pdr_interface.ko")
assert set(new_pe) == set(old_pe), "pdr exports changed"
assert set(dict(new_pc)) - set(dict(old_pc)) == {"fx3_e5d6_audio_pd_up"}, "pdr import delta wrong"
assert {k: v for k, v in dict(old_pc).items()} == {k: dict(new_pc)[k] for k in dict(old_pc)}, "pdr CRC drift"
print("v2 metadata PASS: hold present, zero throttle/spam, +1 export/+1 import only.")
PYEOF3
printf 'v2 build logged.\n' | tee "$review/logs/build.log"
