#!/usr/bin/env python3
"""Pack and offline-validate boot-integrated-24-fp-ion-v2.img (boot-23r2 + FP ION qcom_dma_heap_probe.ko & qseecom.ko, keeping proven qcom_dma_heaps.ko untouched)."""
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
BASE = BRINGUP / 'boot23/boot-integrated-23-contsplash.img'
FP_ART = BRINGUP / 'fp-ion-fix/artifacts'
IMAGE = OUT / 'boot-integrated-24-fp-ion-v2.img'

BASE_SHA = '0228423886cb16848b12fcd085cc4bd566923e1a4b0fc41172b4ce1426b44c26'
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
HEAPS_SHA = '907681326e55e0d7065830e2f5736a47c827155e456d18c94f827469323c0d4e'
CAP = 100_663_296
PAGE = 4096
REPLACEMENTS = {
    b'lib/modules/5.15/qcom_dma_heap_probe.ko': FP_ART / 'qcom_dma_heap_probe.ko',
    b'lib/modules/5.15/qseecom.ko': FP_ART / 'qseecom.ko',
}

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
    need(sha(baseline) == BASE_SHA, 'boot-23r2 baseline digest mismatch')
    base = boot_parts(baseline)
    need(sha(base['kernel']) == KERNEL_SHA, 'kernel digest mismatch')

    new_blobs = {k: p.read_bytes() for k, p in REPLACEMENTS.items()}
    gz_part, footer = split_footer(base['ramdisk'])
    entries = parse_cpio(gzip.decompress(gz_part))

    replaced = set()
    out_cpio = bytearray()
    for name, fields, data, record in entries:
        if name in new_blobs:
            out_cpio.extend(cpio_record(fields, name, new_blobs[name]))
            replaced.add(name)
        else:
            out_cpio.extend(record)
    need(replaced == set(new_blobs), f'expected {set(new_blobs)}, replaced {replaced}')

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

    diff_keys = sorted(k for k in set(f_map) | set(b_map) if f_map.get(k) != b_map.get(k))
    gates = {
        'baseline_sha': sha(baseline) == BASE_SHA,
        'kernel_sha': sha(final['kernel']) == KERNEL_SHA,
        'dtb_identical': final['dtb'] == base['dtb'],
        'bootconfig_footer_identical': f_footer == footer,
        'qcom_dma_heaps_untouched': sha(f_map[b'lib/modules/5.15/qcom_dma_heaps.ko']) == HEAPS_SHA,
        'only_fp_ion_v2_modules_changed': diff_keys == sorted(new_blobs),
        'qcom_dma_heap_probe_readback_sha': sha(f_map[b'lib/modules/5.15/qcom_dma_heap_probe.ko']) == sha(new_blobs[b'lib/modules/5.15/qcom_dma_heap_probe.ko']),
        'qseecom_readback_sha': sha(f_map[b'lib/modules/5.15/qseecom.ko']) == sha(new_blobs[b'lib/modules/5.15/qseecom.ko']),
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
        'sha256': sha(out_bytes),
        'qcom_dma_heap_probe_sha256': sha(new_blobs[b'lib/modules/5.15/qcom_dma_heap_probe.ko']),
        'qseecom_sha256': sha(new_blobs[b'lib/modules/5.15/qseecom.ko']),
        'qcom_dma_heaps_preserved_sha256': HEAPS_SHA,
    }
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
    (OUT / 'SHA256SUMS').write_text(
        f"{sha(out_bytes)}  {IMAGE.name}\n"
        f"{sha((OUT / 'validation.json').read_bytes())}  validation.json\n"
        f"{sha(Path(__file__).read_bytes())}  pack-boot24.py\n"
    )
    print(json.dumps(validation, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
