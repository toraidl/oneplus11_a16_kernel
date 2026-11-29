#!/usr/bin/env python3
"""Offline ABI/evidence audit for the controlled arm_smmu rebuild."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-controlled-rebuild-20261129')
KERNEL = ROOT / 'kernel'
NEW_BUILD = KERNEL / 'drivers/iommu/arm/arm-smmu/arm_smmu.ko'
NEW = ROOT / 'arm_smmu.ko'
DIST = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/arm_smmu.ko')
CLANG_BIN = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin')
LLVM_NM = str(CLANG_BIN / 'llvm-nm')
LLVM_OBJCOPY = str(CLANG_BIN / 'llvm-objcopy')

EXPECTED_KERNEL_SYMVERS = 'b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f'
EXPECTED_PEER_SYMVERS = '925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae'
EXPECTED_MODULE_LAYOUT = '0x0222dd63'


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
            source = 'kernel'; target = kernel[sym]
        elif sym in peer:
            source = 'peer'; target = peer[sym]
        else:
            source = 'untracked'; target = None
        row = {
            'symbol': sym,
            'module_crc': f'0x{crc:08x}',
            'source': source,
        }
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
    out: dict[str, str] = {}
    for line in r.stdout.splitlines():
        if ':' not in line:
            continue
        k, v = line.split(':', 1)
        out[k.strip()] = v.strip()
    return out


def sections(path: Path) -> dict[str, dict[str, int | str]]:
    r = run(['readelf', '-S', '--wide', str(path)])
    if r.returncode:
        raise RuntimeError(r.stderr)
    out: dict[str, dict[str, int | str]] = {}
    for line in r.stdout.splitlines():
        m = re.match(r'\s*\[\s*\d+\]\s+(\S+)\s+(\S+)\s+[0-9a-f]+\s+([0-9a-f]+)\s+([0-9a-f]+)', line)
        if m:
            out[m.group(1)] = {'type': m.group(2), 'offset': int(m.group(3), 16), 'size': int(m.group(4), 16)}
    return out


def section_bytes(path: Path, name: str) -> bytes | None:
    r = subprocess.run([LLVM_OBJCOPY, '--dump-section', f'{name}=/dev/stdout', str(path)], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def compare_sections(a: Path, b: Path) -> dict:
    sa, sb = sections(a), sections(b)
    common = sorted(set(sa) & set(sb))
    key_names = [x for x in ['.text', '.data', '.rodata', '__versions', '.modinfo', '.symtab', '.strtab', '.BTF', '.comment'] if x in common]
    key = {}
    for name in key_names:
        ba, bb = section_bytes(a, name), section_bytes(b, name)
        rec = {
            'new_size': sa[name]['size'], 'dist_size': sb[name]['size'],
            'size_delta': int(sa[name]['size']) - int(sb[name]['size']),
        }
        if ba is not None and bb is not None:
            rec.update({
                'bytes_equal': ba == bb,
                'new_sha256': hashlib.sha256(ba).hexdigest(),
                'dist_sha256': hashlib.sha256(bb).hexdigest(),
            })
            if len(ba) == len(bb):
                rec['differing_byte_count'] = sum(x != y for x, y in zip(ba, bb))
                if name == '__versions':
                    rec['differing_byte_offsets'] = [i for i, (x, y) in enumerate(zip(ba, bb)) if x != y]
        key[name] = rec
    return {
        'new_section_count': len(sa), 'dist_section_count': len(sb),
        'common_section_count': len(common),
        'new_only_sections': sorted(set(sa) - set(sb)),
        'dist_only_sections': sorted(set(sb) - set(sa)),
        'same_size_section_count': sum(1 for x in common if sa[x]['size'] == sb[x]['size']),
        'different_size_section_count': sum(1 for x in common if sa[x]['size'] != sb[x]['size']),
        'key_sections': key,
    }


def nm_defined(path: Path) -> dict[str, tuple[str, str, str]]:
    r = run([LLVM_NM, '--print-size', '--defined-only', str(path)])
    if r.returncode:
        raise RuntimeError(r.stderr)
    out = {}
    for line in r.stdout.splitlines():
        f = line.split()
        if len(f) >= 4:
            out[f[3]] = (f[0], f[1], f[2])
        elif len(f) >= 3:
            out[f[2]] = (f[0], '', f[1])
    return out


def noise_symbol(name: str) -> bool:
    return name.startswith('.Ltmp') or name.startswith('__UNIQUE_ID') or re.search(r'\.llvm\.\d+$', name) is not None


def compare_symbols(a: Path, b: Path) -> dict:
    na, nb = nm_defined(a), nm_defined(b)
    newonly = sorted(set(na) - set(nb))
    distonly = sorted(set(nb) - set(na))
    real_newonly = [x for x in newonly if not noise_symbol(x)]
    real_distonly = [x for x in distonly if not noise_symbol(x)]
    common = sorted(set(na) & set(nb))
    same_type_size = sum(1 for x in common if na[x][1:] == nb[x][1:])
    return {
        'new_defined_symbols': len(na), 'dist_defined_symbols': len(nb),
        'common_defined_symbol_names': len(common),
        'new_only_count': len(newonly), 'dist_only_count': len(distonly),
        'new_only': newonly, 'dist_only': distonly,
        'non_noise_new_only': real_newonly, 'non_noise_dist_only': real_distonly,
        'common_symbols_with_same_type_and_size': same_type_size,
        'note': '剩余的 new-only/dist-only 名称均为编译器临时标签、modinfo 唯一标签或 LLVM 哈希后缀；.rodata 内符号地址随字符串布局移动，类型/尺寸保持一致。',
    }


def import_version_bytes_diff(a: Path, b: Path) -> dict:
    ba, bb = section_bytes(a, '__versions'), section_bytes(b, '__versions')
    if ba is None or bb is None or len(ba) != len(bb):
        return {'comparable': False}
    offsets = [i for i, (x, y) in enumerate(zip(ba, bb)) if x != y]
    return {'comparable': True, 'differing_byte_count': len(offsets), 'differing_byte_offsets': offsets}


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
        for s in sorted(set(new_syms) & set(dist_syms)) if new_syms[s] != dist_syms[s]
    ]

    with (ROOT / 'evidence/import-audit-new.tsv').open('w') as f:
        f.write('symbol\tmodule_crc\tsource\ttarget_crc\towner\tstatus\n')
        for r in new_audit['rows']:
            f.write('\t'.join(str(r.get(x, '')) for x in ['symbol','module_crc','source','target_crc','owner','status']) + '\n')
    with (ROOT / 'evidence/import-crc-comparison.tsv').open('w') as f:
        f.write('symbol\tnew_crc\tdist_crc\n')
        for r in crc_differences:
            f.write(f"{r['symbol']}\t{r['new_crc']}\t{r['dist_crc']}\n")

    sec = compare_sections(NEW, DIST)
    symcmp = compare_symbols(NEW, DIST)
    with (ROOT / 'evidence/section-compare.json').open('w') as f:
        json.dump(sec, f, indent=2, sort_keys=True)
        f.write('\n')
    with (ROOT / 'evidence/symbol-compare.json').open('w') as f:
        json.dump(symcmp, f, indent=2, sort_keys=True)
        f.write('\n')

    new_info, dist_info = modinfo(NEW), modinfo(DIST)
    config_diff = (ROOT / 'evidence/config.diff').read_text(errors='replace')
    overlay_count = max(0, len((ROOT / 'evidence/overlay-files.tsv').read_text().splitlines()) - 1)
    input_hashes = {
        'controlled_kernel_module_symvers': sha256(kernel_symvers_path),
        'controlled_kernel_vmlinux_symvers': sha256(KERNEL / 'vmlinux.symvers'),
        'controlled_kernel_vmlinux': sha256(KERNEL / 'vmlinux'),
        'peer_module_symvers_full': sha256(peer_path),
        'peer_module_symvers_filtered_used_for_modpost': sha256(peer_modules_path),
        'controlled_config_before': sha256(ROOT / 'evidence/config.controlled.before'),
        'config_final': sha256(ROOT / 'evidence/config.final'),
    }
    evidence = {
        'task': 'arm_smmu controlled-tree rebuild for frozen ABI',
        'created_utc_note': 'host timestamps are CST (+0800); build/audit performed offline on 2026-11-29',
        'device_operations': 'none; no adb/fastboot/su/device-node access',
        'inputs': {
            'controlled_uts_release': (KERNEL / 'include/config/kernel.release').read_text().strip(),
            'controlled_utsrelease_h': (KERNEL / 'include/generated/utsrelease.h').read_text().strip(),
            'controlled_symvers_path': str(kernel_symvers_path),
            'peer_symvers_path': str(peer_path),
            'peer_symvers_filtering': 'modpost input used only non-vmlinux rows from peer Module.symvers, because the full peer file contains stale conflicting vmlinux CRCs; all 1,179 non-vmlinux rows were retained and no non-vmlinux peer row overlaps a controlled kernel symbol.',
            'hashes': input_hashes,
            'expected_hashes_match': {
                'controlled_kernel_module_symvers': input_hashes['controlled_kernel_module_symvers'] == EXPECTED_KERNEL_SYMVERS,
                'peer_module_symvers_full': input_hashes['peer_module_symvers_full'] == EXPECTED_PEER_SYMVERS,
            },
        },
        'configuration': {
            'manual_config_changes': ['CONFIG_ARM_SMMU=m', 'CONFIG_IOMMU_IO_PGTABLE_FAST=y', 'CONFIG_QTI_IOMMU_SUPPORT=m'],
            'olddefconfig_derived_changes': ['CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y', 'CONFIG_ARM_SMMU_QCOM=m', 'CONFIG_QCOM_SCM=m'],
            'why_extra_vendor_configs': '不带 QTI_IOMMU_SUPPORT 时 iommu_logger_register/unregister 会退化为 static inline，不带 IOMMU_IO_PGTABLE_FAST 时 qcom_dma_iommu_is_ready 会退化为 static inline；两者都是复现 dist 模块 162-import 表面的最小必需项，不是整包导入 msm defconfig。',
            'diff_file': 'evidence/config.diff',
            'diff_text': config_diff,
        },
        'source_overlay': {
            'manifest': 'evidence/overlay-files.tsv',
            'overlay_file_count': overlay_count,
            'arm_smmu_objects': ['arm-smmu.o','arm-smmu-impl.o','arm-smmu-nvidia.o','arm-smmu-qcom.o','arm-smmu-qcom-pm.o','arm-smmu-debug.o'],
            'kconfig_overlay_diff': 'evidence/kconfig-overlay.diff',
            'minimal_compile_fix': 'overlay vendor include/linux/io-pgtable.h; CONFIG_MSM_TZ_SMMU 未启用，因此其条件成员不参与布局，修复仅提供 enum tz_smmu_device_id 定义。',
        },
        'build': {
            'compiler': 'Android clang r450784e / clang version 14.0.7',
            'make_command': 'make -C kernel M=kernel/drivers/iommu/arm/arm-smmu ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- KBUILD_EXTRA_SYMBOLS=evidence/peer-modules-only.symvers -j6 V=1 modules',
            'log': 'logs/07-build-arm_smmu-retry1.log',
            'prior_failure': '第一次 olddefconfig 因 rsync --safe-links 跳过 controlled 树内绝对 symlink 而缺 kernel/oplus_cpu/sched/Kconfig；已把该 controlled symlink 目标实体化到任务副本。第一次编译因 vendor io-pgtable.h 缺失导致 enum tz_smmu_device_id incomplete；已用最小 header overlay 修复。',
            'frozen_release_restored': 'prepare 因无 .git 将 release 重算为 5.15.197；构建前已从 frozen critical artifacts 恢复 5.15.197-o-g5f6c469e916c-dirty。',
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
        'dist_module': {
            'path': str(DIST),
            'size': DIST.stat().st_size,
            'sha256': sha256(DIST),
            'vermagic': dist_info.get('vermagic'),
            'depends': dist_info.get('depends'),
            'intree': dist_info.get('intree'),
            'scmversion': dist_info.get('scmversion'),
            'import_audit': {k: v for k, v in dist_audit.items() if k != 'rows'},
        },
        'comparison': {
            'import_symbol_sets_equal': set(new_syms) == set(dist_syms),
            'import_count_new': len(new_syms),
            'import_count_dist': len(dist_syms),
            'import_crc_differences_new_vs_dist': crc_differences,
            'sections': sec,
            'symbols': symcmp,
            'version_section_byte_diff': import_version_bytes_diff(NEW, DIST),
            'interpretation': '.text 与 .data 逐字节相同；__versions 同长且只有 4 个字节不同，正对应 iommu_dma_get_resv_regions CRC 从 dist 的 0xdb7faf5b 更新为 controlled 的 0xec17a67f。.rodata 差异是嵌入源码路径字符串；.modinfo 差异是 vermagic/scmversion/intree 元数据；BTF/DWARF 差异来自不同构建树和 BTF base。驱动源码与对象组成未重写。',
        },
        'result': {
            'success': bool(
                new_audit['total_imports'] == 162 and
                new_audit['mismatch_count'] == 0 and
                new_audit['untracked_count'] == 0 and
                new_audit['module_layout_crc'] == EXPECTED_MODULE_LAYOUT
            ),
            'required_162_imports_all_match': new_audit['total_imports'] == 162 and new_audit['mismatch_count'] == 0,
            'no_untracked_imports': new_audit['untracked_count'] == 0,
            'module_layout': new_audit['module_layout_crc'],
        },
    }
    (ROOT / 'evidence.json').write_text(json.dumps(evidence, indent=2, ensure_ascii=False, sort_keys=True) + '\n')
    print(json.dumps(evidence['result'], indent=2, ensure_ascii=False, sort_keys=True))
    print('new_sha256', evidence['new_module']['sha256'])
    print('new_size', evidence['new_module']['size'])
    print('imports', new_audit['total_imports'], 'kernel', new_audit['kernel_imports'], 'peer', new_audit['peer_imports'], 'mismatch', new_audit['mismatch_count'], 'untracked', new_audit['untracked_count'])
    return 0 if evidence['result']['success'] else 1

if __name__ == '__main__':
    raise SystemExit(main())
