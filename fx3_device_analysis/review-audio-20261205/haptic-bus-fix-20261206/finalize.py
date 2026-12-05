#!/usr/bin/env python3
"""Assemble the final validation.json and SHA256SUMS for the combined candidate."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
OUT = ROOT / 'fx3_device_analysis/review-audio-20261205/haptic-bus-fix-20261206'
IMG = OUT / 'boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-hapticbus.img'
AUDIO_IMG = ROOT / 'fx3_device_analysis/review-audio-20261205/tfa-fix-20261205/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-fw.img'
DTB = OUT / 'work/hapticbus-raw.dtb'
MODULES = ['haptic_feedback.ko', 'aw8697.ko']


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def main():
    dtb_v = json.loads((OUT / 'dtb-validation.json').read_text())
    mod_v = json.loads((OUT / 'module-validation.json').read_text())
    img_v = json.loads((OUT / 'image-validation.json').read_text())
    failures = []
    if dtb_v.get('result') != 'PASS':
        failures.append('DTB validation failed')
    if mod_v.get('pass') is not True:
        failures.append('module validation failed')
    if img_v.get('pass') is not True:
        failures.append('image validation failed')
    if sha(IMG) != img_v['candidate']['sha256']:
        failures.append('image hash differs from image validation')
    if sha(DTB) != dtb_v['artifacts']['patched_dtb']['sha256']:
        failures.append('DTB hash differs from DTB validation')
    for name in MODULES:
        if sha(OUT / name) != mod_v['modules'][name]['sha256']:
            failures.append(f'{name} differs from module validation')
    if sha(AUDIO_IMG) != '694e954164bcbef32529470646e50b410693167898c5c6ce9c507a713b7a4d2d':
        failures.append('audio base image hash mismatch')

    result = {
        'schema': 'aw8697-hapticbus-final-validation-v1',
        'device_access': False,
        'result': 'PASS' if not failures else 'FAIL',
        'candidate': {
            'path': str(IMG),
            'sha256': img_v['candidate']['sha256'],
            'size_bytes': img_v['candidate']['size_bytes'],
            'max_size_bytes': img_v['candidate']['max_size_bytes'],
            'headroom_bytes': img_v['candidate']['headroom_bytes'],
            'boot_only': True,
            'flashed': False,
            'booted': False,
        },
        'lineage': {
            'mandatory_kgsl_base': '31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2',
            'audio_candidate_sha256': '694e954164bcbef32529470646e50b410693167898c5c6ce9c507a713b7a4d2d',
            'audio_candidate_path': str(AUDIO_IMG),
            'audio_candidate_dtb_sha256': '711e4c2aa3a3de8d9ece60ae0740a384f3b2185e3e9eff1af0521375a360189e',
            'combined_dtb_sha256': dtb_v['artifacts']['patched_dtb']['sha256'],
            'combined_dtb_effective_sha256': dtb_v['artifacts']['hapticbus_effective_dtb']['sha256'],
            'change': 'remove dmas + dma-names from /soc/i2c@a8c000 in the audio DTB; add the validated AW8697 modules',
        },
        'base_image': img_v['base_image'],
        'root_cause': {
            'symptom': 'a8c000.i2c stays in devices_deferred: supplier a00000.qcom,gpi-dma not ready; no i2c adapter/client for the haptic bus',
            'dt_properties': {
                'node': '/soc/i2c@a8c000',
                'dmas': dtb_v['removed_properties']['dmas'],
                'dma_names': dtb_v['removed_properties']['dma_names'],
                'supplier': dtb_v['removed_properties']['dma_supplier_phandle'],
                'config_qcom_gpi_dma': 'unset in the target kernel',
            },
            'why': 'the GENI i2c driver waits for its DMA supplier; with CONFIG_QCOM_GPI_DMA unset the supplier cannot probe, so the bus and the 0x5a client never appear',
            'same_class_as': 'amp-bus i2c@884000 fix already present in the base',
        },
        'dtb_validation': dtb_v,
        'module_validation': mod_v,
        'image_validation': img_v,
        'preserved_components': {
            'kernel_image_sha256': '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5',
            'msm_kgsl_sha256': 'a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b',
            'tfa98xx_v6_dlkm_sha256': '284c4b44831f04fb503818237649774b4903a90a411b2ab2f637e0ee585b8739',
            'tfa98xx_cnt_sha256': '3fef1668c1c2e4f8b4b7068379c4395a64a4c43c5360ef2ba884dc66d9abc349',
            'bootconfig_firmware_path': '/vendor/firmware,/vendor/firmware_mnt/image,/odm/firmware',
        },
        'module_set': {
            'load_order': ['haptic_feedback.ko', 'aw8697.ko'],
            'haptic_ko_excluded': True,
            'modules': img_v['module_set']['modules'],
        },
        'runtime_gate': {
            'checklist': str(OUT / 'RUNTIME-CHECKLIST.md'),
            'conditions': [
                'a8c000.i2c is not present in /sys/kernel/debug/devices_deferred',
                'an i2c adapter exists for /soc/i2c@a8c000',
                'the 0x5a client probes with driver aw8697 and no Unknown symbol',
                '/dev/awinic_haptic exists',
                '/sys/class/leds/vibrator exists with device_id 833',
                'a physical 200-300 ms vibration is observed via cmd vibrator_manager synced 250 or duration=240 + activate=1',
                'amp-bus audio state and camera service remain unchanged',
            ],
            'camera_service_untouched': True,
        },
        'unverified': [
            'a8c000.i2c adapter probe without the DMA supplier',
            'aw8697 i2c client bind at 0x5a, GPIO/IRQ and firmware load',
            'physical vibration and 200-300 ms timing',
            'absence of runtime regressions in touch, KSU, audio, camera, display',
        ],
        'constraints_honored': {
            'device_access': False,
            'adb_fastboot': False,
            'flashing_or_partition_writes': False,
            'service_changes': False,
            'camera_service_touched': False,
            'git_push': False,
            'candidates': 1,
        },
        'failures': failures,
        'pass': len(failures) == 0,
    }
    (OUT / 'validation.json').write_text(json.dumps(result, indent=2) + '\n')

    listed = [
        IMG,
        IMG.with_suffix('.img.sha256'),
        OUT / 'aw8697.ko',
        OUT / 'haptic_feedback.ko',
        OUT / 'REPORT.md',
        OUT / 'RUNTIME-CHECKLIST.md',
        OUT / 'validation.json',
        OUT / 'dtb-validation.json',
        OUT / 'module-validation.json',
        OUT / 'image-validation.json',
        OUT / 'build-hapticbus-dtb.py',
        OUT / 'pack-hapticbus.py',
        OUT / 'validate-modules.py',
        OUT / 'finalize.py',
        OUT / 'work/hapticbus-raw.dtb',
        OUT / 'work/hapticbus-raw.dts',
        OUT / 'work/hapticbus-roundtrip.dts',
        OUT / 'work/hapticbus-effective.dtb',
        OUT / 'work/hapticbus-effective.dts',
        OUT / 'work/hapticbus-dtb.diff',
        OUT / 'work/hapticbus-effective.diff',
        OUT / 'work/audio-base.dts',
        OUT / 'work/audio-effective.dts',
    ]
    lines = []
    for path in listed:
        if not path.exists():
            failures.append(f'missing deliverable {path}')
            continue
        lines.append(f'{sha(path)}  {path.relative_to(OUT)}')
    for log in sorted((OUT / 'logs').glob('*.log')) + sorted((OUT / 'work').glob('*.log')):
        lines.append(f'{sha(log)}  {log.relative_to(OUT)}')
    (OUT / 'SHA256SUMS').write_text('\n'.join(lines) + '\n')

    print(json.dumps({
        'pass': result['pass'], 'failures': failures, 'result': result['result'],
        'candidate': result['candidate'],
    }, indent=2))
    return 0 if result['pass'] and not failures else 1


if __name__ == '__main__':
    sys.exit(main())
