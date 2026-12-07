#!/usr/bin/env python3
"""Pack and offline-validate boot-integrated-21-cam-disp.img (boot-20 + stripped 400-DBV msm_drm.ko)."""
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess

OUT = Path(__file__).resolve().parent
BRINGUP = OUT.parent
F = BRINGUP.parent
BASE = BRINGUP / 'boot20/boot-integrated-20-camphase1.img'
MSM_DRM = BRINGUP / 'display-fix/impl/out/msm_drm.ko'
IMAGE = OUT / 'boot-integrated-21-cam-disp.img'

BASE_SHA = '03ce6a3c3071535a3202a71a53864889d014cd6aa8cec01620cdf441b064966f'
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
CAP = 100_663_296
PAGE = 4096
TARGET_ENTRY = b'lib/modules/5.15/msm_drm.ko'

HELPER = runpy.run_path(str(F / 'review-integrated-20261206/impl-probefix3/pack-integrated-probefix3.py'))
boot_parts, split_footer, parse_cpio, cpio_record, need = (
    HELPER[k] for k in ('boot_parts', 'split_footer', 'parse_cpio', 'cpio_record', 'need')
)


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def pad(blob: bytes, alignment: int) -> bytes:
    return blob + bytes(-len(blob) % alignment)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = BASE.read_bytes()
    need(sha(baseline) == BASE_SHA, 'boot-20 baseline digest mismatch')
    base = boot_parts(baseline)
    need(sha(base['kernel']) == KERNEL_SHA, 'kernel digest mismatch')

    new_ko = MSM_DRM.read_bytes()
    gz_part, footer = split_footer(base['ramdisk'])
    entries = parse_cpio(gzip.decompress(gz_part))

    replaced = 0
    out_cpio = bytearray()
    for name, fields, data, record in entries:
        if name == TARGET_ENTRY:
            out_cpio.extend(cpio_record(fields, name, new_ko))
            replaced += 1
        else:
            out_cpio.extend(record)
    need(replaced == 1, f'expected 1 {TARGET_ENTRY!r}, got {replaced}')

    ramdisk = pad(subprocess.check_output(['gzip', '-9', '-n', '-c'], input=bytes(out_cpio)), 4) + footer
    header = bytearray(baseline[:PAGE])
    struct.pack_into('<I', header, 16, len(ramdisk))
    out_bytes = bytes(header) + pad(base['kernel'], PAGE) + pad(ramdisk, PAGE) + pad(base['dtb'], PAGE)

    # Readback verification
    final = boot_parts(out_bytes)
    f_gz, f_footer = split_footer(final['ramdisk'])
    f_entries = parse_cpio(gzip.decompress(f_gz))
    f_map = {n: d for n, _, d, _ in f_entries}
    b_map = {n: d for n, _, d, _ in entries}

    diff_keys = [k for k in set(f_map) | set(b_map) if f_map.get(k) != b_map.get(k)]
    gates = {
        'baseline_sha': sha(baseline) == BASE_SHA,
        'kernel_sha': sha(final['kernel']) == KERNEL_SHA,
        'dtb_identical': final['dtb'] == base['dtb'],
        'bootconfig_footer_identical': f_footer == footer,
        'only_msm_drm_changed': diff_keys == [TARGET_ENTRY],
        'msm_drm_readback_sha': sha(f_map[TARGET_ENTRY]) == sha(new_ko),
        'size_under_cap': len(out_bytes) <= CAP,
    }
    passed = all(gates.values())
    need(passed, f'gates failed: {gates}')

    IMAGE.write_bytes(out_bytes)
    validation = {
        'pass': passed,
        'gates': gates,
        'image': IMAGE.name,
        'size_bytes': len(out_bytes),
        'headroom_bytes': CAP - len(out_bytes),
        'saved_bytes_vs_boot20': len(baseline) - len(out_bytes),
        'sha256': sha(out_bytes),
        'msm_drm_sha256': sha(new_ko),
    }
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
    (OUT / 'SHA256SUMS').write_text(
        f"{sha(out_bytes)}  {IMAGE.name}\n"
        f"{sha((OUT / 'validation.json').read_bytes())}  validation.json\n"
        f"{sha(Path(__file__).read_bytes())}  pack-boot21.py\n"
    )
    print(json.dumps(validation, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
