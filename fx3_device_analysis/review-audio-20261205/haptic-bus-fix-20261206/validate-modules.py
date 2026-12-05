#!/usr/bin/env python3
"""Offline ABI validation for the two packaged AW8697 modules."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
OUT = ROOT / 'fx3_device_analysis/review-audio-20261205/haptic-bus-fix-20261206'
KSRC = ROOT / '.kernel-sources/e5-src'
LLVM = ROOT / 'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin'
EXPECTED_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
EXPECTED_SYMVERS_SHA = 'b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f'
MODULES = ['haptic_feedback.ko', 'aw8697.ko']


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def run(cmd):
    p = subprocess.run([str(c) for c in cmd], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        raise RuntimeError(f'{cmd}: {p.stderr or p.stdout}')
    return p.stdout


def modinfo(path):
    info, aliases = {}, []
    for line in run(['modinfo', path]).splitlines():
        if ':' not in line:
            continue
        key, value = [x.strip() for x in line.split(':', 1)]
        if key == 'alias':
            aliases.append(value)
        else:
            info[key] = value
    info['aliases'] = aliases
    return info


def modversions(path):
    rows = []
    for line in run(['modprobe', '--dump-modversions', path]).splitlines():
        parts = line.split()
        if len(parts) >= 2:
            rows.append({'crc': parts[0].lower(), 'symbol': parts[1]})
    return rows


def undefined(path):
    names = []
    for line in run([LLVM / 'llvm-nm', '--undefined-only', path]).splitlines():
        parts = line.split()
        if parts:
            names.append(parts[-1])
    return sorted(set(names))


def main():
    symvers = {}
    for line in (KSRC / 'Module.symvers').read_text().splitlines():
        parts = line.split('\t')
        if len(parts) >= 4:
            symvers[parts[1]] = {'crc': parts[0].lower(), 'provider': parts[2], 'export': parts[3]}
    symvers_sha = sha(KSRC / 'Module.symvers')
    failures = []
    result = {
        'schema': 'aw8697-hapticbus-module-validation-v1',
        'device_access': False,
        'target_kernel': {
            'release': (KSRC / 'include/config/kernel.release').read_text().strip(),
            'module_symvers_path': str(KSRC / 'Module.symvers'),
            'module_symvers_sha256': symvers_sha,
            'module_symvers_is_running_ksu_set': symvers_sha == EXPECTED_SYMVERS_SHA,
            'expected_vermagic': EXPECTED_VERMAGIC,
        },
        'modules': {},
        'pass': True,
    }
    for name in MODULES:
        path = OUT / name
        info = modinfo(path)
        versions = modversions(path)
        undef = undefined(path)
        unresolved, mismatches = [], []
        for row in versions:
            provider = symvers.get(row['symbol'])
            if provider is None:
                unresolved.append(row['symbol'])
            elif provider['crc'] != row['crc']:
                mismatches.append({'symbol': row['symbol'], 'module_crc': row['crc'], 'kernel_crc': provider['crc']})
        versioned = {row['symbol'] for row in versions}
        no_record = sorted(set(undef) - versioned)
        shmem = sorted(set(undef) & {'shmem_aops'})
        mod = {
            'path': str(path), 'sha256': sha(path), 'size_bytes': path.stat().st_size,
            'modinfo': info, 'undefined_count': len(undef), 'undefined_symbols': undef,
            'modversion_count': len(versions), 'resolved_count': len(versions) - len(unresolved) - len(mismatches),
            'unresolved_modversion_symbols': unresolved, 'crc_mismatches': mismatches,
            'undefined_without_version_record': no_record, 'forbidden_symbol_references': shmem,
            'vermagic_exact': info.get('vermagic') == EXPECTED_VERMAGIC,
        }
        if unresolved:
            failures.append(f'{name}: unresolved {unresolved}')
        if mismatches:
            failures.append(f'{name}: CRC mismatch {mismatches}')
        if no_record:
            failures.append(f'{name}: undefined without version record {no_record}')
        if shmem:
            failures.append(f'{name}: shmem_aops reference')
        if mod['vermagic_exact'] is not True:
            failures.append(f'{name}: vermagic mismatch')
        result['modules'][name] = mod
    if symvers_sha != EXPECTED_SYMVERS_SHA:
        failures.append('kernel Module.symvers is not the running KSU set')
    result['failures'] = failures
    result['pass'] = len(failures) == 0
    (OUT / 'module-validation.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({
        'pass': result['pass'], 'failures': failures,
        'modules': {n: {
            'sha256': m['sha256'], 'size': m['size_bytes'], 'undefined': m['undefined_count'],
            'versioned': m['modversion_count'], 'unresolved': len(m['unresolved_modversion_symbols']),
            'crc_mismatches': len(m['crc_mismatches']), 'shmem': m['forbidden_symbol_references'],
            'vermagic_exact': m['vermagic_exact'],
        } for n, m in result['modules'].items()},
    }, indent=2))
    return 0 if result['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
