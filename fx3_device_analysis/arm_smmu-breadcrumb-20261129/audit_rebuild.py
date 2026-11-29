#!/usr/bin/env python3
"""Offline ABI and evidence audit for the breadcrumb arm_smmu rebuild."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129')
KERNEL = ROOT / 'kernel'
NEW_BUILD = KERNEL / 'drivers/iommu/arm/arm-smmu/arm_smmu.ko'
NEW = ROOT / 'arm_smmu.ko'
DIST = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/arm_smmu.ko')
REFERENCE_CONTROLLED = Path('/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-controlled-rebuild-20261129/arm_smmu.ko')

EXPECTED_KERNEL_SYMVERS = 'b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f'
EXPECTED_PEER_SYMVERS = '925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae'
EXPECTED_FILTERED_PEER_SYMVERS = 'e44e857e5ab4f6969929b347e9b32d3bd4fc1a2323a645387b7e20c6fcdb098c'
EXPECTED_CONFIG_FINAL = 'e06e62fb8721f23e60822d3d1b0a5c5ae9854066ef4bd43fa9ead04b8a027b2c'
EXPECTED_MODULE_LAYOUT = '0x0222dd63'
EXPECTED_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
EXPECTED_RELEASE = '5.15.197-o-g5f6c469e916c-dirty'


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, capture_output=True, text=True, check=False)


def parse_symvers(path: Path) -> dict[str, dict[str, str | int]]:
    out: dict[str, dict[str, str | int]] = {}
    for line in path.read_text(errors='replace').splitlines():
        f = line.split('\t')
        if len(f) >= 4 and f[0].startswith('0x'):
            out[f[1]] = {'crc': int(f[0], 16), 'owner': f[2], 'export': f[3]}
    return out


def module_versions(path: Path) -> list[dict[str, str | int]]:
    r = run(['modprobe', '--show-modversions', str(path)])
    if r.returncode:
        raise RuntimeError(f'modprobe --show-modversions failed for {path}: {r.stderr}')
    rows = []
    for line in r.stdout.splitlines():
        f = line.split()
        if len(f) >= 2 and f[0].startswith('0x'):
            rows.append({'symbol': f[1], 'crc': int(f[0], 16)})
    return rows


def audit_imports(path: Path, kernel: dict, peer: dict) -> dict:
    rows = []
    counts = {'kernel': 0, 'peer': 0, 'untracked': 0}
    mismatches = []
    untracked = []
    for item in module_versions(path):
        sym, crc = item['symbol'], int(item['crc'])
        if sym in kernel:
            source = 'kernel'
            target = kernel[sym]
        elif sym in peer:
            source = 'peer'
            target = peer[sym]
        else:
            source = 'untracked'
            target = None
        row = {'symbol': sym, 'module_crc': f'0x{crc:08x}', 'source': source}
        if target is None:
            counts['untracked'] += 1
            row['status'] = 'untracked'
            untracked.append({'symbol': sym, 'module_crc': f'0x{crc:08x}'})
        else:
            counts[source] += 1
            target_crc = int(target['crc'])
            row['target_crc'] = f'0x{target_crc:08x}'
            row['owner'] = target['owner']
            row['status'] = 'match' if crc == target_crc else 'mismatch'
            if crc != target_crc:
                mismatches.append({
                    'symbol': sym,
                    'source': source,
                    'owner': target['owner'],
                    'module_crc': f'0x{crc:08x}',
                    'target_crc': f'0x{target_crc:08x}',
                })
        rows.append(row)
    layout = [r for r in rows if r['symbol'] == 'module_layout']
    return {
        'module': str(path),
        'total_imports': len(rows),
        'kernel_imports': counts['kernel'],
        'peer_imports': counts['peer'],
        'untracked_count': counts['untracked'],
        'mismatch_count': len(mismatches),
        'mismatches': mismatches,
        'untracked': untracked,
        'module_layout_present': bool(layout),
        'module_layout_crc': layout[0].get('module_crc') if layout else None,
        'module_layout_crc_matches_controlled': bool(layout and layout[0].get('module_crc') == EXPECTED_MODULE_LAYOUT),
        'rows': rows,
    }


def modinfo(path: Path) -> dict[str, str]:
    r = run(['modinfo', str(path)])
    if r.returncode:
        raise RuntimeError(f'modinfo failed for {path}: {r.stderr}')
    out: dict[str, str] = {}
    for line in r.stdout.splitlines():
        if ':' not in line:
            continue
        k, v = line.split(':', 1)
        out[k.strip()] = v.strip()
    return out


def embedded_breadcrumbs(path: Path) -> dict:
    data = path.read_bytes()
    steps = sorted(set(m.group(1).decode('ascii') for m in re.finditer(rb'SMMU-PROBE-BREADCRUMB step=([a-z0-9_]+) ret=', data)))
    return {
        'tag_count': data.count(b'SMMU-PROBE-BREADCRUMB'),
        'unique_step_count': len(steps),
        'steps': steps,
    }


def load_json(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def main() -> int:
    if not NEW_BUILD.exists():
        raise SystemExit(f'missing built module: {NEW_BUILD}')
    shutil.copy2(NEW_BUILD, NEW)

    kernel_symvers_path = KERNEL / 'Module.symvers'
    peer_path = ROOT / 'evidence/peer-Module.symvers'
    peer_modules_path = ROOT / 'evidence/peer-modules-only.symvers'
    kernel = parse_symvers(kernel_symvers_path)
    peer = parse_symvers(peer_path)
    new_audit = audit_imports(NEW, kernel, peer)
    dist_audit = audit_imports(DIST, kernel, peer)

    new_syms = {r['symbol']: r['module_crc'] for r in new_audit['rows']}
    dist_syms = {r['symbol']: r['module_crc'] for r in dist_audit['rows']}
    crc_differences = [
        {'symbol': s, 'new_crc': new_syms[s], 'dist_crc': dist_syms[s]}
        for s in sorted(set(new_syms) & set(dist_syms))
        if new_syms[s] != dist_syms[s]
    ]

    with (ROOT / 'evidence/import-audit-new.tsv').open('w') as f:
        f.write('symbol\tmodule_crc\tsource\ttarget_crc\towner\tstatus\n')
        for r in new_audit['rows']:
            f.write('\t'.join(str(r.get(x, '')) for x in ['symbol', 'module_crc', 'source', 'target_crc', 'owner', 'status']) + '\n')
    with (ROOT / 'evidence/import-crc-comparison.tsv').open('w') as f:
        f.write('symbol\tnew_crc\tdist_crc\n')
        for r in crc_differences:
            f.write(f"{r['symbol']}\t{r['new_crc']}\t{r['dist_crc']}\n")

    new_info = modinfo(NEW)
    dist_info = modinfo(DIST)
    embedded = embedded_breadcrumbs(NEW)
    patch_generation = load_json(ROOT / 'evidence/patch-generation.json')
    coverage = load_json(ROOT / 'evidence/breadcrumb-coverage.json')

    input_hashes = {
        'controlled_kernel_module_symvers': sha256(kernel_symvers_path),
        'controlled_kernel_vmlinux_symvers': sha256(KERNEL / 'vmlinux.symvers'),
        'controlled_kernel_vmlinux': sha256(KERNEL / 'vmlinux'),
        'peer_module_symvers_full': sha256(peer_path),
        'peer_module_symvers_filtered_used_for_modpost': sha256(peer_modules_path),
        'controlled_config_before': sha256(ROOT / 'evidence/config.controlled.before'),
        'controlled_config_final': sha256(KERNEL / '.config'),
        'patch': sha256(ROOT / 'patch/arm-smmu-probe-breadcrumb.patch'),
        'patched_arm_smmu_c': sha256(ROOT / 'source/patched/arm-smmu.c'),
        'patched_arm_smmu_impl_c': sha256(ROOT / 'source/patched/arm-smmu-impl.c'),
        'patched_arm_smmu_qcom_c': sha256(ROOT / 'source/patched/arm-smmu-qcom.c'),
    }

    artifact_paths = [
        ROOT / 'patch/arm-smmu-probe-breadcrumb.patch',
        NEW,
        ROOT / 'build-arm-smmu.sh',
        ROOT / 'builder/make_breadcrumb_patch.py',
        ROOT / 'builder/validate_breadcrumbs.py',
        ROOT / 'audit_rebuild.py',
        ROOT / 'logs/07-build-arm_smmu-scm-isolated.log',
        ROOT / 'REBUILD.md',
    ]
    with (ROOT / 'evidence/artifact-hashes.txt').open('w') as f:
        for path in artifact_paths:
            if path.exists():
                f.write(f'{sha256(path)}  {path}\n')

    required_steps = coverage.get('required_steps', {})
    embedded_step_set = set(embedded['steps'])
    required_missing_in_module = sorted(step for step in required_steps if step not in embedded_step_set)

    evidence = {
        'task': 'arm_smmu probe breadcrumb controlled-tree rebuild',
        'date': '2026-11-29',
        'device_operations': 'none; no adb/fastboot/su, no /dev access, no flashing or booting',
        'workspace': str(ROOT),
        'inputs': {
            'controlled_tree_source': '/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-controlled-rebuild-20261129/kernel (copied into this new task directory)',
            'vendor_arm_smmu_source': '/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/iommu/arm/arm-smmu',
            'controlled_uts_release': (KERNEL / 'include/config/kernel.release').read_text().strip(),
            'controlled_utsrelease_h': (KERNEL / 'include/generated/utsrelease.h').read_text().strip(),
            'hashes': input_hashes,
            'expected_hash_checks': {
                'controlled_kernel_module_symvers': input_hashes['controlled_kernel_module_symvers'] == EXPECTED_KERNEL_SYMVERS,
                'peer_module_symvers_full': input_hashes['peer_module_symvers_full'] == EXPECTED_PEER_SYMVERS,
                'peer_module_symvers_filtered_used_for_modpost': input_hashes['peer_module_symvers_filtered_used_for_modpost'] == EXPECTED_FILTERED_PEER_SYMVERS,
                'controlled_config_final': input_hashes['controlled_config_final'] == EXPECTED_CONFIG_FINAL,
                'kernel_release': (KERNEL / 'include/config/kernel.release').read_text().strip() == EXPECTED_RELEASE,
            },
            'scmversion_isolation': 'empty module-local .scmversion prevents the outer kernel_build git repository from leaking unrelated scmversion metadata into modinfo; vermagic remains the frozen controlled release',
        },
        'breadcrumb_patch': {
            'patch': str(ROOT / 'patch/arm-smmu-probe-breadcrumb.patch'),
            'patch_sha256': input_hashes['patch'],
            'generation': patch_generation,
            'coverage_validation': coverage,
            'embedded_in_module': embedded,
            'required_steps_missing_in_module': required_missing_in_module,
            'format': 'SMMU-PROBE-BREADCRUMB step=<name> ret=<n>',
            'control_flow': 'diagnostic dev_info() only; no return/goto/condition/loop semantics changed',
        },
        'build': {
            'script': str(ROOT / 'build-arm-smmu.sh'),
            'log': str(ROOT / 'logs/07-build-arm_smmu-scm-isolated.log'),
            'compiler': 'Android clang r450784e / clang version 14.0.7',
            'make_command': 'make -C $KERNEL M=$KERNEL/drivers/iommu/arm/arm-smmu ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- KBUILD_EXTRA_SYMBOLS=$OUT/evidence/peer-modules-only.symvers -j6 V=1 modules',
        },
        'new_module': {
            'path': str(NEW),
            'size': NEW.stat().st_size,
            'sha256': sha256(NEW),
            'vermagic': new_info.get('vermagic'),
            'depends': new_info.get('depends'),
            'intree': new_info.get('intree'),
            'scmversion': new_info.get('scmversion'),
            'import_audit': {k: v for k, v in new_audit.items() if k != 'rows'},
        },
        'reference_controlled_module_without_breadcrumbs': {
            'path': str(REFERENCE_CONTROLLED),
            'present': REFERENCE_CONTROLLED.exists(),
            'size': REFERENCE_CONTROLLED.stat().st_size if REFERENCE_CONTROLLED.exists() else None,
            'sha256': sha256(REFERENCE_CONTROLLED) if REFERENCE_CONTROLLED.exists() else None,
        },
        'dist_module': {
            'path': str(DIST),
            'size': DIST.stat().st_size,
            'sha256': sha256(DIST),
            'vermagic': dist_info.get('vermagic'),
            'depends': dist_info.get('depends'),
            'import_audit': {k: v for k, v in dist_audit.items() if k != 'rows'},
        },
        'comparison': {
            'import_symbol_sets_equal_new_dist': set(new_syms) == set(dist_syms),
            'import_count_new': len(new_syms),
            'import_count_dist': len(dist_syms),
            'import_crc_differences_new_vs_dist': crc_differences,
            'note': 'breadcrumb 仅增加诊断字符串和 dev_info 调用；dist 对照仍保留已知的 iommu_dma_get_resv_regions CRC 漂移，新模块使用 controlled kernel CRC。',
        },
        'result': {},
    }

    success_checks = {
        'total_imports_162': new_audit['total_imports'] == 162,
        'kernel_imports_147': new_audit['kernel_imports'] == 147,
        'peer_imports_15': new_audit['peer_imports'] == 15,
        'mismatch_count_0': new_audit['mismatch_count'] == 0,
        'untracked_count_0': new_audit['untracked_count'] == 0,
        'module_layout_crc': new_audit['module_layout_crc'] == EXPECTED_MODULE_LAYOUT,
        'vermagic': new_info.get('vermagic') == EXPECTED_VERMAGIC,
        'breadcrumb_patch_validation_pass': coverage.get('pass') is True,
        'all_required_breadcrumbs_embedded': not required_missing_in_module,
    }
    evidence['result'] = {
        'success': all(success_checks.values()),
        'checks': success_checks,
        'module_layout': new_audit['module_layout_crc'],
        'imports': {
            'total': new_audit['total_imports'],
            'kernel': new_audit['kernel_imports'],
            'peer': new_audit['peer_imports'],
            'mismatch': new_audit['mismatch_count'],
            'untracked': new_audit['untracked_count'],
        },
    }

    (ROOT / 'evidence.json').write_text(json.dumps(evidence, indent=2, ensure_ascii=False, sort_keys=True) + '\n')
    print(json.dumps(evidence['result'], indent=2, ensure_ascii=False, sort_keys=True))
    print('new_sha256', evidence['new_module']['sha256'])
    print('new_size', evidence['new_module']['size'])
    print('vermagic', evidence['new_module']['vermagic'])
    print('scmversion', evidence['new_module']['scmversion'])
    print('embedded_breadcrumbs', embedded['tag_count'], 'unique', embedded['unique_step_count'], 'missing_required', len(required_missing_in_module))
    return 0 if evidence['result']['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
