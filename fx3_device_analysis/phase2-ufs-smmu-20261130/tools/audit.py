#!/usr/bin/env python3
"""Offline static audit for phase2-ufs-smmu.img.

No adb/fastboot/su/flash/boot/device operation and no git operation.  The audit
compares the combined image with the byte-pinned UFS clockfix baseline, checks
that modules/arm_smmu.ko is the only changed payload, audits all 50 module
versioned imports against pinned symvers, and performs an in-place deterministic
rebuild comparison.
"""
import gzip
import hashlib
import json
import os
import re
import shutil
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

BASE_DIR = A / 'phase2-ufs-clockfix-20261130' / 'candidate'
BASE_IMAGE = BASE_DIR / 'phase2-ufs-clockfix.img'
BASE_DTB_FILE = BASE_DIR / 'dtb-v3e-clockfix.dtb'
NEW_MODULE = A / 'smmu-handoff-20261130' / 'module' / 'arm_smmu.ko'
NEW_MODULE_ALIAS = A / 'smmu-handoff-20261130' / 'module' / 'arm_smmu.handoff.ko'
HANDOFF_PATCH = A / 'smmu-handoff-20261130' / 'patch' / 'arm-smmu-handoff-scan.patch'
S2_REF = A / 'arm_smmu-breadcrumb-20261129' / 'kernel' / 'drivers' / 'iommu' / 'arm' / 'arm-smmu' / 'arm_smmu.ko'
KERNEL_SYMVERS = A / 'arm_smmu-breadcrumb-20261129' / 'kernel' / 'Module.symvers'
PEER_SYMVERS = A / 'adc5-channel-repair-20261129' / 'build' / 'kbuild-out' / 'Module.symvers'
UFS_EXTRA_SYMVERS = A / 'ufs-firststage-20261130' / 'evidence' / 'extra-symvers-stage2'
FIRSTSTAGE = A / 'phase2-ufs-firststage-20261130' / 'candidate'

BASE_IMAGE_SHA = 'c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25'
BASE_KERNEL_SHA = '5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4'
BASE_RAMDISK_GZ_SHA = '267b59ed66cf1520b45329e9c6b4e0e611b62dae3f1194ef173080cbf677d136'
BASE_CPIO_SHA = 'a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7'
BASE_DTB_SHA = '76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b'
BASE_CMDLINE_SHA = '91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27'
BASE_INIT_SHA = 'c1670702f7e1310bfbb48a0a16fec818cd29fb4e61611de7e4f653cb43e9f992'
BASE_ARM_SHA = '926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86'
NEW_ARM_SHA = '6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423'
KERNEL_SYMVERS_SHA = 'b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f'
PEER_SYMVERS_SHA = '925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae'
UFS_EXTRA_SYMVERS_SHA = '1bb3dd85c4fc472f04081657afc2dfe236e572abfc5ceab0957ef79e649155ed'
HANDOFF_PATCH_SHA = '631e01ca35973d566a592df51d4d795e4c3decb08f837f7178afb49637a81808'
TARGET_RELEASE = '5.15.197-o-g5f6c469e916c-dirty'
TARGET_VERMAGIC = TARGET_RELEASE + ' SMP preempt mod_unload modversions aarch64'
TARGET_MODULE_LAYOUT = '0x0222dd63'
ARM = 'modules/arm_smmu.ko'

UFS_ORDER = [
    'device_info.ko', 'minidump.ko', 'crypto-qti-tz.ko', 'crypto-qti-common.ko',
    'ufshcd-crypto-qti.ko', 'phy-qcom-ufs.ko', 'phy-qcom-ufs-qmp-v4.ko',
    'phy-qcom-ufs-qmp-v4-kona.ko', 'ufs_qcom.ko'
]
UFS_HASHES = {
    'device_info.ko': '332a8d24da12970f80d2941b6be9adac2c02e5c9cb04bb9ef15414407980475d',
    'minidump.ko': '858ce5212e07b601ebc16916dd77f042b4acaf7516cee934bf355deacabf98b2',
    'crypto-qti-tz.ko': '73ca922d9a3399a430ffcca4448d862cf05a2774fe44f042ca18a903c15d3be5',
    'crypto-qti-common.ko': '893ceb62a14a3cc49324979f9c679cce467d5da5d8be084b8953f8787233f030',
    'ufshcd-crypto-qti.ko': '7433f932c2912b3c008fb827fc9a358b5228041ca843741fcdc3503cefda1c81',
    'phy-qcom-ufs.ko': 'c7f2701adaa12f8f7f26dd19cafd06f9e22f5bcfb8e76b3566d7c9dc3ebdae14',
    'phy-qcom-ufs-qmp-v4.ko': 'f25f614d48a29cc566c81a12051af2cdfe9d265f9b2996044a7c0c4c0455804b',
    'phy-qcom-ufs-qmp-v4-kona.ko': 'af146de86174bfd6b0aa2cf0df3304e325d68c20658fdf35f7a0d2f8da2e1d9d',
    'ufs_qcom.ko': '1d431be3cbcc8a4ad684fda20de1c6609a74253fc8d38662578bee1f9dfb875c',
}
QNOC_QOS_SHA = '473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a'
QNOC_KONA_SHA = 'd21d43b28f740a6720e65c035e89c55297b37b33caeaf54999d6fd91e99e0bae'


def sh(b):
    return hashlib.sha256(b).hexdigest()


def sha(p):
    return sh(Path(p).read_bytes())


def write_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + '\n')


def align(n, page):
    return (n + page - 1) // page * page


def boot_segments(blob):
    page = struct.unpack_from('<I', blob, 36)[0]
    hv = struct.unpack_from('<I', blob, 40)[0]
    header_size = struct.unpack_from('<I', blob, 1644)[0]
    ks, ka, rs, ra = struct.unpack_from('<IIII', blob, 8)
    ds = struct.unpack_from('<I', blob, 1648)[0]
    ko = page
    ro = ko + align(ks, page)
    do = ro + align(rs, page)
    return {
        'page': page,
        'header_version': hv,
        'header_size': header_size,
        'kernel_size': ks,
        'kernel_addr': ka,
        'ramdisk_size': rs,
        'ramdisk_addr': ra,
        'dtb_size': ds,
        'kernel_offset': ko,
        'ramdisk_offset': ro,
        'dtb_offset': do,
        'kernel': blob[ko:ko + ks],
        'ramdisk': blob[ro:ro + rs],
        'dtb': blob[do:do + ds],
    }


def extract_cmdline(blob):
    first = blob[64:576].split(b'\0', 1)[0]
    extra = blob[608:1632].split(b'\0', 1)[0]
    return first + extra if len(first) == 512 else first


def header_without_ramdisk_size(blob):
    hdr = bytearray(blob[:1660])
    hdr[16:20] = b'\0\0\0\0'
    return bytes(hdr)


def parse_newc(data):
    rows = []
    off = 0
    while off + 110 <= len(data):
        h = data[off:off + 110]
        if h[:6] != b'070701':
            raise ValueError(f'bad newc magic at {off}')
        fields = [int(h[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        namesize, filesize = fields[11], fields[6]
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode()
        file_off = (name_off + namesize + 3) & ~3
        end = file_off + filesize
        rows.append({'name': name, 'fields': fields, 'data': data[file_off:end], 'trailer': name == 'TRAILER!!!'})
        if rows[-1]['trailer']:
            break
        off = (end + 3) & ~3
    return rows


def write_newc(rows):
    out = bytearray()
    for row in rows:
        fields = list(row['fields'])
        name = row['name'].encode() + b'\0'
        data = row['data']
        if row['trailer']:
            fields = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0]
            data = b''
        else:
            fields[6] = len(data)
            fields[11] = len(name)
        out += b'070701' + b''.join(f'{x:08x}'.encode() for x in fields) + name
        out += b'\0' * ((4 - (110 + len(name)) % 4) % 4)
        out += data
        out += b'\0' * ((4 - len(data) % 4) % 4)
    return bytes(out)


def fields_without_size(row):
    f = list(row['fields'])
    f[6] = 0
    return f


def symvers(path):
    d = {}
    for line in Path(path).read_text().splitlines():
        x = line.split()
        if len(x) >= 4:
            d[x[1]] = {'crc': int(x[0], 16), 'owner': x[2], 'export': x[3]}
    return d


def modvers(path):
    r = subprocess.run(['modprobe', '--dump-modversions', str(path)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f'modprobe --dump-modversions failed for {path}: {r.stderr}')
    return {x[1]: int(x[0], 16) for x in (line.split() for line in r.stdout.splitlines()) if len(x) == 2}


def modinfo(path):
    r = subprocess.run(['modinfo', str(path)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f'modinfo failed for {path}: {r.stderr}')
    out = {}
    for line in r.stdout.splitlines():
        if ':' in line:
            k, v = line.split(':', 1)
            out[k.strip()] = v.strip()
    return out


def owner_counts(mv, kern, peer, ufs_extra):
    merged = {}
    owner = {}
    for source, table in [('kernel', kern), ('peer', peer), ('ufs-extra', ufs_extra)]:
        for sym, row in table.items():
            if sym not in merged:
                merged[sym] = row['crc']
                owner[sym] = source
    counts = {'kernel': 0, 'peer': 0, 'ufs-extra': 0, 'untracked': 0}
    mismatches = []
    untracked = []
    rows = []
    for sym, crc in sorted(mv.items()):
        if sym in merged:
            source = owner[sym]
            counts[source] += 1
            row = {
                'symbol': sym,
                'module_crc': f'0x{crc:08x}',
                'source': source,
                'target_crc': f'0x{merged[sym]:08x}',
                'status': 'match' if merged[sym] == crc else 'mismatch',
            }
            if row['status'] == 'mismatch':
                mismatches.append(row.copy())
        else:
            counts['untracked'] += 1
            row = {'symbol': sym, 'module_crc': f'0x{crc:08x}', 'source': 'untracked', 'status': 'untracked'}
            untracked.append(sym)
        rows.append(row)
    return counts, mismatches, untracked, rows


def main():
    EV.mkdir(parents=True, exist_ok=True)
    LOG.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(TMP, ignore_errors=True)
    TMP.mkdir(parents=True, exist_ok=True)
    checks = {}

    image = OUT / 'phase2-ufs-smmu.img'
    blob = image.read_bytes()
    base_blob = BASE_IMAGE.read_bytes()
    seg = boot_segments(blob)
    bseg = boot_segments(base_blob)
    hv = seg['header_version']

    # Boot image shape and component equality with the UFS clockfix baseline.
    checks['baseline_image_hash_confirmed'] = sha(BASE_IMAGE) == BASE_IMAGE_SHA
    checks['replacement_module_hash_confirmed'] = sha(NEW_MODULE) == NEW_ARM_SHA
    checks['replacement_alias_identical'] = NEW_MODULE_ALIAS.exists() and sha(NEW_MODULE_ALIAS) == NEW_ARM_SHA
    checks['boot_magic'] = blob[:8] == b'ANDROID!' and base_blob[:8] == b'ANDROID!'
    checks['boot_header_v2_page4096'] = hv == 2 and seg['page'] == 4096 and seg['header_size'] == 1660
    checks['baseline_boot_header_v2_page4096'] = bseg['header_version'] == 2 and bseg['page'] == 4096 and bseg['header_size'] == 1660
    checks['boot_header_equal_baseline_except_ramdisk_size'] = header_without_ramdisk_size(blob) == header_without_ramdisk_size(base_blob)
    checks['sizes_match_files'] = (
        seg['kernel_size'] == (OUT / 'kernel.Image').stat().st_size and
        seg['ramdisk_size'] == (OUT / 'initramfs-kcap.cpio.gz').stat().st_size and
        seg['dtb_size'] == (OUT / 'dtb-v3e-clockfix.dtb').stat().st_size)
    checks['kernel_segment_hash'] = sh(seg['kernel']) == sha(OUT / 'kernel.Image')
    checks['ramdisk_segment_hash'] = sh(seg['ramdisk']) == sha(OUT / 'initramfs-kcap.cpio.gz')
    checks['dtb_segment_hash'] = sh(seg['dtb']) == sha(OUT / 'dtb-v3e-clockfix.dtb')
    checks['kernel_bytes_equal_clockfix'] = seg['kernel'] == bseg['kernel'] and sh(seg['kernel']) == BASE_KERNEL_SHA
    checks['dtb_bytes_equal_clockfix'] = seg['dtb'] == bseg['dtb'] and sh(seg['dtb']) == BASE_DTB_SHA
    checks['dtb_equals_clockfix_file'] = seg['dtb'] == BASE_DTB_FILE.read_bytes()

    cmd = extract_cmdline(blob)
    base_cmd = extract_cmdline(base_blob)
    checks['cmdline_bytes_equal_clockfix'] = cmd == base_cmd and sh(cmd) == BASE_CMDLINE_SHA
    checks['cmdline_file_matches_boot_header'] = (OUT / 'cmdline.txt').read_bytes() == cmd
    checks['gzip_header_mtime_zero'] = (OUT / 'initramfs-kcap.cpio.gz').read_bytes()[4:8] == b'\0\0\0\0'
    checks['baseline_ramdisk_hash_confirmed'] = sh(bseg['ramdisk']) == BASE_RAMDISK_GZ_SHA

    boot_hashes = {
        'header_version': hv,
        'page_size': seg['page'],
        'kernel': {
            'offset': seg['kernel_offset'], 'size': seg['kernel_size'], 'sha256': sh(seg['kernel']),
            'file_sha256': sha(OUT / 'kernel.Image'), 'equal_file': sh(seg['kernel']) == sha(OUT / 'kernel.Image'),
            'clockfix_segment_sha256': sh(bseg['kernel']), 'equal_clockfix_segment': seg['kernel'] == bseg['kernel'],
        },
        'ramdisk': {
            'offset': seg['ramdisk_offset'], 'size': seg['ramdisk_size'], 'sha256': sh(seg['ramdisk']),
            'file_sha256': sha(OUT / 'initramfs-kcap.cpio.gz'), 'equal_file': sh(seg['ramdisk']) == sha(OUT / 'initramfs-kcap.cpio.gz'),
            'clockfix_segment_sha256': sh(bseg['ramdisk']), 'equal_clockfix_segment': seg['ramdisk'] == bseg['ramdisk'],
        },
        'dtb': {
            'offset': seg['dtb_offset'], 'size': seg['dtb_size'], 'sha256': sh(seg['dtb']),
            'file_sha256': sha(OUT / 'dtb-v3e-clockfix.dtb'), 'equal_file': sh(seg['dtb']) == sha(OUT / 'dtb-v3e-clockfix.dtb'),
            'clockfix_segment_sha256': sh(bseg['dtb']), 'equal_clockfix_segment': seg['dtb'] == bseg['dtb'],
        },
        'cmdline': {
            'sha256': sh(cmd), 'clockfix_sha256': sh(base_cmd), 'equal_clockfix': cmd == base_cmd,
            'text': cmd.decode('ascii', 'replace'),
        },
    }
    write_json(EV / 'boot-segment-hashes.json', boot_hashes)

    base_cpio = gzip.decompress(bseg['ramdisk'])
    new_cpio = gzip.decompress(seg['ramdisk'])
    checks['baseline_cpio_hash_confirmed'] = sh(base_cpio) == BASE_CPIO_SHA
    checks['cpio_file_matches_ramdisk_decompression'] = new_cpio == (OUT / 'initramfs-kcap.cpio').read_bytes()
    rowsb = parse_newc(base_cpio)
    rowsn = parse_newc(new_cpio)
    checks['cpio_parse_reserialize_lossless_baseline'] = write_newc(rowsb) == base_cpio
    checks['cpio_parse_reserialize_lossless_candidate'] = write_newc(rowsn) == new_cpio
    namesb = [r['name'] for r in rowsb]
    namesn = [r['name'] for r in rowsn]
    checks['cpio_entry_order_equal_clockfix'] = namesb == namesn
    checks['cpio_paths_equal_clockfix'] = sorted(namesb) == sorted(namesn)

    changed = []
    metadata_bad = []
    mode_bad = []
    if namesb == namesn:
        for a, b in zip(rowsb, rowsn):
            if a['data'] != b['data']:
                changed.append(a['name'])
            if (a['fields'][1] & 0o777777) != (b['fields'][1] & 0o777777):
                mode_bad.append(a['name'])
            if a['name'] == ARM:
                if fields_without_size(a) != fields_without_size(b):
                    metadata_bad.append(a['name'])
            elif a['fields'] != b['fields']:
                metadata_bad.append(a['name'])
    checks['cpio_modes_equal_clockfix'] = not mode_bad
    checks['cpio_metadata_equal_except_arm_size'] = not metadata_bad
    checks['cpio_only_arm_smmu_payload_changed'] = changed == [ARM]

    byb = {r['name']: r for r in rowsb}
    byn = {r['name']: r for r in rowsn}
    checks['cpio_arm_smmu_size_field_updated'] = byn[ARM]['fields'][6] == NEW_MODULE.stat().st_size
    checks['init_payload_equal_inside_cpio'] = byb['init']['data'] == byn['init']['data'] and sh(byn['init']['data']) == BASE_INIT_SHA
    checks['init_file_equal_inside_cpio'] = (OUT / 'init').read_bytes() == byn['init']['data']
    checks['rkernel_payload_equal'] = byb['rkernel']['data'] == byn['rkernel']['data']
    checks['rinitrd_payload_equal'] = byb['rinitrd']['data'] == byn['rinitrd']['data']
    checks['modules_dep_payload_equal_inside_cpio'] = byb['modules/modules.dep']['data'] == byn['modules/modules.dep']['data']
    checks['modules_dep_root_payload_equal_inside_cpio'] = byb['modules.dep']['data'] == byn['modules.dep']['data']
    checks['modules_dep_files_match_cpio'] = (
        (OUT / 'modules.dep').read_bytes() == byn['modules/modules.dep']['data'] and
        (OUT / 'modules.dep.root').read_bytes() == byn['modules.dep']['data'])

    modsb = {r['name']: r['data'] for r in rowsb if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    modsn = {r['name']: r['data'] for r in rowsn if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    orderb = [r['name'] for r in rowsb if r['name'].startswith('modules/') and r['name'].endswith('.ko')]
    ordern = [r['name'] for r in rowsn if r['name'].startswith('modules/') and r['name'].endswith('.ko')]
    checks['module_count_50'] = len(modsn) == 50 and len(modsb) == 50
    checks['module_set_equal_clockfix'] = sorted(modsb) == sorted(modsn)
    checks['module_order_equal_clockfix'] = orderb == ordern
    changed_modules = sorted(k for k in modsn if modsb.get(k) != modsn[k])
    unchanged_modules = sorted(k for k in modsn if modsb.get(k) == modsn[k])
    checks['only_arm_smmu_module_hash_changed'] = changed_modules == [ARM] and len(unchanged_modules) == 49
    checks['arm_smmu_baseline_hash_s2_pin'] = sh(modsb[ARM]) == BASE_ARM_SHA
    checks['arm_smmu_hash_new_pin'] = sh(modsn[ARM]) == NEW_ARM_SHA
    checks['s2_reference_module_unchanged'] = S2_REF.exists() and sha(S2_REF) == BASE_ARM_SHA
    ufs_names = {'modules/' + x for x in UFS_ORDER}
    checks['ufs9_module_set_present'] = ufs_names.issubset(set(modsn))
    checks['ufs9_module_order_tail_exact'] = ordern[-9:] == ['modules/' + x for x in UFS_ORDER]
    checks['ufs9_hashes_pinned'] = all(sh(modsn.get('modules/' + n, b'')) == UFS_HASHES[n] for n in UFS_ORDER)
    checks['original_plus_ufs_is_41_plus_9'] = len(set(modsn) - ufs_names) == 41 and len(ufs_names) == 9
    checks['boot_mode_absent'] = 'modules/boot_mode.ko' not in modsn
    checks['no_dwc3_no_pullup'] = 'modules/dwc3-no-pullup.ko' not in modsn
    checks['qnoc_hashes_pinned'] = (
        sh(modsn.get('modules/qnoc-qos.ko', b'')) == QNOC_QOS_SHA and
        sh(modsn.get('modules/qnoc-kona.ko', b'')) == QNOC_KONA_SHA)

    module_entries = []
    for name in ordern:
        module_entries.append({
            'path': name,
            'name': Path(name).name,
            'clockfix_sha256': sh(modsb[name]),
            'new_sha256': sh(modsn[name]),
            'clockfix_size': len(modsb[name]),
            'new_size': len(modsn[name]),
            'changed': modsb[name] != modsn[name],
            'mode_octal': oct(byn[name]['fields'][1] & 0o777777),
            'is_ufs9': name in ufs_names,
        })
    module_diff = {
        'baseline': {'image': str(BASE_IMAGE), 'image_sha256': BASE_IMAGE_SHA},
        'changed_modules': changed_modules,
        'unchanged_module_count': len(unchanged_modules),
        'module_count': len(modsn),
        'non_ufs_original_module_count': len(set(modsn) - ufs_names),
        'ufs9_module_count': len(ufs_names),
        'module_order_equal': orderb == ordern,
        'module_set_equal': sorted(modsb) == sorted(modsn),
        'arm_smmu': {
            'clockfix_sha256': sh(modsb[ARM]), 'new_sha256': sh(modsn[ARM]),
            'clockfix_size': len(modsb[ARM]), 'new_size': len(modsn[ARM]),
            'replacement_source': str(NEW_MODULE), 's2_fallback_sha256_preserved': BASE_ARM_SHA,
        },
        'modules': module_entries,
    }
    write_json(EV / 'module-diff-vs-clockfix.json', module_diff)
    write_json(TASK / 'module-diff-vs-clockfix.json', module_diff)

    cpio_diff = {
        'entry_order_equal': namesb == namesn,
        'changed_payload_entries': changed,
        'non_arm_payloads_byte_equal': changed == [ARM],
        'metadata_equal_except_arm_size': not metadata_bad,
        'modes_equal': not mode_bad,
        'metadata_mismatch_entries': metadata_bad,
        'mode_mismatch_entries': mode_bad,
        'module_count': len(modsn),
        'module_names': sorted(Path(x).name for x in modsn),
        'preserved_special_entries': {
            'init': byb['init']['data'] == byn['init']['data'],
            'rkernel': byb['rkernel']['data'] == byn['rkernel']['data'],
            'rinitrd': byb['rinitrd']['data'] == byn['rinitrd']['data'],
            'modules/modules.dep': byb['modules/modules.dep']['data'] == byn['modules/modules.dep']['data'],
            'modules.dep': byb['modules.dep']['data'] == byn['modules.dep']['data'],
        },
    }
    write_json(EV / 'cpio-diff-vs-clockfix.json', cpio_diff)

    # ABI CRC audit across all 50 modules.  Controlled kernel symvers win on
    # conflicts, then peer modules, then UFS stage2 extra exports.
    sympin_results = {
        'controlled_kernel': KERNEL_SYMVERS.exists() and sha(KERNEL_SYMVERS) == KERNEL_SYMVERS_SHA,
        'peer_modules': PEER_SYMVERS.exists() and sha(PEER_SYMVERS) == PEER_SYMVERS_SHA,
        'ufs_extra_stage2': UFS_EXTRA_SYMVERS.exists() and sha(UFS_EXTRA_SYMVERS) == UFS_EXTRA_SYMVERS_SHA,
    }
    checks['symvers_inputs_pinned'] = all(sympin_results.values())
    kern = symvers(KERNEL_SYMVERS)
    peer = symvers(PEER_SYMVERS)
    ufs_extra = symvers(UFS_EXTRA_SYMVERS)
    merged = {}
    merge_owner = {}
    conflicts = []
    for label, table in [('kernel', kern), ('peer', peer), ('ufs-extra', ufs_extra)]:
        for sym, row in table.items():
            if sym in merged:
                if merged[sym] != row['crc']:
                    conflicts.append({
                        'source': label, 'symbol': sym,
                        'controlled_crc': f'0x{merged[sym]:08x}', 'other_crc': f"0x{row['crc']:08x}",
                        'winner': merge_owner[sym],
                    })
            else:
                merged[sym] = row['crc']
                merge_owner[sym] = label

    abi = {
        'modules': {}, 'mismatches': 0, 'untracked': 0, 'checked': 0,
        'total_modversion_entries': 0, 'module_layout_counts': {},
        'symver_conflicts_controlled_wins': conflicts,
    }
    module_tmp = {}
    vermagics = {}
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
            if sym not in merged:
                unt.append(sym)
            elif merged[sym] != crc:
                bad.append([sym, f'0x{crc:08x}', f'0x{merged[sym]:08x}'])
        mltxt = f"0x{mv.get('module_layout', 0):08x}"
        info = modinfo(p)
        vermagics[Path(name).name] = info.get('vermagic')
        abi['modules'][name] = {
            'sha256': sh(data), 'size': len(data), 'imports': len(mv),
            'imports_excluding_module_layout': non_layout,
            'module_layout': mltxt, 'vermagic': info.get('vermagic'),
            'mismatches': bad, 'untracked': unt,
        }
        abi['mismatches'] += len(bad)
        abi['untracked'] += len(unt)
        abi['total_modversion_entries'] += len(mv)
        abi['module_layout_counts'][mltxt] = abi['module_layout_counts'].get(mltxt, 0) + 1

    base_arm_tmp = TMP / 'arm_smmu.clockfix-reference.ko'
    base_arm_tmp.write_bytes(modsb[ARM])
    oldmv = modvers(base_arm_tmp)
    newmv = modvers(module_tmp[ARM])
    added_symbols = sorted(set(newmv) - set(oldmv))
    removed_symbols = sorted(set(oldmv) - set(newmv))
    crc_changed = sorted([s for s in set(newmv) & set(oldmv) if newmv[s] != oldmv[s]])
    arm_info = modinfo(module_tmp[ARM])
    s2_info = modinfo(base_arm_tmp)
    new_counts, new_mismatch_rows, new_untracked_rows, new_rows = owner_counts(newmv, kern, peer, ufs_extra)
    old_counts, old_mismatch_rows, old_untracked_rows, old_rows = owner_counts(oldmv, kern, peer, ufs_extra)
    with (EV / 'arm-smmu-import-audit.tsv').open('w', encoding='utf-8') as f:
        f.write('symbol\tmodule_crc\tsource\ttarget_crc\tstatus\n')
        for row in new_rows:
            f.write('\t'.join(str(row.get(x, '')) for x in ['symbol', 'module_crc', 'source', 'target_crc', 'status']) + '\n')

    checks['abi_zero_mismatch'] = abi['mismatches'] == 0
    checks['abi_zero_untracked'] = abi['untracked'] == 0
    checks['abi_checked_2559'] = abi['checked'] == 2559
    checks['abi_total_modversion_entries_2609'] = abi['total_modversion_entries'] == 2609
    checks['abi_module_layout_0222dd63_all50'] = (
        all(m['module_layout'] == TARGET_MODULE_LAYOUT for m in abi['modules'].values()) and
        abi['module_layout_counts'].get(TARGET_MODULE_LAYOUT) == 50)
    checks['abi_arm_imports_identical_to_clockfix_s2'] = not added_symbols and not removed_symbols and not crc_changed
    checks['arm_modversion_line_count_162_both'] = len(newmv) == 162 and len(oldmv) == 162
    checks['ufs9_vermagic_controlled'] = all(abi['modules']['modules/' + n]['vermagic'] == TARGET_VERMAGIC for n in UFS_ORDER)
    write_json(EV / 'module-abi-audit.json', abi)

    ufs9_details = {
        n: {
            'sha256': abi['modules']['modules/' + n]['sha256'],
            'size': abi['modules']['modules/' + n]['size'],
            'vermagic': abi['modules']['modules/' + n]['vermagic'],
            'module_layout': abi['modules']['modules/' + n]['module_layout'],
            'imports': abi['modules']['modules/' + n]['imports'],
        } for n in UFS_ORDER
    }
    write_json(EV / 'ufs9-module-details.json', ufs9_details)
    write_json(EV / 'module-hashes.json', {name: sh(data) for name, data in sorted(modsn.items())})

    kernel_bytes = (OUT / 'kernel.Image').read_bytes()
    banner_match = re.search(rb'Linux version 5\.15\.197-o-g5f6c469e916c-dirty \([^\x00\n]+', kernel_bytes)
    kernel_banner = banner_match.group(0).decode('ascii', 'replace') if banner_match else None
    release_occurrences = kernel_bytes.count(TARGET_RELEASE.encode('ascii'))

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
            'source_path': str(NEW_MODULE), 'embedded_cpio_path': ARM,
            'sha256': sh(modsn[ARM]), 'size': len(modsn[ARM]),
            'vermagic': arm_info.get('vermagic'), 'depends': arm_info.get('depends'),
            'softdep': arm_info.get('softdep'), 'import_lines': len(newmv),
            'kernel_import_lines': new_counts['kernel'], 'peer_import_lines': new_counts['peer'],
            'ufs_extra_import_lines': new_counts['ufs-extra'],
            'untracked_count': len(new_untracked_rows), 'mismatch_count': len(new_mismatch_rows),
            'module_layout': f"0x{newmv.get('module_layout', 0):08x}",
            'scan_idx_string_embedded': b'handoff-scan idx=%u' in modsn[ARM],
            'scan_summary_string_embedded': b'handoff-scan summary valid=%u' in modsn[ARM],
            'readonly_fx3smr_hook_present': b'FX3SMR' in modsn[ARM],
            'readonly_fx3smrtest_hook_present': b'FX3SMRTEST' in modsn[ARM],
            'readonly_fx3sme_hook_present': b'FX3SME' in modsn[ARM],
        },
        'clockfix_s2_reference': {
            'path': str(S2_REF), 'embedded_clockfix_sha256': sh(modsb[ARM]), 'size': len(modsb[ARM]),
            'vermagic': s2_info.get('vermagic'), 'depends': s2_info.get('depends'),
            'import_lines': len(oldmv), 'kernel_import_lines': old_counts['kernel'],
            'peer_import_lines': old_counts['peer'], 'ufs_extra_import_lines': old_counts['ufs-extra'],
            'untracked_count': len(old_untracked_rows), 'mismatch_count': len(old_mismatch_rows),
            'module_layout': f"0x{oldmv.get('module_layout', 0):08x}",
        },
        'symbol_diff_vs_clockfix_s2_92618390': {
            'added_symbols': added_symbols, 'removed_symbols': removed_symbols,
            'crc_changed_symbols': crc_changed,
            'identical_versioned_import_set': not added_symbols and not removed_symbols and not crc_changed,
        },
        'patch': {
            'path': str(HANDOFF_PATCH), 'sha256': sha(HANDOFF_PATCH),
            'line_count': len(patch_lines), 'evidence_lines': patch_evidence_lines,
        },
        'import_audit_tsv': str(EV / 'arm-smmu-import-audit.tsv'),
    }
    write_json(EV / 'arm-smmu-compat-audit.json', handoff_compat)

    string_audit = {
        'handoff_scan_idx_string': b'handoff-scan idx=%u' in modsn[ARM],
        'handoff_scan_summary_string': b'handoff-scan summary valid=%u' in modsn[ARM],
        'smmu_probe_breadcrumb_string': b'SMMU-PROBE-BREADCRUMB' in modsn[ARM],
        'readonly_hooks': {
            'FX3SMR': b'FX3SMR' in modsn[ARM],
            'FX3SMRTEST': b'FX3SMRTEST' in modsn[ARM],
            'FX3SME': b'FX3SME' in modsn[ARM],
        },
        'direct_post_test_readout_possible_from_this_module': bool(b'FX3SMR' in modsn[ARM] or b'FX3SMRTEST' in modsn[ARM] or b'FX3SME' in modsn[ARM]),
    }
    write_json(EV / 'arm-smmu-string-audit.json', string_audit)

    checks['target_kernel_release_embedded_in_kernel_image'] = kernel_banner is not None and TARGET_RELEASE in kernel_banner
    checks['handoff_vermagic_exact_target'] = arm_info.get('vermagic') == TARGET_VERMAGIC
    checks['s2_vermagic_exact_target'] = s2_info.get('vermagic') == TARGET_VERMAGIC
    checks['handoff_module_layout_exact_target'] = f"0x{newmv.get('module_layout', 0):08x}" == TARGET_MODULE_LAYOUT
    checks['handoff_depends_exact'] = arm_info.get('depends') == 'qcom-scm,qcom_iommu_util,iommu-logger'
    checks['handoff_scan_strings_embedded'] = string_audit['handoff_scan_idx_string'] and string_audit['handoff_scan_summary_string']
    checks['readonly_hooks_absent_as_expected'] = not any(string_audit['readonly_hooks'].values())
    checks['handoff_patch_hash_pinned'] = sha(HANDOFF_PATCH) == HANDOFF_PATCH_SHA
    checks['handoff_patch_evidence_lines_present'] = all(v is not None for v in patch_evidence_lines.values())
    checks['handoff_import_owner_counts_147_kernel_15_peer'] = new_counts['kernel'] == 147 and new_counts['peer'] == 15
    checks['handoff_zero_mismatch_untracked_focused'] = not new_mismatch_rows and not new_untracked_rows
    checks['s2_import_owner_counts_same'] = old_counts == new_counts

    # Deterministic rebuild comparison.  build.py is deterministic because it
    # uses byte-pinned inputs, stable newc ordering/metadata, gzip mtime=0, and
    # a fixed boot header template.
    before = {
        'img': sha(image),
        'cpio': sha(OUT / 'initramfs-kcap.cpio'),
        'gz': sha(OUT / 'initramfs-kcap.cpio.gz'),
        'kernel': sha(OUT / 'kernel.Image'),
        'dtb': sha(OUT / 'dtb-v3e-clockfix.dtb'),
        'cmdline': sha(OUT / 'cmdline.txt'),
        'init': sha(OUT / 'init'),
        'modules_dep': sha(OUT / 'modules.dep'),
        'modules_dep_root': sha(OUT / 'modules.dep.root'),
        'provenance': sha(OUT / 'build-provenance.json'),
    }
    env = dict(os.environ)
    env['TMPDIR'] = str(TASK / 'tmp')
    rb = subprocess.run([sys.executable, str(TASK / 'tools' / 'build.py')], capture_output=True, text=True, env=env)
    (LOG / 'audit-rebuild.log').write_text(rb.stdout + rb.stderr)
    after = {
        'img': sha(image),
        'cpio': sha(OUT / 'initramfs-kcap.cpio'),
        'gz': sha(OUT / 'initramfs-kcap.cpio.gz'),
        'kernel': sha(OUT / 'kernel.Image'),
        'dtb': sha(OUT / 'dtb-v3e-clockfix.dtb'),
        'cmdline': sha(OUT / 'cmdline.txt'),
        'init': sha(OUT / 'init'),
        'modules_dep': sha(OUT / 'modules.dep'),
        'modules_dep_root': sha(OUT / 'modules.dep.root'),
        'provenance': sha(OUT / 'build-provenance.json'),
    }
    checks['deterministic_rebuild'] = rb.returncode == 0 and before == after
    write_json(EV / 'deterministic-rebuild.json', {
        'rebuild_returncode': rb.returncode, 'before': before, 'after': after,
        'identical': before == after,
    })

    report = {
        'image': str(image),
        'image_sha256': before['img'],
        'image_size': image.stat().st_size,
        'initramfs_cpio_sha256': before['cpio'],
        'initramfs_cpio_gz_sha256': before['gz'],
        'kernel_sha256': before['kernel'],
        'dtb_sha256': before['dtb'],
        'cmdline_sha256': before['cmdline'],
        'init_sha256': before['init'],
        'boot_segment_hashes': boot_hashes,
        'abi': {k: abi[k] for k in ['mismatches', 'untracked', 'checked', 'total_modversion_entries', 'module_layout_counts']},
        'handoff_compat': handoff_compat['new_module'],
        'symver_pin_results': sympin_results,
        'device_operations_performed': False,
        'git_committed': False,
        'checks': checks,
        'failed': [k for k, v in checks.items() if not v],
    }
    write_json(EV / 'static-checks.json', report)
    (LOG / 'audit.log').write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + '\n')
    print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    return 1 if report['failed'] else 0


if __name__ == '__main__':
    sys.exit(main())
