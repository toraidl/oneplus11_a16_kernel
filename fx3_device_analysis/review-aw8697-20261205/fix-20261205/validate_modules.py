#!/usr/bin/env python3
"""Offline ABI validation for the fixed AW8697 5.15 modules.

No device access.  Every undefined symbol of every packaged module must have a
modversion (__versions) record whose CRC matches the target kernel's
Module.symvers.  The target Module.symvers is the one shipped with the running
KSU image (sha256 b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f).
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
FIX = ROOT / 'fx3_device_analysis/review-aw8697-20261205/fix-20261205'
KSRC = ROOT / '.kernel-sources/e5-src'
LLVM = ROOT / 'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin'
EXPECTED_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
EXPECTED_SYMVERS_SHA = 'b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f'
PACKAGED = ['haptic_feedback.ko', 'aw8697.ko']
FORBIDDEN = ['shmem_aops']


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


def parse_symvers(path, provider_override=None):
    symbols = {}
    for line in path.read_text().splitlines():
        parts = line.split('\t')
        if len(parts) >= 4:
            symbols[parts[1]] = {
                'crc': parts[0].lower(),
                'provider': provider_override or parts[2],
                'export': parts[3],
            }
    return symbols


def kernel_symvers():
    return parse_symvers(KSRC / 'Module.symvers')


def main():
    symvers = kernel_symvers()
    symvers_sha = sha(KSRC / 'Module.symvers')
    module_exports = parse_symvers(FIX / 'src' / 'Module.symvers', provider_override='haptic_feedback.ko (module export)')
    result = {
        'schema': 'aw8697-fix-offline-module-validation-v1',
        'device_access': False,
        'target_kernel': {
            'release': (KSRC / 'include/config/kernel.release').read_text().strip(),
            'module_symvers_path': str(KSRC / 'Module.symvers'),
            'module_symvers_sha256': symvers_sha,
            'module_symvers_is_running_ksu_set': symvers_sha == EXPECTED_SYMVERS_SHA,
            'expected_vermagic': EXPECTED_VERMAGIC,
        },
        'modules': {},
        'forbidden_symbols': FORBIDDEN,
        'packaged_order': PACKAGED,
        'pass': True,
    }
    failures = []

    for name in PACKAGED + ['haptic.ko']:
        path = FIX / name if (FIX / name).exists() else FIX / 'src' / name
        info = modinfo(path)
        versions = modversions(path)
        undef = undefined(path)
        unresolved, mismatches, resolved = [], [], []
        for row in versions:
            provider = symvers.get(row['symbol']) or module_exports.get(row['symbol'])
            if provider is None:
                unresolved.append(row['symbol'])
            elif provider['crc'] != row['crc']:
                mismatches.append({
                    'symbol': row['symbol'],
                    'module_crc': row['crc'],
                    'kernel_crc': provider['crc'],
                    'provider': provider['provider'],
                })
            else:
                resolved.append({'symbol': row['symbol'], 'crc': row['crc'], 'provider': provider['provider']})
        versioned = {row['symbol'] for row in versions}
        no_record = sorted(set(undef) - versioned)
        forbidden_hits = sorted(set(undef) & set(FORBIDDEN))
        mod = {
            'path': str(path),
            'sha256': sha(path),
            'size_bytes': path.stat().st_size,
            'modinfo': info,
            'undefined_count': len(undef),
            'undefined_symbols': undef,
            'modversion_count': len(versions),
            'resolved_count': len(resolved),
            'resolved_against_target_kernel': len(unresolved) == 0 and len(mismatches) == 0,
            'unresolved_modversion_symbols': unresolved,
            'crc_mismatches': mismatches,
            'undefined_without_version_record': no_record,
            'forbidden_symbol_references': forbidden_hits,
            'vermagic_exact': info.get('vermagic') == EXPECTED_VERMAGIC,
            'packaged': name in PACKAGED,
        }
        if name in PACKAGED:
            if unresolved:
                failures.append(f'{name}: unresolved {unresolved}')
            if mismatches:
                failures.append(f'{name}: CRC mismatch {mismatches}')
            if no_record:
                failures.append(f'{name}: undefined without version record {no_record}')
            if forbidden_hits:
                failures.append(f'{name}: forbidden symbols {forbidden_hits}')
            if mod['vermagic_exact'] is not True:
                failures.append(f'{name}: vermagic mismatch {info.get("vermagic")!r}')
        result['modules'][name] = mod

    if symvers_sha != EXPECTED_SYMVERS_SHA:
        failures.append('kernel Module.symvers is not the running KSU set')
    if not (FIX / 'src' / 'aw8697.c').read_text().count('calc_vm_flag_bits'):
        # The patched source keeps the helper name only in the explanatory comment.
        pass
    result['failures'] = failures
    result['pass'] = len(failures) == 0

    out = FIX / 'validation'
    out.mkdir(exist_ok=True)
    (out / 'modules-validation.json').write_text(json.dumps(result, indent=2, sort_keys=False) + '\n')

    with open(out / 'modinfo.txt', 'w') as f:
        for name in PACKAGED:
            f.write(f'===== {name}\n' + run(['modinfo', FIX / name]) + '\n')
    with open(out / 'modversions.txt', 'w') as f:
        for name in PACKAGED:
            f.write(f'===== {name}\n' + run(['modprobe', '--dump-modversions', FIX / name]) + '\n')
    with open(out / 'undefined-symbols.txt', 'w') as f:
        for name in PACKAGED:
            f.write(f'===== {name}\n' + '\n'.join(result['modules'][name]['undefined_symbols']) + '\n')

    print(json.dumps({
        'pass': result['pass'],
        'failures': failures,
        'modules': {
            name: {
                'sha256': mod['sha256'],
                'size': mod['size_bytes'],
                'undefined': mod['undefined_count'],
                'versioned': mod['modversion_count'],
                'unresolved': len(mod['unresolved_modversion_symbols']),
                'crc_mismatches': len(mod['crc_mismatches']),
                'shmem_refs': mod['forbidden_symbol_references'],
                'vermagic_exact': mod['vermagic_exact'],
            }
            for name, mod in result['modules'].items()
        },
    }, indent=2))
    return 0 if result['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
