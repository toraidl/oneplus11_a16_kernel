#!/usr/bin/env bash
set -euo pipefail
R=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$R")
A=$F/review-e5al-legacy-setcrtc-20261202
E=$F/review-e5t-dsi-build-20261202
C=$F/review-r47msg-display-stagea-20261202
B=$F/review-r47-qseecom-module-20261201
K=$F/review-r47m-qseecomd-20261202
P=$F/phase2-ufs-e4-20261130/tools/pack_boot.py
CMD=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
base=$A/work/initramfs-e5al.cpio.gz
image=$R/E5ao-cold-takeover.img
ramdisk=$R/work/initramfs-e5ao.cpio.gz
drm=$R/src/display-drivers/msm/msm_drm.ko
dispcc=$R/src/clocks/dispcc-sm8250.ko
helper=$R/work/fx3-drm-test
export TMPDIR="$R/work/tmp" PYTHONDONTWRITEBYTECODE=1

sha256sum -c <<EOF_HASH
5c98f545f1775d0a38285d65eb8398a7ffe57eb06bd8c97955f8be478c042657  $A/E5al-legacy-setcrtc.img
b38a73039b3260a98f777acf984c798aefbeeed70ffc21f6911cd4c5958daf9b  $base
cda298eef83b537fe06a02d6b10853bd06c7051e08a7830eccdd236850c9ba7c  $E/msm_drm.ko
85991c6c4a54a289b7c6a2aa45549724bcc24246f1185636588748fb1627f83b  $C/dispcc-sm8250.ko
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $K/Image-r47m
8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66  $E/dtb-e5s-display.dtb
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  $CMD
EOF_HASH
test -s "$helper"
test -s "$drm"

reviewed=$F/review-e5an-sol-dispcc-20261202/dispcc-sm8250.ko
rebuilt=$R/work/dispcc-sm8250.rebuilt.ko
if [[ ! -f "$rebuilt" ]]; then
  VENDOR_KBUILD=1 bash "$R/build-drm.sh" clocks >"$R/work/build-clocks.log" 2>&1
  cp "$dispcc" "$rebuilt"
fi
printf '%s  %s\n' \
  '3c66d3765fb2dd9ab6e66e827bf31c5cf8fb5e788c6c3d9dc886c9fa0395bb56' "$reviewed" | sha256sum -c -
cmp "$R/src/clocks/dispcc-sm8250.c" "$F/review-e5an-sol-dispcc-20261202/src/clocks/dispcc-sm8250.c"
python3 "$R/verify-dispcc-rebuild.py" "$rebuilt" "$reviewed" "$B/tools/offline-gate.py" >"$R/work/dispcc-rebuild-comparison.txt"
cp "$reviewed" "$dispcc"

cmp "$E/work/vendor-out/.config" "$R/work/vendor-out/.config"
cmp "$E/work/vendor-out/Module.symvers" "$R/work/vendor-out/Module.symvers"

python3 "$E/scripts/verify-boot.py" "$A/E5al-legacy-setcrtc.img" "$K/Image-r47m" \
  "$base" "$E/dtb-e5s-display.dtb" "$CMD" "$K/r47m-sg.img" >"$R/work/baseline-readback.txt"

python3 - "$R" "$B" "$base" <<'PY'
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import sys

r, b, base = map(Path, sys.argv[1:])
entries = runpy.run_path(str(b / "tools/edit-initramfs.py"))["entries"]
files = {name: data for name, _, data, _ in entries(gzip.decompress(base.read_bytes()))}
key = b"lib/modules/5.15/modules.options"
assert hashlib.sha256(files[key]).hexdigest() == \
    "52228acca6224fe396a15799815234d8f22511bd639038afb9b51b4818af5f83"
work = r / "work"
options = work / "modules.options"
append = (r / "patches/modules.options.append").read_bytes()
assert append == b"options msm_drm fx3_cold_takeover=1\n"
options.write_bytes(files[key] + append)
(work / "initramfs-spec.json").write_text(json.dumps({
    "replace": {
        key.decode(): str(options),
        "lib/modules/5.15/msm_drm.ko": str(r / "src/display-drivers/msm/msm_drm.ko"),
        "lib/modules/5.15/dispcc-sm8250.ko": str(r / "src/clocks/dispcc-sm8250.ko"),
        "fx3-drm-test": str(work / "fx3-drm-test"),
    },
    "add_template": "fx3-early-adb",
}, indent=2) + "\n")
PY

python3 "$B/tools/edit-initramfs.py" "$base" "$ramdisk" \
  "$R/work/initramfs-spec.json" >"$R/work/initramfs-edit.log"
python3 "$P" "$image" "$K/Image-r47m" "$ramdisk" \
  "$E/dtb-e5s-display.dtb" "$(cat "$CMD")" >"$R/work/pack.log"

{
  python3 "$E/scripts/verify-boot.py" "$image" "$K/Image-r47m" "$ramdisk" \
    "$E/dtb-e5s-display.dtb" "$CMD" "$A/E5al-legacy-setcrtc.img"
  echo "verify-boot PASS"
} >"$R/work/payload-readback.txt"
python3 "$R/patches/verify-members.py" "$A/E5al-legacy-setcrtc.img" "$image" \
  "$B/tools" "$R" >"$R/work/member-readback.txt"

modinfo "$drm" >"$R/work/msm_drm.modinfo"
modinfo "$dispcc" >"$R/work/dispcc-sm8250.modinfo"
rg -q 'fx3_cold_takeover' "$R/work/msm_drm.modinfo"
strings "$drm" | rg 'FX3SEL E5AM' >"$R/work/msm_drm.markers.txt"
strings "$helper" | rg 'FX3SEL E5AM|cold_initial|takeover_off|clock_count' >"$R/work/helper.markers.txt"
rg -q 'cold_takeover_ready' "$R/work/msm_drm.markers.txt"
rg -q 'cold_initial' "$R/work/helper.markers.txt"
! rg -q 'takeover_off' "$R/work/helper.markers.txt"
python3 "$B/tools/offline-gate.py" "$B/kernel/vmlinux" \
  "$B/kernel/modules.builtin" "$image" >"$R/work/offline-gate.txt"
rg -x 'RESULT PASS' "$R/work/offline-gate.txt"
