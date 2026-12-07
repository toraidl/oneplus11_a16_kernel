#!/usr/bin/env bash
# Re-extract work/mhi0.dts (the qcom,mhi@0 subtree) from a boot image.
# Usage: tools/extract_mhi0_dts.sh <boot-integrated-*.img> [outdir]
#
# The boot image is an Android v2 header: page 0 = header+cmdline, then
# kernel, ramdisk, (recovery_dtbo), then the DTB.  Only the DTB is extracted;
# nothing is written outside the given output directory.
set -euo pipefail
img=${1:?boot image}
out=${2:-$(cd "$(dirname "$0")/.." && pwd)/work}
dtc=/home/bruce/kernel_build/.kernel-sources/e5-src/scripts/dtc/dtc
mkdir -p "$out"
python3 - "$img" "$out" <<'PY'
import struct, sys
img, out = sys.argv[1], sys.argv[2]
d = open(img, 'rb').read()
assert d[:8] == b'ANDROID!'
ks, ka, rs, ra, ss, sa, ta, ps, hv = struct.unpack('<9I', d[8:44])
rdtbo = struct.unpack('<I', d[1632:1636])[0]
ds = struct.unpack('<I', d[1648:1652])[0]
pages = lambda n: (n + ps - 1) // ps
off = ps + pages(ks) * ps + pages(rs) * ps + pages(ss) * ps
if hv >= 1:
    off += pages(rdtbo) * ps
open(out + '/dtb.bin', 'wb').write(d[off:off + ds])
print(f'kernel={ks} ramdisk={rs} dtb={ds} header_version={hv}')
PY
"$dtc" -I dtb -O dts -o "$out/boot27.dts" "$out/dtb.bin" 2>/dev/null
python3 - "$out" <<'PY'
import sys
out = sys.argv[1]
lines = open(out + '/boot27.dts').read().splitlines()
start = next(i for i, l in enumerate(lines) if l.strip() == 'qcom,mhi@0 {')
depth = 0
for n in range(start, len(lines)):
    depth += lines[n].count('{') - lines[n].count('}')
    if depth == 0:
        end = n
        break
open(out + '/mhi0.dts', 'w').write('\n'.join(lines[start:end + 1]) + '\n')
print(f'mhi0.dts lines {start + 1}-{end + 1}')
PY
