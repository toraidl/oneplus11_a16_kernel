#!/usr/bin/env python3
import hashlib
import json
import subprocess
from pathlib import Path

OUT = Path('/home/bruce/kernel_build/fx3_device_analysis/apid31-quiesce-implementation-20261129')
KERNEL_SYMVERS = OUT / 'kernel/Module.symvers'
PEER_SYMVERS = Path('/home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129/source/kernel/peer-Module.symvers')
PATCHED_KO = OUT / 'modules/qpnp-smb5/qpnp-smb5-main.ko'
DIST_KO = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/qpnp-smb5-main.ko')
TARGET_VERMAGIC_PREFIX = '5.15.197-o-g5f6c469e916c-dirty'
TARGET_MODULE_LAYOUT = 0x0222dd63


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_info(path):
    path = Path(path)
    return {
        'path': str(path),
        'sha256': sha256(path),
        'size': path.stat().st_size,
    }


def parse_symvers(path):
    result = {}
    conflicts = []
    for line_no, line in enumerate(path.read_text(errors='replace').splitlines(), 1):
        fields = line.split('\t')
        if len(fields) < 3 or not fields[0].startswith('0x'):
            continue
        crc = int(fields[0], 16)
        name = fields[1]
        owner = fields[2]
        if name in result and result[name]['crc'] != crc:
            conflicts.append({'symbol': name, 'line': line_no})
        result[name] = {'crc': crc, 'owner': owner, 'line': line_no}
    return result, conflicts


def run_text(argv):
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    return {
        'argv': argv,
        'rc': proc.returncode,
        'stdout': proc.stdout,
        'stderr': proc.stderr,
    }


def modinfo(path):
    proc = run_text(['modinfo', str(path)])
    if proc['rc'] != 0:
        raise RuntimeError(f"modinfo failed for {path}: {proc['stderr']}")
    fields = {}
    parms = []
    for line in proc['stdout'].splitlines():
        if ':' not in line:
            continue
        key, value = line.split(':', 1)
        value = value.strip()
        if key == 'parm':
            parms.append(value)
        else:
            fields[key] = value
    return {'fields': fields, 'parms': parms, 'raw': proc['stdout']}


def modversions(path):
    proc = run_text(['modprobe', '--show-modversions', str(path)])
    if proc['rc'] != 0:
        raise RuntimeError(f"modprobe --show-modversions failed for {path}: {proc['stderr']}")
    rows = []
    duplicates = []
    seen = {}
    for line in proc['stdout'].splitlines():
        fields = line.split()
        if len(fields) < 2 or not fields[0].startswith('0x'):
            continue
        crc = int(fields[0], 16)
        symbol = fields[1]
        rows.append({'symbol': symbol, 'crc': crc})
        if symbol in seen and seen[symbol] != crc:
            duplicates.append({'symbol': symbol, 'first_crc': seen[symbol], 'later_crc': crc})
        seen[symbol] = crc
    return rows, duplicates


kernel, kernel_conflicts = parse_symvers(KERNEL_SYMVERS)
peer, peer_conflicts = parse_symvers(PEER_SYMVERS)


def audit_module(path):
    imports, duplicate_imports = modversions(path)
    info = modinfo(path)
    rows = []
    mismatches = []
    untracked = []
    kernel_count = peer_count = 0
    for item in imports:
        symbol = item['symbol']
        module_crc = item['crc']
        if symbol in kernel:
            source = 'kernel'
            target_crc = kernel[symbol]['crc']
            target_owner = kernel[symbol]['owner']
            kernel_count += 1
        elif symbol in peer:
            source = 'peer'
            target_crc = peer[symbol]['crc']
            target_owner = peer[symbol]['owner']
            peer_count += 1
        else:
            source = 'untracked'
            target_crc = None
            target_owner = None
        row = {
            'symbol': symbol,
            'module_crc': f'0x{module_crc:08x}',
            'source': source,
        }
        if target_crc is None:
            untracked.append(row)
        else:
            row['target_crc'] = f'0x{target_crc:08x}'
            row['target_owner'] = target_owner
            if module_crc != target_crc:
                mismatches.append(row)
        rows.append(row)
    layout = next((x for x in imports if x['symbol'] == 'module_layout'), None)
    vermagic = info['fields'].get('vermagic', '')
    return {
        'file': file_info(path),
        'modinfo_fields': info['fields'],
        'module_parameters': info['parms'],
        'vermagic': vermagic,
        'vermagic_target_prefix': TARGET_VERMAGIC_PREFIX,
        'vermagic_matches_target_prefix': vermagic.startswith(TARGET_VERMAGIC_PREFIX + ' ') or vermagic == TARGET_VERMAGIC_PREFIX,
        'total_imports': len(imports),
        'kernel_imports_checked': kernel_count,
        'peer_imports_checked': peer_count,
        'untracked_imports': untracked,
        'crc_mismatches': mismatches,
        'all_import_crcs_match': not mismatches and not untracked,
        'module_layout_import_crc': None if layout is None else f"0x{layout['crc']:08x}",
        'module_layout_matches_target': layout is not None and layout['crc'] == TARGET_MODULE_LAYOUT,
        'duplicate_import_symbols': duplicate_imports,
        'imports': rows,
    }


patched = audit_module(PATCHED_KO)
dist = audit_module(DIST_KO)


def import_map(audit):
    return {row['symbol']: row['module_crc'] for row in audit['imports']}

pm = import_map(patched)
dm = import_map(dist)
common = sorted(set(pm) & set(dm))
only_patched = sorted(set(pm) - set(dm))
only_dist = sorted(set(dm) - set(pm))
crc_diff = [
    {'symbol': sym, 'patched_crc': pm[sym], 'dist_crc': dm[sym]}
    for sym in common if pm[sym] != dm[sym]
]

kernel_layout = kernel.get('module_layout')
report = {
    'audit_created_utc': subprocess.run(['date', '-u', '+%Y-%m-%dT%H:%M:%SZ'], capture_output=True, text=True, check=True).stdout.strip(),
    'target': {
        'kernel_symvers': file_info(KERNEL_SYMVERS),
        'peer_symvers': file_info(PEER_SYMVERS),
        'module_layout_crc': None if kernel_layout is None else f"0x{kernel_layout['crc']:08x}",
        'module_layout_expected': f'0x{TARGET_MODULE_LAYOUT:08x}',
        'vermagic_prefix_expected': TARGET_VERMAGIC_PREFIX,
        'kernel_symvers_symbol_count': len(kernel),
        'peer_symvers_symbol_count': len(peer),
        'kernel_symvers_conflicts': kernel_conflicts,
        'peer_symvers_conflicts': peer_conflicts,
    },
    'patched_module': patched,
    'dist_module': dist,
    'patched_vs_dist_imports': {
        'common_import_count': len(common),
        'same_crc_count': len(common) - len(crc_diff),
        'crc_difference_count': len(crc_diff),
        'crc_differences': crc_diff,
        'only_in_patched_count': len(only_patched),
        'only_in_patched': only_patched,
        'only_in_dist_count': len(only_dist),
        'only_in_dist': only_dist,
    },
}
report_path = OUT / 'evidence/abi-audit.json'
report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
summary = {
    'patched_all_import_crcs_match': patched['all_import_crcs_match'],
    'dist_all_import_crcs_match': dist['all_import_crcs_match'],
    'patched_module_layout': patched['module_layout_import_crc'],
    'dist_module_layout': dist['module_layout_import_crc'],
    'patched_vermagic': patched['vermagic'],
    'dist_vermagic': dist['vermagic'],
    'patched_imports': patched['total_imports'],
    'dist_imports': dist['total_imports'],
    'patched_vs_dist': report['patched_vs_dist_imports'],
}
print(json.dumps(summary, indent=2, sort_keys=True))
