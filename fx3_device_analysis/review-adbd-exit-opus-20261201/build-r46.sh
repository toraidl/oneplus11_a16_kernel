#!/usr/bin/env bash
set -euo pipefail
umask 022

here="$(cd -- "$(dirname -- "$0")" && pwd)"
d="${here%/*}"
ndk=/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64
r39="$d/review-dwc3-iommu-sol-20261201/r38-build"
r36="$d/review-vendor-stage-neon-20261201"
source="$here/r46/init-r46.c"
helper="$here/r46/early-adb-r46.c"
collector="$here/r46/collector-r46.h"
ramdisk="$r36/candidate/initramfs-stock-e4f-r36.cpio.gz"
dtb="$d/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb"
pack="$d/phase2-ufs-e4-20261130/tools/pack_boot.py"

if [[ $# -ne 1 ]]; then
    printf '%s\n' 'Usage: bash build-r46.sh /absolute/path/to/authorized-host/adbkey.pub' >&2
    exit 2
fi
key="$(realpath -- "$1")"
sha256sum -c <<EOF_HASH
6156dd4e5e466333197a00b8d20bca72c292186643b749dcaaa3aa9164afb1de  $ndk/bin/clang
5c8d309513b771f29e8004238bcb3e5e82c4d05d2719ebaa0558a608da9a7380  $r39/r39.img
983e52d0d111c93662062bb043e744f7ca3bb1f8c71ce0ad774143e251b46a53  $r39/Image-r39
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  $r39/cmdline.txt
0e63e489af87cfdc14fe880cec8474b651ecc788a67452b9488b06e2d37d4aee  $source
64292928e036cc981a66088db073ca78b719046f0c085f4184236152025e4882  $helper
a67475ec4a44b46ef3fa69a785b2502de9efa2bb19e8a4c17e4fa21a768eb868  $collector
a4c14ad76de59011c85508b6d0f5fa5072277799bf90504eda353e08fb3afeb6  $ramdisk
f7686af17a972b6d91ce7e6ef84457fe879d3985b72184067c2c1f7e4ef05786  $dtb
97aba566d3174a32a45e58e4d5db127d359407b5dc6e3ca7f9845058181e7b9a  $pack
EOF_HASH
out="$(mktemp -d "$here/r46-offline.XXXXXX")"
export LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=0 TMPDIR="$out"
cc="$ndk/bin/aarch64-linux-android35-clang"

python3 - "$source" "$here/wrapper-addition.c" "$key" "$out" <<'PY'
import base64
import hashlib
import json
import sys
from pathlib import Path

source, addition, key, out = map(Path, sys.argv[1:])
raw = key.read_bytes()
lines = raw.splitlines()
if len(lines) != 1 or not lines[0].split():
    raise SystemExit("expected exactly one ADB public key")
blob = lines[0].split()[0]
encoded = base64.b64decode(blob, validate=True)
if (len(encoded) != 524 or int.from_bytes(encoded[:4], "little") != 64
        or int.from_bytes(encoded[520:], "little") not in (3, 65537)):
    raise SystemExit("expected Android RSAPublicKey 2048-bit encoding")
n0inv = int.from_bytes(encoded[4:8], "little")
modulus = int.from_bytes(encoded[8:264], "little")
rr = int.from_bytes(encoded[264:520], "little")
if (modulus.bit_length() != 2048 or modulus % 2 == 0
        or (modulus * n0inv) % 2**32 != 2**32 - 1
        or rr != pow(2, 4096, modulus)):
    raise SystemExit("inconsistent ADB RSA public key parameters")
public_line = blob.decode("ascii") + " fx3-early-adb\n"
(out / "host-key.h").write_text("static const char fx3_host_key[] = " + json.dumps(public_line) + ";\n")
(out / "host-public-key.sha256").write_text(hashlib.sha256(encoded).hexdigest() + "\n")
text = source.read_text()
anchor = '\tparent_kmsg(wfd, "FX3E4: EXEC_STOCK_INIT\\n");'
if text.count(anchor) != 1:
    raise SystemExit("unexpected r36 wrapper insertion point")
(out / "init-r46.c").write_text(text.replace(anchor, addition.read_text() + anchor, 1))
PY

"$cc" -std=gnu11 -Os -ffreestanding -fno-builtin -fno-stack-protector \
    -static -nostdlib -Wl,-e,_start "$out/init-r46.c" -o "$out/init"
"$cc" -std=gnu11 -O2 -Wall -Wextra -Werror -static -I "$out" -I "$here/r46" \
    "$helper" -o "$out/fx3-early-adb"
for binary in "$out/init" "$out/fx3-early-adb"; do
    readelf -h "$binary" > "$binary.elf.txt"
    readelf -l "$binary" >> "$binary.elf.txt"
    readelf -d "$binary" >> "$binary.elf.txt"
    rg -q 'Machine:.*AArch64' "$binary.elf.txt"
    if rg -q 'INTERP|NEEDED' "$binary.elf.txt"; then
        printf 'Unexpected dynamic dependency in %s\n' "$binary" >&2
        exit 1
    fi
done

python3 "$here/edit-ramdisk.py" "$ramdisk" "$out/init" "$out/fx3-early-adb" \
    "$out/initramfs-r46.cpio.gz"
cmdline="$(cat "$r39/cmdline.txt")"
python3 "$pack" "$out/r46.img" "$r39/Image-r39" "$out/initramfs-r46.cpio.gz" "$dtb" "$cmdline"
python3 - "$r39/r39.img" "$out/r46.img" "$r39/Image-r39" "$out/initramfs-r46.cpio.gz" \
    "$dtb" "$r39/cmdline.txt" <<'PY'
import struct
import sys
from pathlib import Path

base, image, kernel, ramdisk, dtb, cmdline = map(Path, sys.argv[1:])
data = image.read_bytes()
baseline = base.read_bytes()
assert data[:8] == b"ANDROID!"
assert struct.unpack_from("<II", data, 36) == (4096, 2)
assert data[:16] == baseline[:16] and data[20:4096] == baseline[20:4096]
assert (data[64:576] + data[608:1632]).split(b"\0", 1)[0] == cmdline.read_bytes().rstrip(b"\n")
offset = 4096
for item, field in ((kernel, 8), (ramdisk, 16), (dtb, 1648)):
    size, = struct.unpack_from("<I", data, field)
    assert data[offset:offset + size] == item.read_bytes(), item
    offset += (size + 4095) & ~4095
assert offset == len(data)
PY
(
    cd "$out"
    sha256sum init fx3-early-adb initramfs-r46.cpio.gz r46.img > SHA256SUMS
    sha256sum -c SHA256SUMS
)
printf 'r46 offline image: %s\n' "$out/r46.img"
