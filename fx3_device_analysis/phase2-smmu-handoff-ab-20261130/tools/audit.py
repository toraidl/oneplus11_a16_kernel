#!/usr/bin/env python3
"""Static audit for the phase2-smmu-handoff-ab single-variable boot image."""
import gzip
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
OUT = TASK / 'candidate'
EV = OUT / 'evidence'
LOG = OUT / 'logs'
TMP = TASK / 'tmp' / 'audit-modules'
A = TASK.parent
R3 = A / 'phase2-icc-r3-20261130' / 'candidate'
NEW_MODULE = A / 'smmu-handoff-20261130' / 'module' / 'arm_smmu.ko'
NEW_MODULE_ALIAS = A / 'smmu-handoff-20261130' / 'module' / 'arm_smmu.handoff.ko'
HANDOFF_PATCH = A / 'smmu-handoff-20261130' / 'patch' / 'arm-smmu-handoff-scan.patch'
S2_REF = A / 'arm_smmu-breadcrumb-20261129' / 'kernel' / 'drivers' / 'iommu' / 'arm' / 'arm-smmu' / 'arm_smmu.ko'
KERNEL_SYMVERS = A / 'arm_smmu-breadcrumb-20261129' / 'kernel' / 'Module.symvers'
PEER_SYMVERS = A / 'adc5-channel-repair-20261129' / 'build' / 'kbuild-out' / 'Module.symvers'

R3_IMAGE_SHA = '2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e'
R3_ARM_SHA = '926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86'
NEW_ARM_SHA = '6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423'
QNOC_QOS_SHA = '473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a'
QNOC_KONA_SHA = 'd21d43b28f740a6720e65c035e89c55297b37b33caeaf54999d6fd91e99e0bae'
TARGET_RELEASE = '5.15.197-o-g5f6c469e916c-dirty'
TARGET_VERMAGIC = TARGET_RELEASE + ' SMP preempt mod_unload modversions aarch64'
TARGET_MODULE_LAYOUT = '0x0222dd63'
ARM = 'modules/arm_smmu.ko'


def sh(b):
    return hashlib.sha256(b).hexdigest()


def sha(p):
    return sh(Path(p).read_bytes())


def parse_newc(data):
    rows = []
    off = 0
    while off + 110 <= len(data):
        h = data[off:off + 110]
        if h[:6] != b'070701':
            raise ValueError(f'bad newc magic at {off}')
        f = [int(h[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        ns, sz = f[11], f[6]
        no = off + 110
        name = data[no:no + ns - 1].decode()
        fo = (no + ns + 3) & ~3
        end = fo + sz
        rows.append({'name': name, 'fields': f, 'data': data[fo:end], 'trailer': name == 'TRAILER!!!'})
        if rows[-1]['trailer']:
            break
        off = (end + 3) & ~3
    return rows


def symvers(p):
    d = {}
    for line in Path(p).read_text().splitlines():
        x = line.split()
        if len(x) >= 4:
            d[x[1]] = {'crc': int(x[0], 16), 'owner': x[2], 'export': x[3]}
    return d


def modvers(p):
    r = subprocess.run(['modprobe', '--dump-modversions', str(p)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f'modprobe --dump-modversions failed for {p}: {r.stderr}')
    return {x[1]: int(x[0], 16) for x in (line.split() for line in r.stdout.splitlines()) if len(x) == 2}


def modinfo(p):
    r = subprocess.run(['modinfo', str(p)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f'modinfo failed for {p}: {r.stderr}')
    out = {}
    for line in r.stdout.splitlines():
        if ':' in line:
            k, v = line.split(':', 1)
            out[k.strip()] = v.strip()
    return out


def boot_segments(blob):
    page = struct.unpack_from('<I', blob, 36)[0]
    ks = struct.unpack_from('<I', blob, 8)[0]
    rs = struct.unpack_from('<I', blob, 16)[0]
    ds = struct.unpack_from('<I', blob, 1648)[0]

    def padn(n):
        return (n + page - 1) // page * page

    ko = page
    ro = ko + padn(ks)
    do = ro + padn(rs)
    return {
        'page': page,
        'kernel_size': ks,
        'ramdisk_size': rs,
        'dtb_size': ds,
        'kernel_offset': ko,
        'ramdisk_offset': ro,
        'dtb_offset': do,
        'kernel': blob[ko:ko + ks],
        'ramdisk': blob[ro:ro + rs],
        'dtb': blob[do:do + ds],
    }


def header_without_ramdisk_size(blob):
    h = bytearray(blob[:1660])
    h[16:20] = b'\0\0\0\0'
    return bytes(h)


def mode_of(row):
    return row['fields'][1]


def fields_without_size(row):
    f = list(row['fields'])
    f[6] = 0
    return f


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + '\n')


def owner_counts(mv, kern, peer):
    counts = {'kernel': 0, 'peer': 0, 'untracked': 0}
    mismatches = []
    untracked = []
    rows = []
    for sym, crc in sorted(mv.items()):
        if sym in kern:
            src = 'kernel'
            target = kern[sym]
        elif sym in peer:
            src = 'peer'
            target = peer[sym]
        else:
            src = 'untracked'
            target = None
        counts[src] += 1
        row = {
            'symbol': sym,
            'module_crc': f'0x{crc:08x}',
            'source': src,
        }
        if target is None:
            row['status'] = 'untracked'
            untracked.append(sym)
        else:
            row['target_crc'] = f"0x{target['crc']:08x}"
            row['owner'] = target['owner']
            row['status'] = 'match' if crc == target['crc'] else 'mismatch'
            if row['status'] == 'mismatch':
                mismatches.append(row.copy())
        rows.append(row)
    return counts, mismatches, untracked, rows


def main():
    EV.mkdir(parents=True, exist_ok=True)
    LOG.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    checks = {}
    image = OUT / 'phase2-smmu-handoff-ab.img'
    blob = image.read_bytes()
    r3blob = (R3 / 'phase2-icc-r3.img').read_bytes()

    # Android boot image v2 layout and segment hashes.
    seg = boot_segments(blob)
    r3seg = boot_segments(r3blob)
    hv = struct.unpack_from('<I', blob, 40)[0]
    checks['boot_magic'] = blob[:8] == b'ANDROID!'
    checks['boot_header_v2_page4096'] = seg['page'] == 4096 and hv == 2
    checks['boot_header_equal_r3_except_ramdisk_size'] = header_without_ramdisk_size(blob) == header_without_ramdisk_size(r3blob)
    checks['sizes_match_files'] = (
        seg['kernel_size'] == (OUT / 'kernel.Image').stat().st_size and
        seg['ramdisk_size'] == (OUT / 'initramfs-kcap.cpio.gz').stat().st_size and
        seg['dtb_size'] == (OUT / 'dtb-v3e.dtb').stat().st_size)
    checks['kernel_segment_hash'] = sh(seg['kernel']) == sha(OUT / 'kernel.Image')
    checks['ramdisk_segment_hash'] = sh(seg['ramdisk']) == sha(OUT / 'initramfs-kcap.cpio.gz')
    checks['dtb_segment_hash'] = sh(seg['dtb']) == sha(OUT / 'dtb-v3e.dtb')
    checks['gzip_header_mtime_zero'] = (OUT / 'initramfs-kcap.cpio.gz').read_bytes()[4:8] == b'\0\0\0\0'


    boot_hashes = {
        'header_version': hv,
        'page_size': seg['page'],
        'kernel': {
            'offset': seg['kernel_offset'], 'size': seg['kernel_size'],
            'sha256': sh(seg['kernel']), 'file_sha256': sha(OUT / 'kernel.Image'),
            'equal_file': sh(seg['kernel']) == sha(OUT / 'kernel.Image'),
            'r3_segment_sha256': sh(r3seg['kernel']), 'equal_r3_segment': seg['kernel'] == r3seg['kernel'],
        },
        'ramdisk': {
            'offset': seg['ramdisk_offset'], 'size': seg['ramdisk_size'],
            'sha256': sh(seg['ramdisk']), 'file_sha256': sha(OUT / 'initramfs-kcap.cpio.gz'),
            'equal_file': sh(seg['ramdisk']) == sha(OUT / 'initramfs-kcap.cpio.gz'),
            'r3_segment_sha256': sh(r3seg['ramdisk']), 'equal_r3_segment': seg['ramdisk'] == r3seg['ramdisk'],
        },
        'dtb': {
            'offset': seg['dtb_offset'], 'size': seg['dtb_size'],
            'sha256': sh(seg['dtb']), 'file_sha256': sha(OUT / 'dtb-v3e.dtb'),
            'equal_file': sh(seg['dtb']) == sha(OUT / 'dtb-v3e.dtb'),
            'r3_segment_sha256': sh(r3seg['dtb']), 'equal_r3_segment': seg['dtb'] == r3seg['dtb'],
        },
    }
    write_json(EV / 'boot-segment-hashes.json', boot_hashes)

    # Byte equality with the pinned R3 inputs.
    checks['r3_image_hash_confirmed'] = sha(R3 / 'phase2-icc-r3.img') == R3_IMAGE_SHA
    checks['kernel_bytes_equal_r3'] = (OUT / 'kernel.Image').read_bytes() == (R3 / 'kernel.Image').read_bytes()
    checks['dtb_bytes_equal_r3'] = (OUT / 'dtb-v3e.dtb').read_bytes() == (R3 / 'dtb-v3e.dtb').read_bytes()
    checks['cmdline_bytes_equal_r3'] = (OUT / 'cmdline.txt').read_bytes() == (R3 / 'cmdline.txt').read_bytes()
    checks['init_binary_bytes_equal_r3'] = (OUT / 'init_kexecfull').read_bytes() == (R3 / 'init_kexecfull').read_bytes()
    checks['init_source_bytes_equal_r3'] = (OUT / 'init_kexecfull.c').read_bytes() == (R3 / 'init_kexecfull.c').read_bytes()
    checks['modules_dep_bytes_equal_r3'] = (OUT / 'modules.dep').read_bytes() == (R3 / 'modules.dep').read_bytes()
    checks['kernel_boot_segment_equal_r3'] = seg['kernel'] == r3seg['kernel']
    checks['dtb_boot_segment_equal_r3'] = seg['dtb'] == r3seg['dtb']

    # Initramfs comparison: same entries/order/metadata, exactly one payload change.
    rows3 = parse_newc((R3 / 'initramfs-kcap.cpio').read_bytes())
    rowsn = parse_newc((OUT / 'initramfs-kcap.cpio').read_bytes())
    names3 = [r['name'] for r in rows3]
    namesn = [r['name'] for r in rowsn]
    checks['cpio_entry_order_equal_r3'] = names3 == namesn
    checks['cpio_paths_equal_r3'] = sorted(names3) == sorted(namesn)
    changed = []
    metadata_bad = []
    mode_bad = []
    if names3 == namesn:
        for a, b in zip(rows3, rowsn):
            if a['data'] != b['data']:
                changed.append(a['name'])
            if mode_of(a) != mode_of(b):
                mode_bad.append(a['name'])
            if a['name'] == ARM:
                if fields_without_size(a) != fields_without_size(b):
                    metadata_bad.append(a['name'])
            elif a['fields'] != b['fields']:
                metadata_bad.append(a['name'])
    checks['cpio_modes_equal_r3'] = not mode_bad
    checks['cpio_metadata_equal_except_arm_size'] = not metadata_bad
    checks['cpio_only_arm_smmu_payload_changed'] = changed == [ARM]
    checks['cpio_arm_smmu_size_field_updated'] = next(r for r in rowsn if r['name'] == ARM)['fields'][6] == (NEW_MODULE.stat().st_size)

    by3 = {r['name']: r for r in rows3}
    byn = {r['name']: r for r in rowsn}
    checks['init_payload_equal_inside_cpio'] = by3['init']['data'] == byn['init']['data']
    checks['modules_dep_payload_equal_inside_cpio'] = by3['modules/modules.dep']['data'] == byn['modules/modules.dep']['data']

    mods3 = {r['name']: r['data'] for r in rows3 if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    modsn = {r['name']: r['data'] for r in rowsn if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    order3 = [r['name'] for r in rows3 if r['name'].startswith('modules/') and r['name'].endswith('.ko')]
    ordern = [r['name'] for r in rowsn if r['name'].startswith('modules/') and r['name'].endswith('.ko')]
    checks['module_set_equal_r3'] = sorted(mods3) == sorted(modsn)
    checks['module_order_equal_r3'] = order3 == ordern
    checks['module_count_41'] = len(modsn) == 41
    changed_modules = sorted(k for k in modsn if mods3.get(k) != modsn[k])
    unchanged_modules = sorted(k for k in modsn if mods3.get(k) == modsn[k])
    checks['only_arm_smmu_module_hash_changed'] = changed_modules == [ARM] and len(unchanged_modules) == 40
    checks['other_40_module_hashes_equal_r3'] = len(unchanged_modules) == 40 and ARM not in unchanged_modules
    checks['arm_smmu_r3_hash_s2_pin'] = sh(mods3[ARM]) == R3_ARM_SHA
    checks['arm_smmu_hash_new_pin'] = sh(modsn[ARM]) == NEW_ARM_SHA
    checks['no_dwc3_no_pullup'] = 'modules/dwc3-no-pullup.ko' not in modsn
    checks['qnoc_hashes_pinned'] = (
        sh(modsn.get('modules/qnoc-qos.ko', b'')) == QNOC_QOS_SHA and
        sh(modsn.get('modules/qnoc-kona.ko', b'')) == QNOC_KONA_SHA)
    checks['s2_reference_module_unchanged'] = S2_REF.exists() and sha(S2_REF) == R3_ARM_SHA
    checks['new_module_source_hash_pinned'] = sha(NEW_MODULE) == NEW_ARM_SHA
    checks['new_module_alias_identical'] = NEW_MODULE_ALIAS.exists() and sha(NEW_MODULE_ALIAS) == NEW_ARM_SHA

    module_entries = []
    for name in ordern:
        module_entries.append({
            'path': name,
            'name': Path(name).name,
            'r3_sha256': sh(mods3[name]),
            'new_sha256': sh(modsn[name]),
            'r3_size': len(mods3[name]),
            'new_size': len(modsn[name]),
            'changed': mods3[name] != modsn[name],
            'mode_octal': oct(mode_of(byn[name]) & 0o777777),
        })
    module_diff = {
        'baseline': {
            'image': str(R3 / 'phase2-icc-r3.img'),
            'image_sha256': R3_IMAGE_SHA,
        },
        'changed_modules': changed_modules,
        'unchanged_module_count': len(unchanged_modules),
        'module_count': len(modsn),
        'module_order_equal': order3 == ordern,
        'module_set_equal': sorted(mods3) == sorted(modsn),
        'arm_smmu': {
            'r3_sha256': sh(mods3[ARM]),
            'new_sha256': sh(modsn[ARM]),
            'r3_size': len(mods3[ARM]),
            'new_size': len(modsn[ARM]),
            'replacement_source': str(NEW_MODULE),
            's2_fallback_sha256_preserved': R3_ARM_SHA,
        },
        'modules': module_entries,
    }
    write_json(TASK / 'module-diff-vs-r3.json', module_diff)
    write_json(EV / 'module-diff-vs-r3.json', module_diff)

    cpio_diff = {
        'entry_order_equal': names3 == namesn,
        'changed_payload_entries': changed,
        'non_arm_payloads_byte_equal': changed == [ARM],
        'metadata_equal_except_arm_size': not metadata_bad,
        'modes_equal': not mode_bad,
        'metadata_mismatch_entries': metadata_bad,
        'mode_mismatch_entries': mode_bad,
        'module_count': len(modsn),
        'module_names': sorted(Path(x).name for x in modsn),
    }
    write_json(EV / 'cpio-diff-vs-r3.json', cpio_diff)

    # ABI CRC audit.  The checked count excludes module_layout, matching the
    # 2039-import count in the R3 audit.  The handoff module has exactly the
    # same versioned import set as the S2/R3 arm_smmu.ko, so the count remains
    # 2039 for this single-variable image.
    kern = symvers(KERNEL_SYMVERS)
    peer = symvers(PEER_SYMVERS)
    abi = {
        'modules': {},
        'mismatches': 0,
        'untracked': 0,
        'checked': 0,
        'total_modversion_lines': 0,
        'module_layout_counts': {},
    }
    module_tmp = {}
    for name, data in sorted(modsn.items()):
        p = TMP / Path(name).name
        p.write_bytes(data)
        module_tmp[name] = p
        mv = modvers(p)
        bad = []
        unt = []
        non_layout = 0
        for sym, crc in mv.items():
            if sym == 'module_layout':
                continue
            non_layout += 1
            abi['checked'] += 1
            target = None
            if sym in kern:
                target = kern[sym]['crc']
            elif sym in peer:
                target = peer[sym]['crc']
            else:
                unt.append(sym)
            if target is not None and target != crc:
                bad.append([sym, f'0x{crc:08x}', f'0x{target:08x}'])
        ml = mv.get('module_layout', 0)
        mltxt = f'0x{ml:08x}'
        abi['total_modversion_lines'] += len(mv)
        abi['module_layout_counts'][mltxt] = abi['module_layout_counts'].get(mltxt, 0) + 1
        abi['modules'][name] = {
            'imports': len(mv),
            'imports_excluding_module_layout': non_layout,
            'module_layout': mltxt,
            'mismatches': bad,
            'untracked': unt,
        }
        abi['mismatches'] += len(bad)
        abi['untracked'] += len(unt)

    r3arm_tmp = TMP / 'arm_smmu-r3-reference.ko'
    r3arm_tmp.write_bytes(mods3[ARM])
    oldmv = modvers(r3arm_tmp)
    newmv = modvers(module_tmp[ARM])
    added_symbols = sorted(set(newmv) - set(oldmv))
    removed_symbols = sorted(set(oldmv) - set(newmv))
    crc_changed = sorted([s for s in set(newmv) & set(oldmv) if newmv[s] != oldmv[s]])
    arm_non_layout_new = sum(1 for s in newmv if s != 'module_layout')
    arm_non_layout_old = sum(1 for s in oldmv if s != 'module_layout')
    r3_checked = abi['checked'] - arm_non_layout_new + arm_non_layout_old
    abi['arm_smmu_import_delta_vs_r3'] = {
        'added_symbols': added_symbols,
        'removed_symbols': removed_symbols,
        'crc_changed_symbols': crc_changed,
        'r3_checked_imports_excluding_module_layout': r3_checked,
        'new_checked_imports_excluding_module_layout': abi['checked'],
        'delta': abi['checked'] - r3_checked,
        'new_total_modversion_lines': len(newmv),
        's2_total_modversion_lines': len(oldmv),
    }

    checks['abi_zero_mismatch'] = abi['mismatches'] == 0
    checks['abi_zero_untracked'] = abi['untracked'] == 0
    checks['abi_module_layout_0222dd63_all'] = (
        all(m['module_layout'] == TARGET_MODULE_LAYOUT for m in abi['modules'].values()) and
        abi['module_layout_counts'].get(TARGET_MODULE_LAYOUT) == 41)
    checks['abi_r3_baseline_checked_2039'] = r3_checked == 2039
    checks['abi_new_checked_2039_unchanged'] = abi['checked'] == 2039
    checks['abi_arm_imports_identical_to_s2'] = not added_symbols and not removed_symbols and not crc_changed
    checks['arm_modversion_line_count_162_both'] = len(newmv) == 162 and len(oldmv) == 162

    write_json(EV / 'module-abi-audit.json', abi)

    # Focused target-compatibility audit for the replacement module.
    arm_info = modinfo(module_tmp[ARM])
    s2_info = modinfo(r3arm_tmp)
    kernel_bytes = (OUT / 'kernel.Image').read_bytes()
    banner_match = re.search(rb'Linux version 5\.15\.197-o-g5f6c469e916c-dirty \([^\x00\n]+', kernel_bytes)
    kernel_banner = banner_match.group(0).decode('ascii', 'replace') if banner_match else None
    release_occurrences = kernel_bytes.count(TARGET_RELEASE.encode('ascii'))
    new_counts, new_mismatch_rows, new_untracked_rows, new_rows = owner_counts(newmv, kern, peer)
    old_counts, old_mismatch_rows, old_untracked_rows, old_rows = owner_counts(oldmv, kern, peer)
    with (EV / 'arm-smmu-import-audit.tsv').open('w', encoding='utf-8') as f:
        f.write('symbol\tmodule_crc\tsource\ttarget_crc\towner\tstatus\n')
        for row in new_rows:
            f.write('\t'.join(str(row.get(x, '')) for x in ['symbol', 'module_crc', 'source', 'target_crc', 'owner', 'status']) + '\n')

    patch_text = HANDOFF_PATCH.read_text(encoding='utf-8')
    patch_lines = patch_text.splitlines()
    def find_patch_line(token):
        for i, line in enumerate(patch_lines, 1):
            if token in line:
                return i
        return None
    patch_evidence_lines = {
        'skip_pinned_write': find_patch_line('if (!smmu->s2crs[idx].pinned)'),
        'scan_function': find_patch_line('static int arm_smmu_scan_handoff_hw'),
        'smr_read': find_patch_line('raw_smr = arm_smmu_gr0_read'),
        's2cr_read': find_patch_line('raw_s2cr = arm_smmu_gr0_read'),
        'exids_decode': find_patch_line('ARM_SMMU_S2CR_EXIDVALID'),
        'valid_decode': find_patch_line('raw_smr & ARM_SMMU_SMR_VALID'),
        'cb_bounds': find_patch_line('s2cr.cbndx < smmu->num_context_banks'),
        'bitmap_set': find_patch_line('bitmap_set(smmu->context_map'),
        'per_entry_log': find_patch_line('handoff-scan idx=%u'),
        'summary_log': find_patch_line('handoff-scan summary valid=%u'),
        'skip_init_gate': find_patch_line('if (smmu->options & ARM_SMMU_OPT_SKIP_INIT)'),
        'scan_call': find_patch_line('return arm_smmu_scan_handoff_hw'),
    }

    handoff_compat = {
        'target': {
            'kernel_release': TARGET_RELEASE,
            'expected_vermagic': TARGET_VERMAGIC,
            'expected_module_layout': TARGET_MODULE_LAYOUT,
            'kernel_image_path': str(OUT / 'kernel.Image'),
            'kernel_image_sha256': sha(OUT / 'kernel.Image'),
            'kernel_release_occurrences_in_kernel_image': release_occurrences,
            'kernel_banner': kernel_banner,
        },
        'new_module': {
            'source_path': str(NEW_MODULE),
            'embedded_cpio_path': ARM,
            'sha256': sh(modsn[ARM]),
            'size': len(modsn[ARM]),
            'vermagic': arm_info.get('vermagic'),
            'depends': arm_info.get('depends'),
            'softdep': arm_info.get('softdep'),
            'import_lines': len(newmv),
            'kernel_import_lines': new_counts['kernel'],
            'peer_import_lines': new_counts['peer'],
            'untracked_count': len(new_untracked_rows),
            'mismatch_count': len(new_mismatch_rows),
            'module_layout': f"0x{newmv.get('module_layout', 0):08x}",
            'scan_idx_string_embedded': b'handoff-scan idx=%u' in modsn[ARM],
            'scan_summary_string_embedded': b'handoff-scan summary valid=%u' in modsn[ARM],
        },
        's2_reference': {
            'path': str(S2_REF),
            'embedded_r3_sha256': sh(mods3[ARM]),
            'size': len(mods3[ARM]),
            'vermagic': s2_info.get('vermagic'),
            'depends': s2_info.get('depends'),
            'import_lines': len(oldmv),
            'kernel_import_lines': old_counts['kernel'],
            'peer_import_lines': old_counts['peer'],
            'untracked_count': len(old_untracked_rows),
            'mismatch_count': len(old_mismatch_rows),
            'module_layout': f"0x{oldmv.get('module_layout', 0):08x}",
        },
        'symbol_diff_vs_s2_92618390': {
            'added_symbols': added_symbols,
            'removed_symbols': removed_symbols,
            'crc_changed_symbols': crc_changed,
            'identical_versioned_import_set': not added_symbols and not removed_symbols and not crc_changed,
        },
        'patch': {
            'path': str(HANDOFF_PATCH),
            'sha256': sha(HANDOFF_PATCH),
            'line_count': len(patch_lines),
            'evidence_lines': patch_evidence_lines,
        },
        'import_audit_tsv': str(EV / 'arm-smmu-import-audit.tsv'),
    }
    write_json(EV / 'arm-smmu-compat-audit.json', handoff_compat)

    checks['target_kernel_release_embedded_in_kernel_image'] = kernel_banner is not None and TARGET_RELEASE in kernel_banner
    checks['handoff_vermagic_exact_target'] = arm_info.get('vermagic') == TARGET_VERMAGIC
    checks['s2_vermagic_exact_target'] = s2_info.get('vermagic') == TARGET_VERMAGIC
    checks['handoff_module_layout_exact_target'] = f"0x{newmv.get('module_layout', 0):08x}" == TARGET_MODULE_LAYOUT
    checks['handoff_depends_exact'] = arm_info.get('depends') == 'qcom-scm,qcom_iommu_util,iommu-logger'
    checks['handoff_scan_strings_embedded'] = b'handoff-scan idx=%u' in modsn[ARM] and b'handoff-scan summary valid=%u' in modsn[ARM]
    checks['handoff_patch_hash_pinned'] = sha(HANDOFF_PATCH) == '631e01ca35973d566a592df51d4d795e4c3decb08f837f7178afb49637a81808'
    checks['handoff_patch_evidence_lines_present'] = all(v is not None for v in patch_evidence_lines.values())
    checks['handoff_import_owner_counts_147_kernel_15_peer'] = new_counts['kernel'] == 147 and new_counts['peer'] == 15
    checks['handoff_zero_mismatch_untracked_focused'] = not new_mismatch_rows and not new_untracked_rows
    checks['s2_import_owner_counts_same'] = old_counts == new_counts

    # Rebuild once and compare all deterministic boot artifacts.
    before = {
        'img': sha(image),
        'cpio': sha(OUT / 'initramfs-kcap.cpio'),
        'gz': sha(OUT / 'initramfs-kcap.cpio.gz'),
        'kernel': sha(OUT / 'kernel.Image'),
        'dtb': sha(OUT / 'dtb-v3e.dtb'),
        'cmdline': sha(OUT / 'cmdline.txt'),
        'init': sha(OUT / 'init_kexecfull'),
        'modules_dep': sha(OUT / 'modules.dep'),
    }
    env = dict(os.environ)
    env['TMPDIR'] = str(TASK / 'tmp')
    rb = subprocess.run([sys.executable, str(TASK / 'tools/build.py')], capture_output=True, text=True, env=env)
    (LOG / 'audit-rebuild.log').write_text(rb.stdout + rb.stderr)
    after = {
        'img': sha(image),
        'cpio': sha(OUT / 'initramfs-kcap.cpio'),
        'gz': sha(OUT / 'initramfs-kcap.cpio.gz'),
        'kernel': sha(OUT / 'kernel.Image'),
        'dtb': sha(OUT / 'dtb-v3e.dtb'),
        'cmdline': sha(OUT / 'cmdline.txt'),
        'init': sha(OUT / 'init_kexecfull'),
        'modules_dep': sha(OUT / 'modules.dep'),
    }
    checks['deterministic_rebuild'] = rb.returncode == 0 and before == after

    report = {
        'image': str(image),
        'image_sha256': before['img'],
        'image_size': image.stat().st_size,
        'initramfs_cpio_sha256': before['cpio'],
        'initramfs_cpio_gz_sha256': before['gz'],
        'kernel_sha256': before['kernel'],
        'dtb_sha256': before['dtb'],
        'cmdline_sha256': before['cmdline'],
        'boot_segment_hashes': boot_hashes,
        'abi': {k: abi[k] for k in ['mismatches', 'untracked', 'checked', 'total_modversion_lines', 'module_layout_counts']},
        'abi_note': 'handoff arm_smmu.ko has the same 162 versioned import lines as S2/R3 arm_smmu.ko; excluding module_layout, both the R3 baseline and this image have 2039 checked imports with delta 0.',
        'handoff_compat': {
            'vermagic': arm_info.get('vermagic'),
            'depends': arm_info.get('depends'),
            'module_layout': f"0x{newmv.get('module_layout', 0):08x}",
            'import_lines': len(newmv),
            'kernel_import_lines': new_counts['kernel'],
            'peer_import_lines': new_counts['peer'],
            'symbol_diff_vs_s2_92618390': handoff_compat['symbol_diff_vs_s2_92618390'],
        },
        'checks': checks,
        'failed': [k for k, v in checks.items() if not v],
    }
    write_json(EV / 'static-checks.json', report)
    (LOG / 'audit.log').write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + '\n')
    print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    return 1 if report['failed'] else 0


if __name__ == '__main__':
    sys.exit(main())
