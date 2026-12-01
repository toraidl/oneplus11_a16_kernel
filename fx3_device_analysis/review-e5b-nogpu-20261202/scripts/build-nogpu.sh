#!/usr/bin/env bash
# E5b-noGPU: the single-variable E5b subset (early null-display property +
# /dev/ion heap 25 + qseecom/fx3-ion split) on the original DTB, with no
# GPU modules.  Everything else is the known-good r47m-sg payload.
# Inputs are hash-pinned; outputs land in this directory.
set -euo pipefail
E=$(cd -- "$(dirname -- "$0")/.." && pwd)
F=$(dirname "$E")
P=$F/review-e5b-20261202
S=$F/review-r47m-qseecomd-20261202
B=$F/review-r47-qseecom-module-20261201
DTB0=$F/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb
CMDLINE=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
PACK=$F/phase2-ufs-e4-20261130/tools/pack_boot.py
sha256sum -c <<EOF_HASH
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $S/Image-r47m
dd761e97a061d6d7913c96d2ac0b4b87eaa853bf8ef40805b291c7c31f54640a  $S/initramfs-r47m-sg.cpio.gz
39f2523ea6bc136aab05ae2f2640ce2509f7e0400ad3ba0efa4878f4ed816de3  $S/r47m-sg.img
f7686af17a972b6d91ce7e6ef84457fe879d3985b72184067c2c1f7e4ef05786  $DTB0
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  $CMDLINE
97aba566d3174a32a45e58e4d5db127d359407b5dc6e3ca7f9845058181e7b9a  $PACK
d2df862d7adc286919fc3a2e8698f381dda4686b424089c7a0e6c517dcc3a7c5  $B/tools/edit-initramfs.py
aa79957c103b767731f7d36ad092920877d03aa82c48ade9d6d9cde230478a44  $P/fx3-early-adb
1440c7388f770ea64857e9d7893d01f76b9d40ee2d2ee694dac7740451c77f38  $P/fx3-ion.ko
dab0584139607455711f1c3d4b353292add0985789a2e4897fa15d43643523c0  $P/qseecom.ko
95f24e22242190711810ca109b2c5bd974b294e5ed5b83300fc6f87582c1ccda  $P/fx3-ion-probe
EOF_HASH

cp "$P/fx3-early-adb" "$E/fx3-early-adb"
cp "$P/fx3-ion.ko"    "$E/fx3-ion.ko"
cp "$P/qseecom.ko"    "$E/qseecom.ko"
cp "$P/fx3-ion-probe" "$E/fx3-ion-probe"
cp "$DTB0"            "$E/dtb-nogpu.dtb"

# Derive the module lists from the r47m-sg initramfs itself: only the two
# last entries (qseecom, sg) move, to make room for fx3-ion before qseecom.
L=$E/initramfs-lists; mkdir -p "$L"
python3 - "$S/initramfs-r47m-sg.cpio.gz" "$L" "$E/fx3-ion.ko" <<'PY'
import gzip, subprocess, sys
from pathlib import Path
ramdisk, L, ion = map(Path, sys.argv[1:])
raw = gzip.decompress(ramdisk.read_bytes())
pos, out = 0, {}
while True:
    f = [int(raw[i:i+8], 16) for i in range(pos+6, pos+110, 8)]
    ne = pos + 110 + f[11]
    name = raw[pos+110:ne-1].decode()
    st = (ne + 3) & ~3; en = (st + f[6] + 3) & ~3
    out[name] = raw[st:st+f[6]]; pos = en
    if name == "TRAILER!!!":
        break
base_load = out["lib/modules/5.15/modules.load"].decode().split()
assert base_load[-2:] == ["qseecom.ko", "sg.ko"], base_load[-4:]
load = base_load[:-2] + ["fx3-ion.ko", "qseecom.ko", "sg.ko"]
(L / "modules.load").write_text("\n".join(load) + "\n")
dep = out["lib/modules/5.15/modules.dep"].decode().splitlines()
dep = [l for l in dep if not l.startswith("qseecom.ko:")]
dep += ["qseecom.ko: fx3-ion.ko qcom-scm.ko", "fx3-ion.ko:"]
(L / "modules.dep").write_text("\n".join(dep) + "\n")
alias = out["lib/modules/5.15/modules.alias"].decode().rstrip("\n").split("\n")
modaliases = subprocess.check_output(["modinfo", "-F", "alias", str(ion)], text=True).split()
for a in modaliases:
    alias.append(f"alias {a} fx3_ion")
(L / "modules.alias").write_text("\n".join(alias) + "\n")
print(f"modules.load: {len(load)} entries; fx3-ion at {load.index('fx3-ion.ko')+1}, "
      f"qseecom at {load.index('qseecom.ko')+1}, sg at {load.index('sg.ko')+1}")
print(f"fx3-ion aliases: {len(modaliases)}")
PY

cat > "$E/patches/initramfs-spec.json" <<EOF_SPEC
{
  "replace": {
    "fx3-early-adb": "$E/fx3-early-adb",
    "lib/modules/5.15/qseecom.ko": "$E/qseecom.ko",
    "lib/modules/5.15/modules.load": "$L/modules.load",
    "lib/modules/5.15/modules.dep": "$L/modules.dep",
    "lib/modules/5.15/modules.alias": "$L/modules.alias"
  },
  "add": {
    "lib/modules/5.15/fx3-ion.ko": "$E/fx3-ion.ko"
  },
  "add_template": "lib/modules/5.15/qseecom.ko"
}
EOF_SPEC
cat > "$E/patches/initramfs-spec-probe.json" <<EOF_SPEC
{
  "replace": {},
  "add": {
    "fx3-ion-probe": "$E/fx3-ion-probe"
  },
  "add_template": "fx3-early-adb"
}
EOF_SPEC

rm -f "$E/initramfs-nogpu-1.cpio.gz" "$E/initramfs-nogpu.cpio.gz" "$E/e5b-nogpu.img"  # outputs of this script only
python3 "$B/tools/edit-initramfs.py" "$S/initramfs-r47m-sg.cpio.gz" "$E/initramfs-nogpu-1.cpio.gz" "$E/patches/initramfs-spec.json"
python3 "$B/tools/edit-initramfs.py" "$E/initramfs-nogpu-1.cpio.gz" "$E/initramfs-nogpu.cpio.gz" "$E/patches/initramfs-spec-probe.json"
python3 "$PACK" "$E/e5b-nogpu.img" "$S/Image-r47m" "$E/initramfs-nogpu.cpio.gz" "$E/dtb-nogpu.dtb" "$(cat "$CMDLINE")"
sha256sum "$E/initramfs-nogpu.cpio.gz" "$E/dtb-nogpu.dtb" "$E/e5b-nogpu.img"
