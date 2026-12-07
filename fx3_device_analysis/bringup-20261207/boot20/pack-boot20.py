#!/usr/bin/env python3
"""Pack and offline-validate boot-integrated-20-camphase1.img (DT-only Camera Phase 1)."""
import hashlib
import json
from pathlib import Path
import runpy
import struct

OUT = Path(__file__).resolve().parent
BRINGUP = OUT.parent
F = BRINGUP.parent
BASE = BRINGUP / 'boot19/boot-integrated-19-bringup.img'
DTB_NEW = BRINGUP / 'camera-impl/out/phase1-packable.dtb'
DTB_DRY = BRINGUP / 'camera-impl/out/phase1-dry-run.dtb'
IMAGE = OUT / 'boot-integrated-20-camphase1.img'

BASE_SHA = '35115e58ca8ca2db98196da2702b7738d759c462d0946ad9e4f10dc566e733d6'
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
CAP = 100_663_296
PAGE = 4096

HELPER = runpy.run_path(str(F / 'review-integrated-20261206/impl-probefix3/pack-integrated-probefix3.py'))
boot_parts = HELPER['boot_parts']
need = HELPER['need']


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def pad(blob: bytes, alignment: int) -> bytes:
    return blob + bytes(-len(blob) % alignment)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = BASE.read_bytes()
    need(len(baseline) == 99_954_688 and sha(baseline) == BASE_SHA, 'boot-19d baseline digest/size')
    base = boot_parts(baseline)
    need(sha(base['kernel']) == KERNEL_SHA, 'baseline kernel digest')
    need(not (base['second'] or base['recovery_dtbo']), 'unexpected boot sections')

    dtb = DTB_NEW.read_bytes()
    dtb_dry = DTB_DRY.read_bytes()
    need(sha(dtb) == sha(dtb_dry), 'packable DTB must match dry-run DTB byte-for-byte')

    header = bytearray(baseline[:PAGE])
    struct.pack_into('<I', header, 1648, len(dtb))
    out_bytes = bytes(header) + pad(base['kernel'], PAGE) + pad(base['ramdisk'], PAGE) + pad(dtb, PAGE)

    # Full readback verification
    final = boot_parts(out_bytes)
    gates = {
        'baseline_sha': sha(baseline) == BASE_SHA,
        'dtb_matches_dry_run': sha(dtb) == sha(dtb_dry),
        'kernel_sha': sha(final['kernel']) == KERNEL_SHA,
        'ramdisk_and_bootconfig_identical': final['ramdisk'] == base['ramdisk'],
        'dtb_readback_identical': final['dtb'] == dtb,
        'no_second_or_recovery_dtbo': not (final['second'] or final['recovery_dtbo']),
        'size_under_cap': len(out_bytes) <= CAP,
    }
    passed = all(gates.values())
    need(passed, f'validation gates failed: {gates}')

    IMAGE.write_bytes(out_bytes)
    validation = {
        'pass': passed,
        'gates': gates,
        'image': IMAGE.name,
        'size_bytes': len(out_bytes),
        'headroom_bytes': CAP - len(out_bytes),
        'sha256': sha(out_bytes),
        'baseline_sha256': BASE_SHA,
        'kernel_sha256': sha(final['kernel']),
        'ramdisk_sha256': sha(final['ramdisk']),
        'dtb_before_bytes': len(base['dtb']),
        'dtb_after_bytes': len(final['dtb']),
        'dtb_after_sha256': sha(final['dtb']),
    }
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
    (OUT / 'SHA256SUMS').write_text(
        f"{sha(out_bytes)}  {IMAGE.name}\n"
        f"{sha((OUT / 'validation.json').read_bytes())}  validation.json\n"
        f"{sha(Path(__file__).read_bytes())}  pack-boot20.py\n"
    )
    print(json.dumps(validation, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
