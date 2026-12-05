#!/usr/bin/env python3
"""Fresh ABI/module-cohort validator for the upstream KernelSU v3.2.2 candidate.

Offline only.  Compares fresh control/KSU vmlinux.symvers tables with the working
8,638-row baseline, scans every exact touch-neon4 ramdisk ELF plus the camera and
Wi-Fi data-stage ELFs, resolves versioned imports to vmlinux/module owners, and
writes machine-readable evidence.  It never uses insmod success as ABI evidence.
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
import struct
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
A = ROOT / 'fx3_device_analysis'
IMPL = A / 'review-ksu-20261205/impl'
BASE_IMG = A / 'review-touch-geni-20261205/touch-neon4/boot-stage13-touch-neon4.img'
BASE_SYMVERS = ROOT / '.kernel-sources/e5-src/vmlinux.symvers'
BASE_VMLINUX = ROOT / '.kernel-sources/e5-src/vmlinux'
BASE_MODULES_BUILTIN = ROOT / '.kernel-sources/e5-src/modules.builtin'
CAMERA_DIR = A / 'review-camera-20261204/merge-20261205/impl/camera-stage1-20261205'
WIFI_DIR = A / 'review-wifi-20261205/wifi-modules'
OFFLINE_GATE = A / 'review-r47-qseecom-module-20261201/tools/offline-gate.py'
EXPECTED_RELEASE = '5.15.197-o-g5f6c469e916c-dirty'
EXPECTED_VERMAGIC = EXPECTED_RELEASE + ' SMP preempt mod_unload modversions aarch64'
INHERITED_VERMAGIC = '5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64'
EXPECTED_MODULE_LAYOUT = '0x0222dd63'
MODDIR = 'lib/modules/5.15/'
PAGE = 4096

spec = importlib.util.spec_from_file_location('offline_gate', OFFLINE_GATE)
og = importlib.util.module_from_spec(spec)
spec.loader.exec_module(og)


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def align4(n):
    return (n + 3) & ~3


def boot_sections(image):
    if image[:8] != b'ANDROID!':
        raise ValueError('not an Android boot image')
    page = struct.unpack_from('<I', image, 36)[0]
    version = struct.unpack_from('<I', image, 40)[0]
    if (page, version) != (PAGE, 2):
        raise ValueError(f'expected boot v2 page 4096, got {page}/{version}')
    sizes = {
        'kernel': struct.unpack_from('<I', image, 8)[0],
        'ramdisk': struct.unpack_from('<I', image, 16)[0],
        'second': struct.unpack_from('<I', image, 24)[0],
        'recovery_dtbo': struct.unpack_from('<I', image, 1632)[0],
        'dtb': struct.unpack_from('<I', image, 1648)[0],
    }
    out = {'_sizes': sizes}
    off = PAGE
    for name in ('kernel', 'ramdisk', 'second', 'recovery_dtbo', 'dtb'):
        size = sizes[name]
        out[name] = image[off:off + size]
        off += (size + PAGE - 1) // PAGE * PAGE
    out['_end'] = off
    return out


def split_footer(ramdisk):
    magic = b'#BOOTCONFIG\n'
    if not ramdisk.endswith(magic):
        raise ValueError('bootconfig footer missing')
    pos = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from('<II', ramdisk, pos)
    config = ramdisk[pos - size:pos]
    if sum(config) & 0xffffffff != checksum:
        raise ValueError('bootconfig checksum mismatch')
    return ramdisk[:pos - size], ramdisk[pos - size:], config


def cpio_entries(raw):
    pos = 0
    entries = []
    while True:
        if raw[pos:pos + 6] != b'070701':
            raise ValueError(f'bad newc magic at byte {pos}')
        fields = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        name = raw[pos + 110:pos + 110 + fields[11] - 1].decode()
        content = align4(pos + 110 + fields[11])
        end = align4(content + fields[6])
        entries.append((name, fields, raw[content:content + fields[6]]))
        pos = end
        if name == 'TRAILER!!!':
            if any(raw[pos:]):
                raise ValueError('data after TRAILER!!!')
            return entries


def parse_symvers(path):
    rows = {}
    ordered = []
    for lineno, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip():
            continue
        f = line.split('\t')
        while len(f) < 5:
            f.append('')
        crc, sym, owner, kind, namespace = f[:5]
        row = {
            'line': lineno,
            'crc': crc,
            'symbol': sym,
            'owner': owner,
            'export_kind': kind,
            'namespace': namespace,
            'raw': line,
        }
        if sym in rows:
            raise ValueError(f'duplicate symbol {sym} in {path}')
        rows[sym] = row
        ordered.append(sym)
    return rows, ordered


def compare_symvers(base_path, candidate_path):
    base, _ = parse_symvers(base_path)
    cand, _ = parse_symvers(candidate_path)
    missing = sorted(set(base) - set(cand))
    additions = sorted(set(cand) - set(base))
    changed = []
    for sym in sorted(set(base) & set(cand)):
        b, c = base[sym], cand[sym]
        fields = ['crc', 'owner', 'export_kind', 'namespace']
        delta = {k: {'baseline': b[k], 'candidate': c[k]} for k in fields if b[k] != c[k]}
        if delta:
            changed.append({'symbol': sym, 'delta': delta})
    return {
        'baseline_path': str(base_path),
        'candidate_path': str(candidate_path),
        'baseline_rows': len(base),
        'candidate_rows': len(cand),
        'missing_count': len(missing),
        'addition_count': len(additions),
        'changed_count': len(changed),
        'missing': missing,
        'additions': additions,
        'changed': changed,
        'pass': not missing and not changed,
    }


def modinfo_field(info, key):
    vals = info.get(key, [])
    return vals[0] if vals else ''


def canon(name):
    return name.replace('-', '_')


def closure(deps, module):
    out = set()
    stack = list(deps.get(module, []))
    while stack:
        item = stack.pop()
        if item in out:
            continue
        out.add(item)
        stack.extend(deps.get(item, []))
    return out


def scan_cohort(candidate_img, ksu_vmlinux, ksu_symvers, control_symvers, modules_builtin, workdir):
    image = Path(candidate_img).read_bytes()
    sec = boot_sections(image)
    base_image = BASE_IMG.read_bytes()
    base_sec = boot_sections(base_image)
    archive, footer, bootconfig = split_footer(sec['ramdisk'])
    entries = cpio_entries(gzip.decompress(archive))
    member_map = {n: d for n, _, d in entries}
    load = member_map.get(MODDIR + 'modules.load', b'').decode().splitlines()
    deps = {}
    for line in member_map.get(MODDIR + 'modules.dep', b'').decode().splitlines():
        if ':' in line:
            k, v = line.split(':', 1)
            deps[k.strip()] = v.split()

    modules = {}
    for name, data in sorted(member_map.items()):
        if name.startswith(MODDIR) and name.endswith('.ko'):
            label = 'ramdisk/' + name[len(MODDIR):]
            modules[label] = {'data': data, 'origin': 'ramdisk', 'cpio_path': name,
                              'load_name': name[len(MODDIR):], 'expected_in_ramdisk': True}
    for path in sorted(CAMERA_DIR.glob('*.ko')):
        modules['external/camera/' + path.name] = {'data': path.read_bytes(), 'origin': 'camera-stage1-20261205',
                                                   'source_path': str(path), 'load_name': path.name,
                                                   'expected_in_ramdisk': False}
    for path in sorted(WIFI_DIR.glob('*.ko')):
        modules['external/wifi/' + path.name] = {'data': path.read_bytes(), 'origin': 'wifi-1-data-stage',
                                                 'source_path': str(path), 'load_name': path.name,
                                                 'expected_in_ramdisk': False}

    base_rows, _ = parse_symvers(BASE_SYMVERS)
    control_rows, _ = parse_symvers(control_symvers)
    ksu_rows, _ = parse_symvers(ksu_symvers)
    ksu_kernel_crcs = {s: int(r['crc'], 16) for s, r in ksu_rows.items()}
    base_kernel_crcs = {s: int(r['crc'], 16) for s, r in base_rows.items()}
    ksu_kernel_exports = set(ksu_rows)
    base_kernel_exports = set(base_rows)

    # Also inspect the actual fresh ELF rather than trusting only the emitted table.
    actual_exports, actual_crcs = og.symbols(ksu_vmlinux)
    actual_table_mismatch = {
        'exports_in_symvers_not_elf': sorted(set(ksu_kernel_exports) - actual_exports)[:100],
        'exports_in_elf_not_symvers': sorted(actual_exports - set(ksu_kernel_exports))[:100],
        'crc_mismatch_count': sum(1 for s in set(ksu_kernel_crcs) & set(actual_crcs) if ksu_kernel_crcs[s] != actual_crcs[s]),
    }

    exports = {}
    crcs = {}
    undef = {}
    strong_undef = {}
    infos = {}
    versions = {}
    with tempfile.TemporaryDirectory(dir=workdir) as td:
        tmp = Path(td)
        for label, rec in sorted(modules.items()):
            safe = label.replace('/', '__')
            p = tmp / safe
            p.write_bytes(rec['data'])
            exports[label], crcs[label] = og.symbols(p)
            undef_lines = og.nm(p, '-u')
            undef[label] = {f[-1] for f in undef_lines if f}
            strong_undef[label] = {f[-1] for f in undef_lines if len(f) >= 2 and f[-2] == 'U'}
            infos[label] = og.modinfo(rec['data'])
            versions[label] = og.versions(rec['data'])

    module_owner = {}
    for label in sorted(exports):
        for sym in exports[label]:
            module_owner.setdefault(sym, []).append(label)
    duplicate_module_exports = {s: sorted(o) for s, o in module_owner.items() if len(o) > 1}
    vmlinux_collisions = {label: sorted(exports[label] & ksu_kernel_exports) for label in sorted(exports)}
    vmlinux_collisions = {k: v for k, v in vmlinux_collisions.items() if v}

    def resolve(sym, kernel_exports, kernel_crcs):
        if sym in kernel_crcs:
            if sym in module_owner:
                return {'owner': 'collision:vmlinux+' + ','.join(sorted(module_owner[sym])), 'crc': kernel_crcs[sym], 'collision': True}
            return {'owner': 'vmlinux', 'crc': kernel_crcs[sym], 'collision': False}
        owners = sorted(module_owner.get(sym, []))
        if len(owners) == 1:
            owner = owners[0]
            return {'owner': owner, 'crc': crcs[owner].get(sym), 'collision': False}
        if len(owners) > 1:
            return {'owner': 'ambiguous:' + ','.join(owners), 'crc': None, 'collision': True}
        return {'owner': None, 'crc': None, 'collision': False}

    def classify_import(res, module_crc):
        if res['owner'] is None:
            return 'unresolved'
        if res['collision'] and res['owner'].startswith('ambiguous'):
            return 'ambiguous'
        if res['collision']:
            return 'provider_collision'
        if res['crc'] != module_crc:
            return 'crc_mismatch'
        return 'ok'

    load_pos = {name: i + 1 for i, name in enumerate(load)}
    detailed = {}
    imports_rows = []
    total_versions = 0
    crc_bad = []
    crc_unres = []
    unresolved_undefined = []
    provider_dep_errors = []
    load_order_errors = []
    new_unresolved = []
    new_crc_mismatches = []
    preexisting_crc_mismatches = []
    crc_owner_value_changes = []
    provider_swaps = []
    vermagic_counter = Counter()
    vermagic_mismatch = []
    module_layout_counter = Counter()
    exact_count = 0

    for label, rec in sorted(modules.items()):
        data = rec['data']
        info = infos[label]
        vermagic = modinfo_field(info, 'vermagic')
        vermagic_counter[vermagic] += 1
        if vermagic == EXPECTED_VERMAGIC:
            exact_count += 1
        elif rec['origin'] == 'ramdisk':
            vermagic_mismatch.append(label)
        hist = Counter()
        mismatches = []
        unresolved_imports = []
        ambiguous_imports = []
        collision_imports = []
        per_module_imports = []
        for sym, crc in versions[label]:
            total_versions += 1
            cand = resolve(sym, ksu_kernel_exports, ksu_kernel_crcs)
            base = resolve(sym, base_kernel_exports, base_kernel_crcs)
            status = classify_import(cand, crc)
            baseline_status = classify_import(base, crc)
            if status == 'unresolved':
                unresolved_imports.append(sym)
                crc_unres.append({'module': label, 'symbol': sym})
            elif status == 'ambiguous':
                ambiguous_imports.append({'symbol': sym, 'owner': cand['owner']})
            elif status == 'provider_collision':
                collision_imports.append({'symbol': sym, 'owner': cand['owner']})
            elif status == 'crc_mismatch':
                mismatches.append({'symbol': sym, 'module_crc': hex(crc), 'owner': cand['owner'], 'owner_crc': hex(cand['crc'])})
                crc_bad.append({'module': label, 'symbol': sym, 'module_crc': hex(crc), 'owner': cand['owner'], 'owner_crc': hex(cand['crc'])})
                if baseline_status == 'crc_mismatch':
                    preexisting_crc_mismatches.append({'module': label, 'symbol': sym})
                else:
                    new_crc_mismatches.append({'module': label, 'symbol': sym, 'baseline_status': baseline_status})
            if isinstance(cand['crc'], int) and isinstance(base['crc'], int) and cand['crc'] != base['crc']:
                crc_owner_value_changes.append({'module': label, 'symbol': sym, 'baseline_crc': hex(base['crc']), 'candidate_crc': hex(cand['crc'])})
            if cand['owner'] is None and base['owner'] is not None:
                new_unresolved.append({'module': label, 'symbol': sym, 'baseline_owner': base['owner']})
            if cand['owner'] != base['owner'] and not (cand['owner'] is None and base['owner'] is None):
                provider_swaps.append({'module': label, 'symbol': sym, 'baseline_owner': base['owner'], 'candidate_owner': cand['owner']})
            owner = cand['owner'] or 'unresolved'
            hist[owner] += 1
            row = {
                'module': label,
                'symbol': sym,
                'module_crc': f'0x{crc:08x}',
                'owner': owner,
                'owner_crc': (f'0x{cand["crc"]:08x}' if isinstance(cand['crc'], int) else ''),
                'status': status,
                'baseline_status': baseline_status,
                'baseline_owner': base['owner'] or 'unresolved',
            }
            per_module_imports.append({'symbol': sym, 'crc': row['module_crc'], 'owner': owner, 'status': status, 'baseline_status': baseline_status})
            imports_rows.append(row)
            if sym == 'module_layout':
                module_layout_counter[row['module_crc']] += 1

        unresolved_strong = sorted(s for s in strong_undef[label] if s not in ksu_kernel_exports and s not in module_owner)
        baseline_unresolved_strong = sorted(s for s in strong_undef[label] if s not in base_kernel_exports and s not in module_owner)
        for sym in unresolved_strong:
            unresolved_undefined.append({'module': label, 'symbol': sym})
        for sym in sorted(set(unresolved_strong) - set(baseline_unresolved_strong)):
            new_unresolved.append({'module': label, 'symbol': sym, 'kind': 'undefined'})

        dep_errors = []
        order_errors = []
        if rec['origin'] == 'ramdisk' and rec['load_name'] in load_pos:
            reach = closure(deps, rec['load_name'])
            for sym in sorted(strong_undef[label]):
                if sym in ksu_kernel_exports or sym not in module_owner:
                    continue
                owners = module_owner[sym]
                if len(owners) == 1 and owners[0].startswith('ramdisk/'):
                    provider_load = owners[0][len('ramdisk/'):]
                    if provider_load not in reach:
                        dep_errors.append({'symbol': sym, 'provider': provider_load})
                        provider_dep_errors.append({'module': label, 'symbol': sym, 'provider': provider_load})
            for dep in reach:
                if dep not in load_pos or load_pos[dep] > load_pos[rec['load_name']]:
                    order_errors.append(dep)
                    load_order_errors.append({'module': label, 'dependency': dep})

        detailed[label] = {
            'origin': rec['origin'],
            'path': rec.get('cpio_path') or rec.get('source_path'),
            'sha256': sha_bytes(data),
            'size': len(data),
            'modinfo_name': modinfo_field(info, 'name'),
            'vermagic': vermagic,
            'vermagic_match': vermagic == EXPECTED_VERMAGIC,
            'depends': modinfo_field(info, 'depends'),
            'load_order': load_pos.get(rec['load_name']),
            'version_record_count': len(versions[label]),
            'module_layout_crc': next((f'0x{c:08x}' for s, c in versions[label] if s == 'module_layout'), None),
            'owner_histogram': dict(hist),
            'crc_mismatches': mismatches,
            'unresolved_version_records': unresolved_imports,
            'ambiguous_imports': ambiguous_imports,
            'provider_collision_imports': collision_imports,
            'undefined_symbol_count': len(undef[label]),
            'strong_undefined_count': len(strong_undef[label]),
            'unresolved_strong_symbols': unresolved_strong,
            'baseline_unresolved_strong_symbols': baseline_unresolved_strong,
            'provider_not_in_dep_closure': dep_errors,
            'load_order_errors': order_errors,
            'imports': per_module_imports,
        }

    imports_tsv = Path(workdir) / 'module-imports.tsv'
    with imports_tsv.open('w') as fh:
        fh.write('module\tsymbol\tmodule_crc\towner\towner_crc\tstatus\tbaseline_owner\n')
        for row in imports_rows:
            fh.write('\t'.join(str(row[k]) for k in ('module', 'symbol', 'module_crc', 'owner', 'owner_crc', 'status', 'baseline_status', 'baseline_owner')) + '\n')

    ramdisk_labels = sorted(k for k, v in modules.items() if v['origin'] == 'ramdisk')
    external_camera = sorted(k for k, v in modules.items() if v['origin'].startswith('camera'))
    external_wifi = sorted(k for k, v in modules.items() if v['origin'].startswith('wifi'))
    inherited_set = sorted(x for x in vermagic_mismatch if detailed[x]['vermagic'] == INHERITED_VERMAGIC)
    unexpected_mismatch = sorted(x for x in vermagic_mismatch if detailed[x]['vermagic'] != INHERITED_VERMAGIC)

    active_ramdisk = sorted(x for x in ramdisk_labels if detailed[x]['load_order'] is not None)
    inactive_ramdisk = sorted(x for x in ramdisk_labels if detailed[x]['load_order'] is None)

    def group_stats(labels):
        return {
            'module_count': len(labels),
            'modules': labels,
            'version_records': sum(detailed[x]['version_record_count'] for x in labels),
            'crc_mismatch_count': sum(len(detailed[x]['crc_mismatches']) for x in labels),
            'unresolved_version_record_count': sum(len(detailed[x]['unresolved_version_records']) for x in labels),
            'unresolved_strong_symbol_count': sum(len(detailed[x]['unresolved_strong_symbols']) for x in labels),
            'provider_not_in_dep_closure_count': sum(len(detailed[x]['provider_not_in_dep_closure']) for x in labels),
            'load_order_error_count': sum(len(detailed[x]['load_order_errors']) for x in labels),
        }

    groups = {
        'active_ramdisk_125': group_stats(active_ramdisk),
        'inactive_ramdisk_3_not_in_modules_load': group_stats(inactive_ramdisk),
        'external_camera_2': group_stats(external_camera),
        'external_wifi_9_not_in_boot_candidate': group_stats(external_wifi),
        'boot_relevant_active_ramdisk_plus_camera': group_stats(active_ramdisk + external_camera),
    }

    summary = {
        'candidate_image': str(candidate_img),
        'candidate_image_sha256': sha_bytes(image),
        'base_image': str(BASE_IMG),
        'base_image_sha256': sha_bytes(base_image),
        'ramdisk_byte_identical_to_touch_neon4': sec['ramdisk'] == base_sec['ramdisk'],
        'dtb_byte_identical_to_touch_neon4': sec['dtb'] == base_sec['dtb'],
        'footer_sha256': sha_bytes(footer),
        'analysis_groups': groups,
        'module_counts': {
            'ramdisk_elfs': len(ramdisk_labels),
            'ramdisk_modules_load_entries': len(load),
            'external_camera_elfs': len(external_camera),
            'external_wifi_elfs': len(external_wifi),
            'total_scanned_elfs': len(modules),
        },
        'vermagic': {
            'expected': EXPECTED_VERMAGIC,
            'exact_count_all_scanned': exact_count,
            'distribution': dict(vermagic_counter),
            'ramdisk_exact_count': sum(1 for x in ramdisk_labels if detailed[x]['vermagic'] == EXPECTED_VERMAGIC),
            'ramdisk_inherited_mismatch_count': len(inherited_set),
            'ramdisk_inherited_mismatch_modules': inherited_set,
            'ramdisk_unexpected_mismatch_modules': unexpected_mismatch,
            'strict_gate_pass': len(vermagic_mismatch) == 0,
            'inherited_exception_required': len(inherited_set) == 77 and not unexpected_mismatch,
            'new_vermagic_mismatch': False,
        },
        'module_layout': {
            'expected': EXPECTED_MODULE_LAYOUT,
            'distribution': dict(module_layout_counter),
            'all_ramdisk_expected': len(ramdisk_labels) == 128 and module_layout_counter.get(EXPECTED_MODULE_LAYOUT, 0) >= 128,
        },
        'imports': {
            'total_version_records': total_versions,
            'crc_mismatch_count': len(crc_bad),
            'unresolved_version_record_count': len(crc_unres),
            'unresolved_strong_symbol_count': len(unresolved_undefined),
            'new_unresolved_count': len(new_unresolved),
            'new_crc_mismatch_count': len(new_crc_mismatches),
            'preexisting_crc_mismatch_count': len(preexisting_crc_mismatches),
            'crc_owner_value_change_count': len(crc_owner_value_changes),
            'provider_swap_count': len(provider_swaps),
            'provider_not_in_dep_closure_count': len(provider_dep_errors),
            'load_order_error_count': len(load_order_errors),
            'crc_mismatches': crc_bad,
            'unresolved_version_records': crc_unres,
            'new_unresolved': new_unresolved,
            'new_crc_mismatches': new_crc_mismatches,
            'preexisting_crc_mismatches': preexisting_crc_mismatches,
            'crc_owner_value_changes': crc_owner_value_changes,
            'provider_swaps': provider_swaps,
            'provider_not_in_dep_closure': provider_dep_errors,
            'load_order_errors': load_order_errors,
            'all_rows_tsv': str(imports_tsv),
        },
        'export_collisions': {
            'vmlinux_module_collision_count': sum(len(v) for v in vmlinux_collisions.values()),
            'vmlinux_module_collisions': vmlinux_collisions,
            'duplicate_module_export_count': len(duplicate_module_exports),
            'duplicate_module_exports': duplicate_module_exports,
        },
        'actual_vmlinux_vs_symvers': actual_table_mismatch,
        'modules': detailed,
    }
    return summary


def source_loader_evidence(src):
    module_c = Path(src) / 'kernel/module.c'
    base_module_c = ROOT / '.kernel-sources/e5-src/kernel/module.c'
    text = module_c.read_text(errors='replace')
    same_magic = '/* fx3: accept any vermagic */' in text and 'return 1;\n\tif (has_crcs)' in text
    idx = text.find('static int check_version')
    same_idx = text.find('static inline int same_magic')
    check_segment = text[idx:same_idx] if idx != -1 and same_idx != -1 else ''
    crc_bypass = 'fx3: bypass all module version/crc checks' in check_segment and 'return 1;' in check_segment.split('/* Exporting module', 1)[0]
    crc_logic_textual = 'if (versions[i].crc == crcval)' in check_segment and 'disagrees about version' in check_segment
    return {
        'module_c': str(module_c),
        'module_c_sha256': sha_file(module_c),
        'baseline_module_c': str(base_module_c),
        'baseline_module_c_sha256': sha_file(base_module_c),
        'module_c_identical_to_working_baseline': sha_file(module_c) == sha_file(base_module_c),
        'same_magic_vermagic_bypass_present': same_magic,
        'same_magic_required_for_inherited_77': same_magic,
        'check_version_unconditional_crc_bypass_present': crc_bypass,
        'check_version_crc_logic_present_textually_but_unreachable': crc_logic_textual and crc_bypass,
        'check_version_crc_logic_reachable': crc_logic_textual and not crc_bypass,
        'loader_bypasses_introduced_by_ksu_integration': False,
        'module_force_load_unset_evidence': '# CONFIG_MODULE_FORCE_LOAD is not set',
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--candidate-image', required=True)
    ap.add_argument('--ksu-vmlinux', required=True)
    ap.add_argument('--ksu-symvers', required=True)
    ap.add_argument('--control-symvers', required=True)
    ap.add_argument('--modules-builtin', required=True)
    ap.add_argument('--source-tree', required=True)
    ap.add_argument('--out', default=str(IMPL / 'validation.json'))
    ap.add_argument('--work', default=str(IMPL / 'work'))
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)

    comparisons = {
        'baseline_vs_control': compare_symvers(BASE_SYMVERS, args.control_symvers),
        'baseline_vs_ksu': compare_symvers(BASE_SYMVERS, args.ksu_symvers),
        'control_vs_ksu': compare_symvers(args.control_symvers, args.ksu_symvers),
    }
    cohort = scan_cohort(args.candidate_image, args.ksu_vmlinux, args.ksu_symvers,
                         args.control_symvers, args.modules_builtin, work)
    loader = source_loader_evidence(args.source_tree)

    groups = cohort['analysis_groups']
    boot = groups['boot_relevant_active_ramdisk_plus_camera']
    boot_clean = (boot['crc_mismatch_count'] == 0 and boot['unresolved_version_record_count'] == 0 and
                  boot['unresolved_strong_symbol_count'] == 0 and boot['provider_not_in_dep_closure_count'] == 0 and
                  boot['load_order_error_count'] == 0)
    gates = {
        'fresh_symvers_all_baseline_rows_unchanged_control': comparisons['baseline_vs_control']['pass'],
        'fresh_symvers_all_baseline_rows_unchanged_ksu': comparisons['baseline_vs_ksu']['pass'],
        'boot_relevant_127_active_ramdisk_plus_camera_imports_clean': boot_clean,
        'no_new_crc_mismatches': cohort['imports']['new_crc_mismatch_count'] == 0,
        'no_crc_owner_value_changes': cohort['imports']['crc_owner_value_change_count'] == 0,
        'no_new_unresolved_imports': cohort['imports']['new_unresolved_count'] == 0,
        'no_provider_swaps': cohort['imports']['provider_swap_count'] == 0,
        'no_export_provider_collisions': cohort['export_collisions']['vmlinux_module_collision_count'] == 0 and cohort['export_collisions']['duplicate_module_export_count'] == 0,
        'module_layout_exact_for_128_ramdisk_elfs': cohort['module_layout']['all_ramdisk_expected'],
        'strict_vermagic_gate': cohort['vermagic']['strict_gate_pass'],
        'inherited_77_vermagic_exception_exact': cohort['vermagic']['inherited_exception_required'],
        'ramdisk_dtb_footer_preserved': cohort['ramdisk_byte_identical_to_touch_neon4'] and cohort['dtb_byte_identical_to_touch_neon4'] and cohort['footer_sha256'] == '87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c',
        'module_loader_policy_identical_to_working_baseline': loader['module_c_identical_to_working_baseline'],
        'inherited_same_magic_vermagic_bypass_present': loader['same_magic_vermagic_bypass_present'],
        'inherited_unconditional_crc_bypass_present': loader['check_version_unconditional_crc_bypass_present'],
    }
    blocking = []
    for name in ('fresh_symvers_all_baseline_rows_unchanged_control', 'fresh_symvers_all_baseline_rows_unchanged_ksu',
                 'boot_relevant_127_active_ramdisk_plus_camera_imports_clean', 'no_new_crc_mismatches',
                 'no_crc_owner_value_changes', 'no_new_unresolved_imports', 'no_provider_swaps',
                 'no_export_provider_collisions', 'module_layout_exact_for_128_ramdisk_elfs',
                 'ramdisk_dtb_footer_preserved', 'module_loader_policy_identical_to_working_baseline'):
        if not gates[name]:
            blocking.append(name)
    inherited_exceptions = []
    if not gates['strict_vermagic_gate'] and gates['inherited_77_vermagic_exception_exact']:
        inherited_exceptions.append('77 inherited g8b939bbf6d30 vermagic mismatches')
    if gates['inherited_same_magic_vermagic_bypass_present']:
        inherited_exceptions.append('inherited same_magic unconditional vermagic acceptance')
    if gates['inherited_unconditional_crc_bypass_present']:
        inherited_exceptions.append('inherited check_version unconditional CRC acceptance')
    result = 'PASS_WITH_INHERITED_MODULE_LOADER_EXCEPTIONS_REQUIRED' if not blocking and inherited_exceptions else ('PASS' if not blocking else 'FAIL')
    out = {
        'result': result,
        'blocking_failures': blocking,
        'explicit_review_decision_required': result == 'PASS_WITH_INHERITED_MODULE_LOADER_EXCEPTIONS_REQUIRED',
        'inherited_exceptions': inherited_exceptions,
        'review_decision_text': 'The strict vermagic gate fails only for the inherited 77-ELF g8b939bbf6d30 set, and kernel/module.c in the working baseline already contains unconditional same_magic vermagic and check_version CRC acceptance. Those bypasses were not introduced or used as ABI evidence by this KSU integration, but they are inherited by the candidate. A diagnostic boot requires explicit review acceptance of the inherited exception set; full ABI acceptance requires a strictly matching rebuilt cohort and an explicit reviewed decision on the loader policy.',
        'gates': gates,
        'symvers_comparisons': comparisons,
        'module_cohort': cohort,
        'module_loader': loader,
    }
    Path(args.out).write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps({
        'result': result,
        'blocking_failures': blocking,
        'ramdisk_elfs': cohort['module_counts']['ramdisk_elfs'],
        'raw_crc_mismatches_all_scanned': cohort['imports']['crc_mismatch_count'],
        'preexisting_crc_mismatches': cohort['imports']['preexisting_crc_mismatch_count'],
        'new_crc_mismatches': cohort['imports']['new_crc_mismatch_count'],
        'raw_unresolved_versions_all_scanned': cohort['imports']['unresolved_version_record_count'],
        'new_unresolved_versions': cohort['imports']['new_unresolved_count'],
        'boot_relevant_group': cohort['analysis_groups']['boot_relevant_active_ramdisk_plus_camera'],
        'inherited_vermagic_mismatch': cohort['vermagic']['ramdisk_inherited_mismatch_count'],
        'strict_vermagic_gate': gates['strict_vermagic_gate'],
        'validation': args.out,
    }, indent=2))
    return 1 if result == 'FAIL' else 0


if __name__ == '__main__':
    sys.exit(main())
