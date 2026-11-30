#!/usr/bin/env python3
"""Offline ABI/static evidence audit for the FX3 read-only arm_smmu logging module."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

OUT = Path('/home/bruce/kernel_build/fx3_device_analysis/smmu-readonly-log-20261130')
K = OUT / 'build/kernel'
MOD = OUT / 'module/arm_smmu.readonly-log.ko'
MOD_ALIAS = OUT / 'module/arm_smmu.ko'
S2 = Path('/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm_smmu.ko')
PATCH = OUT / 'patch/arm-smmu-readonly-log.patch'
BASE_SRC = OUT / 'source/baseline/arm-smmu.c'
PATCHED_SRC = OUT / 'source/patched/arm-smmu.c'
BUILD_SRC = K / 'drivers/iommu/arm/arm-smmu/arm-smmu.c'
LOG = OUT / 'logs/build-arm-smmu.log'
EXPECTED_LAYOUT = '0x0222dd63'
EXPECTED_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
EXPECTED_S2_SHA256 = '926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86'
EXPECTED_PATCHED_SHA256 = 'aa9ac76cc01377ec6742884d4ba12147d7e4f3ac0a7aeb5b83fbd3eb558066fd'
EXPECTED_PATCH_SHA256 = '0d2c5526ee30a8c60c28015cfc364767030fdf7e96703083779a940c566cd355'

ANCHOR_FORMATS = [
    'dump_begin groups=%u cbs=%u EXIDS=%u skip_init=%u sCR0=0x%08x',
    'idx=%u SMR=0x%08x S2CR=0x%08x VALID=%u EXIDS=%u EXIDVALID=%u ID=0x%04x MASK=0x%04x TYPE=%u CBNDX=0x%02x SHCFG=0x%x PRIVCFG=0x%x',
    'cb=%u SCTLR=0x%08x CBAR=0x%08x CBAR_TYPE=%u VMID=0x%02x BPSHCFG=0x%x IRPTNDX=0x%02x M=%u CFRE=%u CFIE=%u',
    'event=select idx=%d SMR_BEFORE=0x%08x',
    'event=id_probe idx=%d WRITE=0x%08x SMR_AFTER=0x%08x streamid_mask=0x%04x',
    'event=mask_probe idx=%d WRITE=0x%08x SMR_AFTER=0x%08x smr_mask_mask=0x%04x',
    'event=done idx=%d streamid_mask=0x%04x smr_mask_mask=0x%04x',
    'ev=alloc_match dev=%.48s SID=0x%04x MASK=0x%04x IDX=%d RET=%d CONFIG=%d',
    'ev=alloc_write dev=%.48s SID=0x%04x MASK=0x%04x IDX=%d CBNDX=%d S2CR_PRE=0x%08x S2CR_POST=0x%08x',
    'ev=cb_alloc dev=%.48s CBNDX=%u STAGE=%d CBAR=%d START=%d',
    'ev=attach_reuse dev=%.48s SID=0x%04x IDX=%d CBNDX=%u S2CR_PRE=0x%08x S2CR_POST=0x%08x TYPE=%u',
    'ev=attach_write dev=%.48s SID=0x%04x IDX=%d CBNDX=%u S2CR_PRE=0x%08x S2CR_POST=0x%08x TYPE=%u',
]


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str]) -> dict:
    r = subprocess.run(cmd, text=True, capture_output=True)
    return {'argv': cmd, 'rc': r.returncode, 'stdout': r.stdout, 'stderr': r.stderr}


def symvers(path: Path) -> dict:
    out = {}
    for line in path.read_text(errors='replace').splitlines():
        f = line.split('\t')
        if len(f) >= 4 and f[0].startswith('0x'):
            out[f[1]] = {'crc': int(f[0], 16), 'owner': f[2], 'export': f[3]}
    return out


def modvers(path: Path) -> tuple[list[dict], dict]:
    r = run(['modprobe', '--show-modversions', str(path)])
    rows = []
    for line in r['stdout'].splitlines():
        f = line.split()
        if len(f) >= 2 and f[0].startswith('0x'):
            rows.append({'symbol': f[1], 'crc': int(f[0], 16)})
    return rows, r


def modinfo(path: Path) -> dict:
    r = run(['modinfo', str(path)])
    out = {}
    for line in r['stdout'].splitlines():
        if ':' in line:
            k, v = line.split(':', 1)
            out[k.strip()] = v.strip()
    return out


def audit_imports(path: Path, kernel: dict, peer: dict) -> dict:
    rows, rr = modvers(path)
    mismatches, untracked, out_rows = [], [], []
    counts = {'kernel': 0, 'peer': 0, 'untracked': 0}
    for item in rows:
        sym, crc = item['symbol'], item['crc']
        if sym in kernel:
            source, target = 'kernel', kernel[sym]
        elif sym in peer:
            source, target = 'peer', peer[sym]
        else:
            source, target = 'untracked', None
        counts[source] += 1
        row = {'symbol': sym, 'module_crc': f'0x{crc:08x}', 'source': source}
        if target is None:
            row['status'] = 'untracked'
            untracked.append(row.copy())
        else:
            row['target_crc'] = f"0x{target['crc']:08x}"
            row['owner'] = target['owner']
            row['status'] = 'match' if crc == target['crc'] else 'mismatch'
            if row['status'] == 'mismatch':
                mismatches.append(row.copy())
        out_rows.append(row)
    layout = [r for r in out_rows if r['symbol'] == 'module_layout']
    return {
        'modprobe_rc': rr['rc'],
        'total_imports': len(rows),
        'kernel_imports': counts['kernel'],
        'peer_imports': counts['peer'],
        'untracked_count': counts['untracked'],
        'mismatch_count': len(mismatches),
        'mismatches': mismatches,
        'untracked': untracked,
        'module_layout_crc': layout[0]['module_crc'] if layout else None,
        'module_layout_expected': EXPECTED_LAYOUT,
        'module_layout_match': bool(layout and layout[0]['module_crc'] == EXPECTED_LAYOUT),
        'rows': out_rows,
    }


def first_line(text: str, needle: str) -> int | None:
    for n, line in enumerate(text.splitlines(), 1):
        if needle in line:
            return n
    return None


def write_sequence(text: str) -> list[str]:
    pat = re.compile(r'\b(arm_smmu_gr0_write|arm_smmu_gr1_write|arm_smmu_cb_writeq|arm_smmu_cb_write|arm_smmu_writeq|arm_smmu_writel|arm_smmu_write_sme|arm_smmu_write_s2cr|arm_smmu_write_smr)\s*\(')
    return [m.group(1) for m in pat.finditer(text)]


def count_pattern(text: str, pattern: str) -> int:
    return len(re.findall(pattern, text))


def main() -> int:
    for path in [MOD, MOD_ALIAS, S2, PATCH, BASE_SRC, PATCHED_SRC, BUILD_SRC, LOG]:
        if not path.exists():
            raise SystemExit(f'missing required input: {path}')

    kernel = symvers(K / 'Module.symvers')
    peer = symvers(OUT / 'evidence/peer-Module.symvers')
    new_audit = audit_imports(MOD, kernel, peer)
    s2_audit = audit_imports(S2, kernel, peer)

    with (OUT / 'evidence/import-audit.tsv').open('w') as f:
        f.write('symbol\tmodule_crc\tsource\ttarget_crc\towner\tstatus\n')
        for r in new_audit['rows']:
            f.write('\t'.join(str(r.get(x, '')) for x in ['symbol', 'module_crc', 'source', 'target_crc', 'owner', 'status']) + '\n')

    new_syms = {r['symbol']: r['module_crc'] for r in new_audit['rows']}
    s2_syms = {r['symbol']: r['module_crc'] for r in s2_audit['rows']}
    import_diff = []
    for sym in sorted(set(new_syms) | set(s2_syms)):
        if new_syms.get(sym) != s2_syms.get(sym):
            import_diff.append({'symbol': sym, 'new_crc': new_syms.get(sym), 's2_crc': s2_syms.get(sym)})
    with (OUT / 'evidence/import-diff-vs-s2.tsv').open('w') as f:
        f.write('symbol\tnew_crc\ts2_crc\n')
        for r in import_diff:
            f.write(f"{r['symbol']}\t{r['new_crc']}\t{r['s2_crc']}\n")

    src = PATCHED_SRC.read_text()
    baseline = BASE_SRC.read_text()
    patch_text = PATCH.read_text()
    build_src = BUILD_SRC.read_text()
    log_text = LOG.read_text(errors='replace')
    strings = subprocess.run(['strings', str(MOD)], text=True, capture_output=True).stdout
    embedded = {a: (a in strings) for a in ANCHOR_FORMATS}

    linekeys = {}
    for key in [
        'static void fx3smu_log',
        'static void fx3smu_dump_mapping_state',
        'fx3smu_dump_mapping_state(smmu);',
        'event=select idx=%d SMR_BEFORE=0x%08x',
        'ev=alloc_match dev=%.48s',
        'ev=alloc_write dev=%.48s',
        'ev=cb_alloc dev=%.48s',
        'ev=attach_reuse dev=%.48s',
        'ev=attach_write dev=%.48s',
        'if (!(smmu->options & ARM_SMMU_OPT_SKIP_INIT))',
    ]:
        linekeys[key] = first_line(src, key)

    helper_start = src.find('#define FX3SMU_LOG_BUDGET_BYTES')
    helper_end = src.find('/*\n * The width of SMR', helper_start)
    helper_body = src[helper_start:helper_end] if helper_start >= 0 and helper_end > helper_start else ''

    added = [ln[1:] for ln in patch_text.splitlines() if ln.startswith('+') and not ln.startswith('+++')]
    write_seq_same = write_sequence(baseline) == write_sequence(src)
    count_checks = {
        'arm_smmu_gr0_write': count_pattern(baseline, r'arm_smmu_gr0_write\s*\(') == count_pattern(src, r'arm_smmu_gr0_write\s*\('),
        'arm_smmu_gr1_write': count_pattern(baseline, r'arm_smmu_gr1_write\s*\(') == count_pattern(src, r'arm_smmu_gr1_write\s*\('),
        'arm_smmu_cb_write': count_pattern(baseline, r'arm_smmu_cb_writeq?\s*\(') == count_pattern(src, r'arm_smmu_cb_writeq?\s*\('),
        'arm_smmu_write_sme': count_pattern(baseline, r'arm_smmu_write_sme\s*\(') == count_pattern(src, r'arm_smmu_write_sme\s*\('),
        'arm_smmu_write_s2cr': count_pattern(baseline, r'arm_smmu_write_s2cr\s*\(') == count_pattern(src, r'arm_smmu_write_s2cr\s*\('),
        'arm_smmu_write_smr': count_pattern(baseline, r'arm_smmu_write_smr\s*\(') == count_pattern(src, r'arm_smmu_write_smr\s*\('),
        'context_map_bitmap_set': count_pattern(baseline, r'bitmap_set\s*\(\s*smmu->context_map') == count_pattern(src, r'bitmap_set\s*\(\s*smmu->context_map'),
        'pinned_assignments': count_pattern(baseline, r'\.pinned\s*=\s*true') == count_pattern(src, r'\.pinned\s*=\s*true'),
        'smrs_array_refs': count_pattern(baseline, r'smmu->smrs\[') == count_pattern(src, r'smmu->smrs\['),
        's2crs_array_refs': count_pattern(baseline, r'smmu->s2crs\[') == count_pattern(src, r'smmu->s2crs\['),
    }

    # Verify patch application in the evidence area without touching the original source tree.
    apply_root = OUT / 'evidence/apply-check'
    apply_file = apply_root / 'drivers/iommu/arm/arm-smmu/arm-smmu.c'
    apply_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BASE_SRC, apply_file)
    dry = subprocess.run(['patch', '-p1', '--dry-run', '-d', str(apply_root), '-i', str(PATCH)], text=True, capture_output=True)
    apply = subprocess.run(['patch', '-p1', '-s', '-d', str(apply_root), '-i', str(PATCH)], text=True, capture_output=True)
    (OUT / 'evidence/patch-dry-run.txt').write_text(dry.stdout + dry.stderr + f'\nrc={dry.returncode}\n')
    apply_matches = apply_file.read_text() == src

    config_text = (K / '.config').read_text(errors='replace')
    config = {}
    for name in ['MSM_TZ_SMMU', 'ARM_SMMU_SELFTEST', 'ARM_SMMU', 'ARM_SMMU_QCOM', 'ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT', 'QTI_QUIN_GVM']:
        m = re.search(rf'^CONFIG_{name}=(.*)$', config_text, re.M)
        config[name] = m.group(1) if m else 'absent'

    newi, s2i = modinfo(MOD), modinfo(S2)
    checks = {
        'patch_sha256_matches_pin': sha(PATCH) == EXPECTED_PATCH_SHA256,
        'patched_source_sha256_matches_pin': sha(PATCHED_SRC) == EXPECTED_PATCHED_SHA256,
        'build_source_equals_patched_source': build_src == src,
        'patch_dry_run_pass': dry.returncode == 0,
        'patch_apply_matches_patched_source': apply.returncode == 0 and apply_matches,
        'module_layout_0222dd63': new_audit['module_layout_match'],
        'zero_crc_mismatch': new_audit['mismatch_count'] == 0,
        'zero_untracked_imports': new_audit['untracked_count'] == 0,
        'imports_only_add_vscnprintf_vs_s2': len(import_diff) == 1 and import_diff[0]['symbol'] == 'vscnprintf' and import_diff[0]['s2_crc'] is None,
        'vscnprintf_import_crc_matches': any(r['symbol'] == 'vscnprintf' and r['status'] == 'match' for r in new_audit['rows']),
        'vermagic_matches_controlled': newi.get('vermagic') == EXPECTED_VERMAGIC,
        'depends_match_s2': newi.get('depends') == s2i.get('depends'),
        's2_reference_hash_unchanged': sha(S2) == EXPECTED_S2_SHA256,
        'new_module_differs_from_s2': sha(MOD) != sha(S2),
        'module_alias_identical': sha(MOD_ALIAS) == sha(MOD),
        'all_anchor_formats_embedded': all(embedded.values()),
        'fx3_prefixes_embedded': all(x in strings for x in ['FX3SMR', 'FX3SME', 'FX3SMRTEST']),
        'budget_32k_present': 'FX3SMU_LOG_BUDGET_BYTES\t32768' in src,
        'buffer_192_present': 'FX3SMU_LOG_BUF_SIZE\t192' in src,
        'exact_vscnprintf_budget_present': 'len = vscnprintf(buf, sizeof(buf), fmt, args);' in src and 'cost = len + strlen(tag) + 3;' in src,
        'dev_names_bounded': 'dev=%s' not in src and src.count('dev=%.48s') >= 5,
        'dump_call_after_reset_before_test': bool(linekeys['fx3smu_dump_mapping_state(smmu);']) and linekeys['fx3smu_dump_mapping_state(smmu);'] < first_line(src, 'arm_smmu_test_smr_masks(smmu);'),
        'skip_init_gate_preserved': 'if (!(smmu->options & ARM_SMMU_OPT_SKIP_INIT))' in src,
        'write_call_sequence_identical': write_seq_same,
        'write_call_counts_identical': all(count_checks.values()),
        'no_pin_added_in_patch': not any('.pinned' in ln and 'true' in ln for ln in added),
        'no_context_map_mutation_added': not any('bitmap_set' in ln and 'context_map' in ln for ln in added),
        'helper_contains_no_smmu_writes': not re.search(r'arm_smmu_.*write|writel|writeq', helper_body),
        'build_log_has_no_error': not re.search(r'^(?:make|clang|ld\.lld).*\b(?:error|Error)\b', log_text, re.M),
    }

    compact_new = {k: v for k, v in new_audit.items() if k != 'rows'}
    compact_s2 = {k: v for k, v in s2_audit.items() if k != 'rows'}
    artifacts = {
        'module': {'path': str(MOD), 'sha256': sha(MOD), 'size': MOD.stat().st_size, 'vermagic': newi.get('vermagic'), 'depends': newi.get('depends'), 'import_audit': compact_new},
        'module_alias': {'path': str(MOD_ALIAS), 'sha256': sha(MOD_ALIAS), 'size': MOD_ALIAS.stat().st_size},
        's2_reference_module': {'path': str(S2), 'sha256': sha(S2), 'size': S2.stat().st_size, 'vermagic': s2i.get('vermagic'), 'depends': s2i.get('depends'), 'import_audit': compact_s2},
        'patch': {'path': str(PATCH), 'sha256': sha(PATCH), 'size': PATCH.stat().st_size},
        'baseline_source': {'path': str(BASE_SRC), 'sha256': sha(BASE_SRC)},
        'patched_source': {'path': str(PATCHED_SRC), 'sha256': sha(PATCHED_SRC)},
        'build_script': {'path': str(OUT / 'build-arm-smmu.sh'), 'sha256': sha(OUT / 'build-arm-smmu.sh')},
        'patch_generator': {'path': str(OUT / 'builder/make_readonly_log_patch.py'), 'sha256': sha(OUT / 'builder/make_readonly_log_patch.py')},
        'audit_script': {'path': str(OUT / 'builder/audit_readonly.py'), 'sha256': sha(OUT / 'builder/audit_readonly.py')},
        'build_log': {'path': str(LOG), 'sha256': sha(LOG)},
        'kernel_module_symvers': {'path': str(K / 'Module.symvers'), 'sha256': sha(K / 'Module.symvers')},
        'peer_module_symvers': {'path': str(OUT / 'evidence/peer-Module.symvers'), 'sha256': sha(OUT / 'evidence/peer-Module.symvers')},
        'peer_modules_only_symvers': {'path': str(OUT / 'evidence/peer-modules-only.symvers'), 'sha256': sha(OUT / 'evidence/peer-modules-only.symvers')},
    }

    evidence = {
        'task': 'Find X3 SM8250 5.15 arm_smmu read-only handoff logging module',
        'date': '2026-11-30',
        'device_operations_performed': False,
        'git_commits_created': False,
        'workspace': str(OUT),
        'design': {
            'read_only_guarantee': '新增逻辑只读 SMR/S2CR/CBAR/SCTLR 并 printk/dev_info；未实现 handoff pin，未修改 smrs[]/s2crs[]/context_map，未改变既有硬件写调用顺序或写调用计数。',
            'important_boundary': 'arm_smmu_test_smr_masks() 中原有的两次 SMR 写仍按基线保留；本模块只是记录写入前后值，没有屏蔽、重排或新增硬件写。',
            'budget': 'module-global exact FX3-payload budget: 32768 bytes; each emitted line charged by vscnprintf length plus tag overhead; dev_name fields bounded to 48 chars; dev_info device prefix is kernel metadata outside this budget',
            'dump_position': 'arm_smmu_device_reset() after, arm_smmu_test_smr_masks() before',
            'fallback_module_sha256': EXPECTED_S2_SHA256,
        },
        'source_lines': linekeys,
        'config': config,
        'embedded_anchor_formats': embedded,
        'import_diff_vs_s2': import_diff,
        'write_sequence': {
            'baseline_len': len(write_sequence(baseline)),
            'patched_len': len(write_sequence(src)),
            'identical': write_seq_same,
            'count_checks': count_checks,
        },
        'patch_application': {
            'dry_run_rc': dry.returncode,
            'apply_rc': apply.returncode,
            'apply_matches_patched_source': apply_matches,
            'evidence_file': str(OUT / 'evidence/patch-dry-run.txt'),
        },
        'artifacts': artifacts,
        'checks': checks,
        'checks_pass': all(checks.values()),
    }
    (OUT / 'evidence.json').write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({
        'checks_pass': evidence['checks_pass'],
        'failed': [k for k, v in checks.items() if not v],
        'module_sha256': sha(MOD),
        'module_layout': compact_new['module_layout_crc'],
        'imports': compact_new['total_imports'],
        'mismatches': compact_new['mismatch_count'],
        'untracked': compact_new['untracked_count'],
        'import_diff_count_vs_s2': len(import_diff),
    }, indent=2, ensure_ascii=False))
    return 0 if evidence['checks_pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
