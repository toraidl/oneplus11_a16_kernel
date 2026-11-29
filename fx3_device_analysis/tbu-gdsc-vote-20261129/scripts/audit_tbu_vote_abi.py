#!/usr/bin/env python3
"""Static ABI audit for the tbu-gdsc-vote controlled external module build."""
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

TASK = Path('/home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129')
MODULE = TASK / 'out/tbu-gdsc-vote.ko'
ROOT_MODULE = TASK / 'tbu-gdsc-vote.ko'
BUILD_MODULE = TASK / 'modules/tbu-gdsc-vote.ko'
KERNEL_SYMVERS = TASK / 'kernel/Module.symvers'
BASE_SYMVERS = Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/builds/src-baseline/Module.symvers')
BASE_CONFIG = Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/builds/src-baseline/.config')
FROZEN_VMLINUX = Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/frozen/critical-artifacts/vmlinux')
FROZEN_UTSRELEASE = Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/frozen/critical-artifacts/include_generated_utsrelease.h')
PEER_SYMVERS = Path('/home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-r1-20261129/source/kernel/peer-Module.symvers')
TARGET_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
TARGET_MODULE_LAYOUT = 0x0222DD63


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def file_info(path):
    path = Path(path)
    return {
        'path': str(path),
        'sha256': sha256(path),
        'size': path.stat().st_size,
    }


def run_text(argv):
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    return {
        'argv': argv,
        'rc': proc.returncode,
        'stdout': proc.stdout,
        'stderr': proc.stderr,
    }


def parse_symvers(path):
    result = {}
    conflicts = []
    for line_no, line in enumerate(Path(path).read_text(errors='replace').splitlines(), 1):
        fields = line.split('\t')
        if len(fields) < 3 or not fields[0].startswith('0x'):
            continue
        try:
            crc = int(fields[0], 16)
        except ValueError:
            continue
        name = fields[1]
        owner = fields[2]
        export = fields[3] if len(fields) > 3 else ''
        if name in result and result[name]['crc'] != crc:
            conflicts.append({
                'symbol': name,
                'line': line_no,
                'first_crc': f"0x{result[name]['crc']:08x}",
                'later_crc': f'0x{crc:08x}',
            })
        result[name] = {'crc': crc, 'owner': owner, 'export': export, 'line': line_no}
    return result, conflicts



def build_diagnostic_hits(path):
    hits = []
    for line_no, line in enumerate(Path(path).read_text(errors='replace').splitlines(), 1):
        # V=1 logs echo compile commands containing -Werror/-Werror=*; those are
        # not diagnostics.  Compiler diagnostics carry a source file and line,
        # while modpost diagnostics carry an explicit WARNING/ERROR prefix.
        if ('.c:' in line or '.h:' in line) and (' warning: ' in line or ' error: ' in line):
            hits.append({'line': line_no, 'text': line})
        elif line.startswith('WARNING:') or line.startswith('ERROR:'):
            hits.append({'line': line_no, 'text': line})
    return hits


def clang_version():
    clang = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang')
    proc = run_text([str(clang), '--version'])
    if proc['rc'] != 0:
        return None
    return proc['stdout'].splitlines()[0] if proc['stdout'] else None

def modinfo(path):
    proc = run_text(['modinfo', str(path)])
    if proc['rc'] != 0:
        raise RuntimeError(f"modinfo failed for {path}: {proc['stderr']}")
    fields = {}
    parms = []
    aliases = []
    for line in proc['stdout'].splitlines():
        if ':' not in line:
            continue
        key, value = line.split(':', 1)
        value = value.strip()
        if key == 'parm':
            parms.append(value)
        elif key == 'alias':
            aliases.append(value)
        else:
            fields[key] = value
    return {'fields': fields, 'parms': parms, 'aliases': aliases, 'raw': proc['stdout']}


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
            duplicates.append({
                'symbol': symbol,
                'first_crc': f'0x{seen[symbol]:08x}',
                'later_crc': f'0x{crc:08x}',
            })
        seen[symbol] = crc
    return rows, duplicates


kernel, kernel_conflicts = parse_symvers(KERNEL_SYMVERS)
peer, peer_conflicts = parse_symvers(PEER_SYMVERS)
overlap_symbols = sorted(set(kernel) & set(peer))
overlap_crc_conflicts = [
    {
        'symbol': symbol,
        'kernel_crc': f"0x{kernel[symbol]['crc']:08x}",
        'peer_crc': f"0x{peer[symbol]['crc']:08x}",
        'owner': kernel[symbol]['owner'],
    }
    for symbol in overlap_symbols
    if kernel[symbol]['crc'] != peer[symbol]['crc']
]
overlap_conflict_symbols = {x['symbol'] for x in overlap_crc_conflicts}
imports, duplicate_imports = modversions(MODULE)
info = modinfo(MODULE)

rows = []
mismatches = []
untracked = []
kernel_count = 0
peer_count = 0
for item in imports:
    symbol = item['symbol']
    module_crc = item['crc']
    if symbol in kernel:
        source = 'kernel'
        target = kernel[symbol]
        kernel_count += 1
    elif symbol in peer:
        source = 'peer'
        target = peer[symbol]
        peer_count += 1
    else:
        source = 'untracked'
        target = None

    row = {
        'symbol': symbol,
        'module_crc': f'0x{module_crc:08x}',
        'source': source,
    }
    if target is None:
        untracked.append(row)
    else:
        row['target_crc'] = f"0x{target['crc']:08x}"
        row['target_owner'] = target['owner']
        row['target_export'] = target['export']
        if module_crc != target['crc']:
            mismatches.append(row)
    rows.append(row)

layout = next((x for x in imports if x['symbol'] == 'module_layout'), None)
vermagic = info['fields'].get('vermagic', '')
module_sha = sha256(MODULE)
copy_consistency = {
    'root_equals_out': sha256(ROOT_MODULE) == module_sha,
    'build_equals_out': sha256(BUILD_MODULE) == module_sha,
}
forbidden_mmio_imports = sorted(
    row['symbol'] for row in imports
    if row['symbol'] in {
        'ioremap', 'ioremap_nocache', 'ioremap_wc', 'devm_ioremap',
        'devm_ioremap_resource', 'memremap', 'readl', 'writel',
        '__raw_readl', '__raw_writel', 'ioread32', 'iowrite32',
    }
)

passes = {
    'module_built': MODULE.exists() and MODULE.stat().st_size > 0,
    'module_layout_exact': layout is not None and layout['crc'] == TARGET_MODULE_LAYOUT,
    'vermagic_exact': vermagic == TARGET_VERMAGIC,
    'all_import_crcs_match_kernel_or_peer': not mismatches and not untracked,
    'no_peer_dependency_required': peer_count == 0,
    'no_forbidden_mmio_imports': not forbidden_mmio_imports,
    'module_copy_consistency': all(copy_consistency.values()),
    'license_gpl_compatible': info['fields'].get('license', '').startswith('GPL'),
    'symvers_have_no_internal_crc_conflicts': not kernel_conflicts and not peer_conflicts,
    'module_imports_avoid_kernel_peer_overlap_conflicts': not any(
        row['symbol'] in overlap_conflict_symbols for row in imports
    ),
    'no_duplicate_import_crc_conflicts': not duplicate_imports,
}
passes['overall'] = all(passes.values())

abi_report = {
    'generated_at': datetime.now(timezone.utc).isoformat(),
    'device_operations_performed': False,
    'task_directory': str(TASK),
    'module': file_info(MODULE),
    'module_internal_name': info['fields'].get('name', ''),
    'modinfo_fields': info['fields'],
    'module_parameters': info['parms'],
    'module_aliases': info['aliases'],
    'target': {
        'vermagic': TARGET_VERMAGIC,
        'module_layout_crc': f'0x{TARGET_MODULE_LAYOUT:08x}',
    },
    'observed': {
        'vermagic': vermagic,
        'module_layout_crc': None if layout is None else f"0x{layout['crc']:08x}",
    },
    'counts': {
        'total_imports': len(imports),
        'kernel_imports': kernel_count,
        'peer_imports': peer_count,
        'kernel_peer_overlap_crc_conflicts': len(overlap_crc_conflicts),
        'untracked_imports': len(untracked),
        'crc_mismatches': len(mismatches),
    },
    'imports': rows,
    'untracked_imports': untracked,
    'crc_mismatches': mismatches,
    'duplicate_import_crc_conflicts': duplicate_imports,
    'kernel_symvers': {
        **file_info(KERNEL_SYMVERS),
        'symbols': len(kernel),
        'internal_crc_conflicts': kernel_conflicts,
    },
    'peer_symvers': {
        **file_info(PEER_SYMVERS),
        'symbols': len(peer),
        'internal_crc_conflicts': peer_conflicts,
    },
    'kernel_peer_symvers_comparison': {
        'overlap_symbols': len(overlap_symbols),
        'overlap_crc_conflicts': overlap_crc_conflicts,
        'overlap_crc_conflict_count': len(overlap_crc_conflicts),
        'audit_precedence': 'kernel Module.symvers is authoritative for symbols it contains; peer Module.symvers is used only as a fallback for non-kernel symbols',
    },
    'forbidden_mmio_imports': forbidden_mmio_imports,
    'module_copy_consistency': copy_consistency,
    'pass': passes,
}

(TASK / 'evidence/abi-audit.json').write_text(
    json.dumps(abi_report, indent=2, sort_keys=True) + '\n'
)

diagnostic_hits = build_diagnostic_hits(TASK / 'logs/kbuild.log')

input_hashes = {
    'controlled_Module.symvers': sha256(BASE_SYMVERS),
    'controlled_config': sha256(BASE_CONFIG),
    'frozen_vmlinux': sha256(FROZEN_VMLINUX),
    'frozen_utsrelease': sha256(FROZEN_UTSRELEASE),
    'peer_Module.symvers': sha256(PEER_SYMVERS),
}
summary = {
    'generated_at': datetime.now(timezone.utc).isoformat(),
    'device_operations_performed': False,
    'adb_fastboot_su_dev_access_used': False,
    'task_directory': str(TASK),
    'module': file_info(MODULE),
    'source': file_info(TASK / 'modules/tbu-gdsc-vote.c'),
    'makefile': file_info(TASK / 'modules/Makefile'),
    'build_script': file_info(TASK / 'build-modules.sh'),
    'audit_script': file_info(TASK / 'scripts/audit_tbu_vote_abi.py'),
    'logs': {
        'input_hash_verify': file_info(TASK / 'logs/input-hash-verify.log'),
        'kbuild': file_info(TASK / 'logs/kbuild.log'),
        'copy_status': file_info(TASK / 'logs/copy-status.txt'),
    },
    'build': {
        'script_command': 'bash /home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/build-modules.sh',
        'make_command': 'make -C $TASK/kernel M=$TASK/modules ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- -j6 V=1 modules',
        'compiler': clang_version(),
        'diagnostic_hit_count': len(diagnostic_hits),
        'diagnostic_hits': diagnostic_hits,
        'kernel_copy': str(TASK / 'kernel'),
        'module_build_directory': str(TASK / 'modules'),
    },
    'controlled_inputs': input_hashes,
    'controlled_copy': {
        'path': str(TASK / 'kernel'),
        'module_symvers_sha256': sha256(TASK / 'kernel/Module.symvers'),
        'config_sha256': sha256(TASK / 'kernel/.config'),
        'vmlinux_sha256': sha256(TASK / 'kernel/vmlinux'),
        'signing_key_excluded': not (TASK / 'kernel/certs/signing_key.pem').exists(),
    },
    'regulator_get_null_name_plan': {
        'used': True,
        'statically_feasible_in_controlled_kernel': True,
        'fallback_platform_device_used': False,
        'basis': 'regulator_dev_lookup() falls back to regulator_lookup_by_name(supply); create_regulator() and device_link_add() tolerate NULL consumer; EINVAL is only for NULL id or invalid get type',
    },
    'abi': {
        'report': str(TASK / 'evidence/abi-audit.json'),
        'vermagic': vermagic,
        'module_layout_crc': None if layout is None else f"0x{layout['crc']:08x}",
        'total_imports': len(imports),
        'kernel_imports': kernel_count,
        'peer_imports': peer_count,
        'untracked_imports': len(untracked),
        'crc_mismatches': len(mismatches),
        'pass': passes,
    },
}
(TASK / 'evidence.json').write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')

print(json.dumps({
    'module_sha256': module_sha,
    'vermagic': vermagic,
    'module_layout_crc': None if layout is None else f"0x{layout['crc']:08x}",
    'counts': abi_report['counts'],
    'pass': passes,
}, indent=2, sort_keys=True))
