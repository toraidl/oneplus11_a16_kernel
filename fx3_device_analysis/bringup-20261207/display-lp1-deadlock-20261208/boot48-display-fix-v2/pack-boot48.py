#!/usr/bin/env python3
"""Validate a DRM module and replace only msm_drm.ko in the boot-41 image.

Boot-46 preserves the boot-41/boot-45 DMS path for the FHD+ S6E3HC3
60/120 Hz pair, guards switch commands with TX_COMPLETE and DSI idle checks,
and retains the boot-43 resolution-switch settle guard.
"""

import argparse
import gzip
import json
from pathlib import Path
import runpy
import struct
import subprocess


HERE = Path(__file__).resolve().parent
BRINGUP = HERE.parents[1]
ANALYSIS = BRINGUP.parent
BASE = Path('/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-audio-20261208/boot47-voice-hostless/boot-integrated-47-voice-hostless.img')
BASE_SHA = '7be6bd76cff140ec40ed72905a80a644a52855c175c9cbf14f58a79e96963e9e'
BASE_MODULE_SHA = 'a58b5da0c46b1f658c63b0e097ffe434c12e4240a1aa7c38412a671fe7a83b1e'
IMAGE_NAME = 'boot-integrated-48-display-fix.img'
MODULE_PATH = b'lib/modules/5.15/msm_drm.ko'
GUARD_LOG = b'FX3 S6E3HC3 resolution switch to '
SEAMLESS_LOG = b'FX3 S6E3HC3 seamless switch '
FALLBACK_LOG = b'precheck failed; request full disable/enable recovery'
FULL_MODESET_LOG = b'FX3 S6E3HC3 full modeset for '
PAGE = 4096
CAPACITY = 100_663_296


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate-dir', type=Path, default=HERE)
    parser.add_argument('--image', default=IMAGE_NAME)
    args = parser.parse_args()
    image_path = args.candidate_dir / args.image
    layout = runpy.run_path(str(
        ANALYSIS / 'review-integrated-20261206/impl-probefix2/pack-integrated-probefix2.py'
    ))
    abi = runpy.run_path(str(BRINGUP / 'boot38-brightness/verify-module.py'))
    need, sha = layout['need'], abi['sha']
    boot_parts, split_footer = layout['boot_parts'], layout['split_footer']
    parse_cpio, cpio_record = layout['parse_cpio'], layout['cpio_record']

    baseline = BASE.read_bytes()
    need(sha(baseline) == BASE_SHA, 'boot-41 image digest mismatch')
    base = boot_parts(baseline)
    old_gz, footer = split_footer(base['ramdisk'])
    old_entries = parse_cpio(gzip.decompress(old_gz))
    targets = [data for name, _, data, _ in old_entries if name == MODULE_PATH]
    need(len(targets) == 1 and sha(targets[0]) == BASE_MODULE_SHA,
         'boot-41 module identity mismatch')

    candidate = (args.candidate_dir / 'msm_drm.ko').read_bytes()
    previous, current = abi['elf'](targets[0]), abi['elf'](candidate)
    available = abi['read_symvers'](abi['EXPORTS'])
    unresolved = sorted(current['undefined'] - available.keys())
    crc_mismatches = sorted(
        symbol for symbol, crc in current['versions'].items()
        if crc not in available.get(symbol, ())
    )
    gates = {
        'name': current['modinfo'].get('name') == 'msm_drm',
        'vermagic': current['modinfo'].get('vermagic') == abi['EXPECTED_VERMAGIC'],
        'depends': current['modinfo'].get('depends') == abi['EXPECTED_DEPENDS'],
        'exports': current['export_names'] == previous['export_names'],
        'export_crcs': current['export_crcs'] == previous['export_crcs'],
        'imports': current['undefined'] == previous['undefined'],
        'import_crcs': current['versions'] == previous['versions'],
        'zero_unresolved': not unresolved,
        'zero_crc_mismatches': not crc_mismatches,
        'cfi': '__cfi_check' in current['defined'],
        'stripped': not current['debug_sections'],
    }
    gates['resolution_guard'] = GUARD_LOG in candidate and GUARD_LOG in targets[0]
    gates['seamless_check_and_pair_results'] = SEAMLESS_LOG in candidate and b'TX_COMPLETE rc=%d DSI_IDLE rc=%d' in candidate
    gates['failed_check_full_fallback'] = FALLBACK_LOG in candidate
    gates['no_full_modeset_route'] = FULL_MODESET_LOG not in candidate
    gates['preserves_base_module_markers'] = FULL_MODESET_LOG not in targets[0]
    gates['seamless_base_confirmed'] = sha(targets[0]) == BASE_MODULE_SHA
    gates['module_differs_from_base'] = sha(candidate) != sha(targets[0])
    need(all(gates.values()), f'ABI validation failed: {gates}')

    new_cpio = b''.join(
        cpio_record(fields, name, candidate) if name == MODULE_PATH else record
        for name, fields, _, record in old_entries
    )
    new_gz = subprocess.run(
        ['gzip', '-9', '-n', '-c'], input=new_cpio, check=True, stdout=subprocess.PIPE
    ).stdout
    header = bytearray(baseline[:PAGE])
    ramdisk = new_gz + footer
    struct.pack_into('<I', header, 16, len(ramdisk))
    other_parts = ('kernel', 'second', 'recovery_dtbo', 'dtb')
    segments = (base['kernel'], ramdisk, *(base[name] for name in other_parts[1:]))
    packed = bytes(header) + b''.join(part + bytes(-len(part) % PAGE) for part in segments)

    final = boot_parts(packed)
    need(len(packed) <= CAPACITY, 'boot image exceeds partition capacity')
    need(all(final[name] == base[name] for name in other_parts), 'boot section changed')
    read_gz, read_footer = split_footer(final['ramdisk'])
    need(read_footer == footer, 'bootconfig changed')
    read_entries = parse_cpio(gzip.decompress(read_gz))
    need([entry[0] for entry in read_entries] == [entry[0] for entry in old_entries],
         'cpio entry order changed')
    changed = [
        before[0] for before, after in zip(old_entries, read_entries)
        if before[3] != after[3]
    ]
    need(changed == [MODULE_PATH], 'cpio changed outside msm_drm.ko')
    need([entry[2] for entry in read_entries if entry[0] == MODULE_PATH] == [candidate],
         'packaged module differs from candidate')

    image_path.write_bytes(packed)
    digest = sha(packed)
    need(sha(image_path.read_bytes()) == digest, 'image readback digest mismatch')
    report = {
        'pass': True,
        'base_sha256': BASE_SHA,
        'image': image_path.name,
        'image_sha256': digest,
        'image_bytes': len(packed),
        'pages_4k': len(packed) // PAGE,
        'partition_headroom_bytes': CAPACITY - len(packed),
        'module_sha256': sha(candidate),
        'vermagic': current['modinfo']['vermagic'],
        'unresolved': unresolved,
        'crc_mismatches': crc_mismatches,
        'module_gates': gates,
        'changed_ramdisk_entries': [name.decode() for name in changed],
    }
    result = json.dumps(report, indent=2) + '\n'
    (args.candidate_dir / 'validation.json').write_text(result)
    print(result, end='')


if __name__ == '__main__':
    main()
