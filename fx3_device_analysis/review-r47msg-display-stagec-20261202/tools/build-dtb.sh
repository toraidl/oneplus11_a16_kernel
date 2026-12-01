#!/usr/bin/env bash
# Produce dt/dtb-e5c-display.dtb from the pinned base DTB and the reviewed DTS patch.
set -euo pipefail
S=$(cd -- "$(dirname -- "$0")/.." && pwd)
F=$(dirname "$S")
T=$F/../oneplus11_a16/kernel_platform/build/kernel/build-tools/path/linux-x86
BASE=$F/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb
DTBO=$F/dtbo/dtbo.0
W=$S/work
echo "f7686af17a972b6d91ce7e6ef84457fe879d3985b72184067c2c1f7e4ef05786  $BASE" | sha256sum -c -
echo "568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6  $DTBO" | sha256sum -c -
"$T/dtc" --version
"$T/dtc" -q -I dtb -O dts -o "$W/base.dts" "$BASE"
"$T/dtc" -q -I dts -O dtb -o "$W/base-roundtrip.dtb" "$W/base.dts"
cmp "$BASE" "$W/base-roundtrip.dtb"
echo "ROUNDTRIP base dtb -> dts -> dtb byte-identical"
cp "$W/base.dts" "$W/patched.dts"
patch --no-backup-if-mismatch -s "$W/patched.dts" "$S/patches/0001-base-dtb-display-gpu-bindings.dts.patch"
"$T/dtc" -q -I dts -O dtb -o "$S/dt/dtb-e5c-display.dtb" "$W/patched.dts"
"$T/ufdt_apply_overlay" "$BASE" "$DTBO" "$W/effective-orig.dtb"
"$T/ufdt_apply_overlay" "$S/dt/dtb-e5c-display.dtb" "$DTBO" "$S/dt/effective-e5c.dtb"
"$T/dtc" -q -I dtb -O dts -o "$S/dt/effective-e5c.dts" "$S/dt/effective-e5c.dtb"
