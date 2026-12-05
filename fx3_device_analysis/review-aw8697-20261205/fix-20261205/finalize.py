#!/usr/bin/env python3
"""Assemble the top-level validation.json and SHA256SUMS for the AW8697 fix."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
FIX = ROOT / 'fx3_device_analysis/review-aw8697-20261205/fix-20261205'
KSRC = ROOT / '.kernel-sources/e5-src'
IMG = FIX / 'boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-aw8697-fix.img'
MODULES = ['haptic_feedback.ko', 'aw8697.ko']


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def main():
    modules = json.loads((FIX / 'validation/modules-validation.json').read_text())
    image = json.loads((FIX / 'validation/image-validation.json').read_text())
    failures = []
    if modules.get('pass') is not True:
        failures.append('module validation failed')
    if image.get('pass') is not True:
        failures.append('image validation failed')

    for name in MODULES:
        mod = modules['modules'][name]
        if sha(FIX / name) != mod['sha256']:
            failures.append(f'{name}: top-level copy differs from validated build')
    if sha(IMG) != image['candidate']['sha256']:
        failures.append('candidate image hash differs from image validation record')

    target_release = (KSRC / 'include/config/kernel.release').read_text().strip()
    symvers_sha = sha(KSRC / 'Module.symvers')
    patch = FIX / 'evidence/aw8697-shmem-aops.patch'
    build_log = FIX / 'logs/build.log'

    result = {
        'schema': 'aw8697-fix-final-validation-v1',
        'device_access': False,
        'result': 'PASS' if not failures else 'FAIL',
        'candidate': {
            'path': str(IMG),
            'sha256': image['candidate']['sha256'],
            'size_bytes': image['candidate']['size_bytes'],
            'max_size_bytes': image['candidate']['max_size_bytes'],
            'headroom_bytes': image['candidate']['headroom_bytes'],
            'boot_only': True,
            'flashed': False,
            'booted': False,
        },
        'base_image': image['base_image'],
        'module_set': {
            'load_order': image['module_set']['load_order'],
            'haptic_ko_excluded': image['module_set']['haptic_ko_excluded'],
            'modules': image['module_set']['modules'],
        },
        'target_kernel': modules['target_kernel'],
        'build': {
            'kernel_release': target_release,
            'module_symvers_path': str(KSRC / 'Module.symvers'),
            'module_symvers_sha256': symvers_sha,
            'build_log': str(build_log),
            'build_log_sha256': sha(build_log) if build_log.exists() else None,
            'command': 'make -C .kernel-sources/e5-src M=.../fix-20261205/src ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- modules',
            'extra_symbols_used': False,
        },
        'source_fix': {
            'patch': str(patch),
            'patch_sha256': sha(patch),
            'files': ['src/aw8697.c:aw8697_file_mmap', 'src/haptic_hv.c:aw_file_mmap'],
            'change': 'drop calc_vm_flag_bits(filp, MAP_SHARED); keep calc_vm_prot_bits(PROT_READ|PROT_WRITE, 0)',
            'reason': 'arm64 calc_vm_flag_bits -> arch_calc_vm_flag_bits -> shmem_file -> shmem_mapping -> &shmem_aops, which the running KSU kernel does not export',
            'scope': 'two expressions, no other functional change',
        },
        'module_validation': modules,
        'image_validation': image,
        'runtime_expectations': {
            'checklist': str(FIX / 'RUNTIME-CHECKLIST.md'),
            'load_order': ['haptic_feedback.ko', 'aw8697.ko'],
            'expected_device_node': '/dev/awinic_haptic',
            'expected_led_class': '/sys/class/leds/vibrator',
            'expected_device_id': '833 (0x341)',
            'expected_physical_vibration_ms': [200, 300],
            'hal_command': 'cmd vibrator_manager synced 250',
            'sysfs_command': ['echo 240 > /sys/class/leds/vibrator/duration', 'echo 1 > /sys/class/leds/vibrator/activate'],
        },
        'unverified': [
            'live insmod and module-layout acceptance',
            'I2C probe at 0x5a on i2c@a8c000 and GPIO/pinctrl binding',
            'presence of the requested RTP firmware files on the device',
            'physical vibration and absence of runtime regressions',
        ],
        'constraints_honored': {
            'device_access': False,
            'adb_fastboot': False,
            'flashing_or_partition_writes': False,
            'service_changes': False,
            'git_push': False,
            'candidates': 1,
            'old_deliverable_modified': False,
        },
        'failures': failures,
        'pass': len(failures) == 0,
    }
    (FIX / 'validation.json').write_text(json.dumps(result, indent=2) + '\n')

    # SHA256SUMS over the delivered files (not over itself).
    listed = [
        IMG,
        IMG.with_suffix('.img.sha256'),
        FIX / 'aw8697.ko',
        FIX / 'haptic_feedback.ko',
        FIX / 'REPORT.md',
        FIX / 'RUNTIME-CHECKLIST.md',
        FIX / 'validation.json',
        FIX / 'src-patched.tar.gz',
        FIX / 'build.sh',
        FIX / 'validate_modules.py',
        FIX / 'pack_aw8697_fix.py',
        FIX / 'finalize.py',
        patch,
        FIX / 'evidence/target-Module.symvers.txt',
        build_log,
        FIX / 'validation/modules-validation.json',
        FIX / 'validation/image-validation.json',
        FIX / 'validation/modinfo.txt',
        FIX / 'validation/modversions.txt',
        FIX / 'validation/undefined-symbols.txt',
    ]
    lines = []
    for path in listed:
        if not path.exists():
            failures.append(f'missing deliverable {path}')
            continue
        lines.append(f'{sha(path)}  {path.relative_to(FIX)}')
    (FIX / 'SHA256SUMS').write_text('\n'.join(lines) + '\n')

    print(json.dumps({
        'pass': result['pass'],
        'failures': failures,
        'candidate': result['candidate'],
        'result': result['result'],
    }, indent=2))
    return 0 if result['pass'] and not failures else 1


if __name__ == '__main__':
    sys.exit(main())
