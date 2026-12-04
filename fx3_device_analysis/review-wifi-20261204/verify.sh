#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "$0")/../.." && pwd)"
OUT="$ROOT/fx3_device_analysis/review-wifi-20261204"
BASE="$ROOT/fx3_device_analysis/review-battery-20261204/slice-battery-stage6/boot.img"
KOUT=/tmp/e5d9-v8-kernel-out

ok() { printf 'ok: %s\n' "$1"; }
fail() { printf 'FAIL: %s\n' "$1" >&2; exit 1; }

(cd "$ROOT" && sha256sum -c "$OUT/SHA256SUMS") || fail "evidence SHA256SUMS check failed"
ok "evidence manifest"

[[ "$(cat "$KOUT/include/config/kernel.release")" == "5.15.197-o-g5f6c469e916c-dirty" ]] || fail "kernel.release pin changed"
[[ "$(sha256sum "$KOUT/vmlinux" | cut -d' ' -f1)" == "e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92" ]] || fail "pinned vmlinux changed"
[[ "$(sha256sum "$KOUT/Module.symvers" | cut -d' ' -f1)" == "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f" ]] || fail "pinned Module.symvers changed"
cmp -s "$KOUT/.config" "$ROOT/fx3_device_analysis/review-battery-20261204/slice-battery-stage6/work/pinned-kernel.config" || fail "pinned .config differs from Stage6 record"
grep -qx '# CONFIG_CFG80211 is not set' "$KOUT/.config" || fail "expected CFG80211 blocker evidence changed"
grep -qx '# CONFIG_QRTR is not set' "$KOUT/.config" || fail "expected QRTR blocker evidence changed"
if rg -q 'cfg80211' "$KOUT/Module.symvers"; then fail "unexpected cfg80211 Module.symvers entries appeared"; fi
ok "pinned kernel release, vmlinux, Module.symvers, config and missing cfg80211 exports"

[[ "$(sha256sum "$BASE" | cut -d' ' -f1)" == "4ca8cc64082d37b366cacbbcc98291de276d29a27ccd534e29484d1bf0156748" ]] || fail "Stage6 base boot.img changed"
python3 - "$ROOT" <<'PY'
import gzip, hashlib, runpy, sys
from pathlib import Path

root = Path(sys.argv[1])
stage = root / 'fx3_device_analysis/review-battery-20261204/slice-battery-stage6'
image = stage / 'boot.img'
helper = runpy.run_path(str(stage / 'pack-battery-stage6.py'))
parts = helper['image_parts'](image, '4ca8cc64082d37b366cacbbcc98291de276d29a27ccd534e29484d1bf0156748')
archive, footer = helper['split_footer'](parts['ramdisk'])
entries = list(helper['BASE']['edit_entries'](gzip.decompress(archive)))
names = [name for name, *_ in entries]
modules = [name for name in names if name.endswith(b'.ko')]
assert len(modules) == 125, f'expected 125 base modules, saw {len(modules)}'
assert not any(any(marker in name.lower() for marker in (b'wlan', b'qca', b'cnss')) for name in modules), 'base unexpectedly contains WLAN/CNSS module'
assert hashlib.sha256(parts['kernel']).hexdigest() == '94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53'
assert hashlib.sha256(parts['dtb']).hexdigest() == '8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae'
assert len(footer) == 140 and hashlib.sha256(footer).hexdigest() == '87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c'
print(f'ok: base CPIO has {len(modules)} modules and no WLAN/CNSS module')
print('ok: base kernel, DTB, and bootconfig/footer hashes match the pins')
PY

[[ ! -e "$OUT/boot.img" ]] || fail "unexpected candidate boot.img exists; blocker verifier is no longer applicable"
if find "$OUT/ko" -maxdepth 1 -type f -name '*.ko' -print -quit | grep -q .; then fail "unexpected staged .ko exists; blocker verifier is no longer applicable"; fi
grep -Fq 'qcacld_build_with_vendor_headers_rc=2' "$OUT/logs/qcacld-build-with-vendor-headers.log" || fail "qcacld failure log marker missing"
grep -Fq 'platform_build_with_vendor_headers_rc=2' "$OUT/logs/platform-build-with-vendor-headers.log" || fail "CNSS platform failure log marker missing"
grep -Fq 'too few arguments to function call' "$OUT/logs/qcacld-build-with-vendor-headers.log" || fail "qcacld API mismatch evidence missing"
grep -Fq "field designator 'bhie_offset'" "$OUT/logs/platform-build-with-vendor-headers.log" || fail "CNSS/MHI API mismatch evidence missing"
ok "build failure evidence retained; no .ko or candidate image was staged"

printf 'BLOCKER EVIDENCE VERIFIED (no candidate boot image was built)\n'
