#!/usr/bin/env python3
"""Pack the haptic-bus DTB + validated AW8697 modules into the audio candidate.

Base: the booted audio candidate (amp-bus DTB + TFA firmware + firmware path).
Delta: replace the DTB with the i2c@a8c000 dmas/dma-names removal; add
haptic_feedback.ko then aw8697.ko; append their modules.load/modules.dep rows.
Everything else (kernel, msm_kgsl, tfa98xx module, TFA firmware, bootconfig)
stays byte-identical.
"""
import gzip
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
OUT = ROOT / 'fx3_device_analysis/review-audio-20261205/haptic-bus-fix-20261206'
BASE_IMG = ROOT / 'fx3_device_analysis/review-audio-20261205/tfa-fix-20261205/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-fw.img'
NEW_DTB = OUT / 'work/hapticbus-raw.dtb'
IMG = OUT / 'boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-hapticbus.img'
VALIDATION = OUT / 'image-validation.json'
PAGE = 4096
CAP = 100663296

BASE_SHA = '694e954164bcbef32529470646e50b410693167898c5c6ce9c507a713b7a4d2d'
BASE_SIZE = 98811904
BASE_DTB_SHA = '711e4c2aa3a3de8d9ece60ae0740a384f3b2185e3e9eff1af0521375a360189e'
NEW_DTB_SHA = '891934a4a4a84839a5e0d9efd011654290de606cdc7b864e9c18e6c331fe0ccb'
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
KGSL_SHA = 'a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b'
TFA_MOD_SHA = '284c4b44831f04fb503818237649774b4903a90a411b2ab2f637e0ee585b8739'
FW_SHA = '3fef1668c1c2e4f8b4b7068379c4395a64a4c43c5360ef2ba884dc66d9abc349'
FEEDBACK_SHA = 'b7dca6895369078b5fa1efa9b9e0f5912fcfc2acb48b8f79785e5711d0b0bb83'
AW8697_SHA = '155c9111be2a4a40f0c0bfe439c0acba5f5a1d6392926a48706f79b22856d8b4'
NEW_FW_PATH = b'/vendor/firmware,/vendor/firmware_mnt/image,/odm/firmware'
OLD_FW_PATH = b'/vendor/firmware,/vendor/firmware_mnt/image'

MODDIR = b'lib/modules/5.15/'
LOAD = MODDIR + b'modules.load'
DEP = MODDIR + b'modules.dep'
KGSL = MODDIR + b'msm_kgsl.ko'
TFA = MODDIR + b'tfa98xx-v6_dlkm.ko'
FEEDBACK = MODDIR + b'haptic_feedback.ko'
AW8697 = MODDIR + b'aw8697.ko'
HAPTIC = MODDIR + b'haptic.ko'
FW = b'vendor/firmware/tfa98xx.cnt'
TRAILER = b'TRAILER!!!'
FEEDBACK_ROW = b'haptic_feedback.ko'
AW8697_ROW = b'aw8697.ko'
HAPTIC_ROW = b'haptic.ko'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def align4(n):
    return (n + 3) & ~3


def pad_page(data):
    return data + bytes(-len(data) % PAGE)


def entries(raw):
    pos = 0
    while True:
        if raw[pos:pos + 6] != b'070701':
            raise ValueError(f'bad newc magic at {pos}')
        fields = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        name_end = pos + 110 + fields[11]
        name = raw[pos + 110:name_end - 1]
        if raw[name_end - 1:name_end] != b'\0' or not name:
            raise ValueError(f'bad newc name at {pos}')
        data_start = align4(name_end)
        end = align4(data_start + fields[6])
        if end > len(raw):
            raise ValueError(f'truncated newc entry at {pos}')
        yield name, fields, raw[data_start:data_start + fields[6]], raw[pos:end]
        pos = end
        if name == TRAILER:
            if any(raw[pos:]):
                raise ValueError('nonzero data after TRAILER!!!')
            return


def record(fields, name, data):
    f = fields.copy()
    terminated = name + b'\0'
    f[6] = len(data)
    f[11] = len(terminated)
    prefix = b'070701' + b''.join(f'{v:08x}'.encode() for v in f) + terminated
    prefix += bytes(align4(len(prefix)) - len(prefix))
    return prefix + data + bytes(align4(len(data)) - len(data))


def sections(image):
    if image[:8] != b'ANDROID!':
        raise ValueError('missing ANDROID! magic')
    page, version, header_size = struct.unpack_from('<I', image, 36)[0], struct.unpack_from('<I', image, 40)[0], struct.unpack_from('<I', image, 1644)[0]
    if (page, version, header_size) != (PAGE, 2, 1660):
        raise ValueError(f'unexpected boot header page={page} version={version} header={header_size}')
    offsets = {'kernel': 8, 'ramdisk': 16, 'second': 24, 'recovery_dtbo': 1632, 'dtb': 1648}
    sizes = {name: struct.unpack_from('<I', image, off)[0] for name, off in offsets.items()}
    result = {'_sizes': sizes}
    off = PAGE
    for name in ('kernel', 'ramdisk', 'second', 'recovery_dtbo', 'dtb'):
        size = sizes[name]
        result[name] = image[off:off + size]
        off += (size + PAGE - 1) // PAGE * PAGE
    result['_end'] = off
    return result


def split_footer(ramdisk):
    magic = b'#BOOTCONFIG\n'
    if not ramdisk.endswith(magic):
        raise ValueError('bootconfig trailer missing')
    footer_pos = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from('<II', ramdisk, footer_pos)
    config = ramdisk[footer_pos - size:footer_pos]
    if sum(config) & 0xffffffff != checksum:
        raise ValueError('bootconfig checksum mismatch')
    return ramdisk[:footer_pos - size], ramdisk[footer_pos - size:], config


def need(condition, message):
    if not condition:
        raise ValueError(message)


def transform_load(old):
    need(old.endswith(b'\n'), 'modules.load must end in newline')
    need(FEEDBACK_ROW not in old.splitlines() and AW8697_ROW not in old.splitlines(), 'AW8697 rows already present in modules.load')
    need(HAPTIC_ROW not in old.splitlines(), 'haptic.ko unexpectedly already present in modules.load')
    return old + FEEDBACK_ROW + b'\n' + AW8697_ROW + b'\n'


def transform_dep(old):
    need(old.endswith(b'\n'), 'modules.dep must end in newline')
    rows = old.splitlines()
    need(FEEDBACK_ROW + b':' not in rows and AW8697_ROW + b':' not in rows, 'AW8697 rows already present in modules.dep')
    need(HAPTIC_ROW + b':' not in rows, 'haptic.ko unexpectedly already present in modules.dep')
    return old + FEEDBACK_ROW + b':\n' + AW8697_ROW + b':\n'


def main():
    for path in (BASE_IMG, NEW_DTB, OUT / 'haptic_feedback.ko', OUT / 'aw8697.ko'):
        need(path.is_file(), f'missing input {path}')
    base_bytes = BASE_IMG.read_bytes()
    need(len(base_bytes) == BASE_SIZE and sha(base_bytes) == BASE_SHA, 'base audio image identity mismatch')
    feedback_data = (OUT / 'haptic_feedback.ko').read_bytes()
    aw8697_data = (OUT / 'aw8697.ko').read_bytes()
    need(sha(feedback_data) == FEEDBACK_SHA, 'haptic_feedback.ko hash mismatch')
    need(sha(aw8697_data) == AW8697_SHA, 'aw8697.ko hash mismatch')
    dtb_data = NEW_DTB.read_bytes()
    need(sha(dtb_data) == NEW_DTB_SHA, 'haptic-bus DTB hash mismatch')

    base = sections(base_bytes)
    need(sha(base['kernel']) == KERNEL_SHA, 'kernel/Image hash mismatch')
    need(sha(base['dtb']) == BASE_DTB_SHA, 'base DTB hash mismatch')
    need(base['_sizes']['second'] == 0 and base['_sizes']['recovery_dtbo'] == 0, 'unexpected second/recovery_dtbo sections')
    old_archive, old_footer, old_config = split_footer(base['ramdisk'])
    need(NEW_FW_PATH in old_config and OLD_FW_PATH in old_config, 'expected audio firmware path missing from bootconfig')
    old_entries = list(entries(gzip.decompress(old_archive)))
    old_by_name = {name: (fields, data, raw) for name, fields, data, raw in old_entries}
    need(len(old_by_name) == len(old_entries), 'duplicate CPIO names unsupported')
    for key in (LOAD, DEP, KGSL, TFA, FW):
        need(key in old_by_name, f'missing required base member {key!r}')
    need(FEEDBACK not in old_by_name and AW8697 not in old_by_name and HAPTIC not in old_by_name, 'haptic members unexpectedly already present')
    need(sha(old_by_name[KGSL][1]) == KGSL_SHA, 'base msm_kgsl.ko hash mismatch')
    need(sha(old_by_name[TFA][1]) == TFA_MOD_SHA, 'base tfa98xx module hash mismatch')
    need(sha(old_by_name[FW][1]) == FW_SHA, 'base TFA firmware hash mismatch')

    replacements = {
        LOAD: transform_load(old_by_name[LOAD][1]),
        DEP: transform_dep(old_by_name[DEP][1]),
    }
    template = old_by_name[KGSL][0]
    next_inode = max(fields[0] for _, fields, _, _ in old_entries) + 1
    additions = [(FEEDBACK, feedback_data), (AW8697, aw8697_data)]

    packed_records = []
    for name, fields, data, raw in old_entries:
        if name in replacements:
            raw = record(fields, name, replacements[name])
        elif name == TRAILER:
            for add_name, add_data in additions:
                f = template.copy()
                f[0] = next_inode
                next_inode += 1
                packed_records.append(record(f, add_name, add_data))
        packed_records.append(raw)

    cpio_raw = b''.join(packed_records)
    # Match pack-tfa-fw.py exactly: GNU gzip -9 -n, then 4-byte padding.
    compressed = subprocess.check_output(['gzip', '-9', '-n', '-c'], input=cpio_raw)
    compressed += bytes(-len(compressed) % 4)
    new_ramdisk = compressed + old_footer
    header = bytearray(base_bytes[:PAGE])
    struct.pack_into('<I', header, 16, len(new_ramdisk))
    struct.pack_into('<I', header, 1648, len(dtb_data))
    parts = (base['kernel'], new_ramdisk, base['second'], base['recovery_dtbo'], dtb_data)
    packed = bytes(header) + b''.join(pad_page(part) for part in parts)
    need(len(packed) <= CAP, f'image overflow: {len(packed)} > {CAP}')
    IMG.write_bytes(packed)
    IMG.with_suffix('.img.sha256').write_text(f'{sha(packed)}  {IMG.name}\n')

    # Independent readback.
    rb_bytes = IMG.read_bytes()
    need(rb_bytes == packed, 'output full readback mismatch')
    rb = sections(rb_bytes)
    rb_archive, rb_footer, rb_config = split_footer(rb['ramdisk'])
    rb_entries = list(entries(gzip.decompress(rb_archive)))
    rb_by_name = {name: (fields, data, raw) for name, fields, data, raw in rb_entries}

    old_names = [name for name, *_ in old_entries]
    rb_names = [name for name, *_ in rb_entries]
    inserted = {FEEDBACK, AW8697}
    rb_without_additions = [name for name in rb_names if name not in inserted]
    order_exact = rb_without_additions == old_names
    positions = [rb_names.index(FEEDBACK), rb_names.index(AW8697), rb_names.index(TRAILER)]
    additions_before_trailer = positions[0] + 1 == positions[1] and positions[1] + 1 == positions[2]

    unrelated_raw_equal = True
    unrelated_payload_equal = True
    unexpected_changed = []
    for old_entry in old_entries:
        name, of, od, oraw = old_entry
        nf, nd, nraw = rb_by_name[name]
        if name in replacements:
            if od == nd:
                unexpected_changed.append(name.decode() + ':unchanged-replacement')
        else:
            if oraw != nraw:
                unrelated_raw_equal = False
                unexpected_changed.append(name.decode())
            if od != nd:
                unrelated_payload_equal = False

    replacement_metadata_ok = True
    for name in replacements:
        of, _, _ = old_by_name[name]
        nf, _, _ = rb_by_name[name]
        if of[:6] != nf[:6] or of[7:] != nf[7:]:
            replacement_metadata_ok = False

    add_metadata_ok = True
    for name in (FEEDBACK, AW8697):
        f, _, _ = rb_by_name[name]
        if f[1:6] != template[1:6]:
            add_metadata_ok = False

    header_diff = sorted(i for i in range(PAGE) if base_bytes[i] != rb_bytes[i])
    allowed_header = set(range(16, 20)) | set(range(1648, 1652))
    sections_exact = (
        rb['kernel'] == base['kernel']
        and rb['second'] == base['second']
        and rb['recovery_dtbo'] == base['recovery_dtbo']
        and rb_footer == old_footer
        and rb_config == old_config
    )
    load_payload = rb_by_name[LOAD][1]
    dep_payload = rb_by_name[DEP][1]
    load_expected = old_by_name[LOAD][1] + FEEDBACK_ROW + b'\n' + AW8697_ROW + b'\n'
    dep_expected = old_by_name[DEP][1] + FEEDBACK_ROW + b':\n' + AW8697_ROW + b':\n'

    checks = {
        'base_audio_image_identity_exact': len(base_bytes) == BASE_SIZE and sha(base_bytes) == BASE_SHA,
        'kernel_image_readback_exact': rb['kernel'] == base['kernel'] and sha(rb['kernel']) == KERNEL_SHA,
        'hapticbus_dtb_readback_exact': rb['dtb'] == dtb_data and sha(rb['dtb']) == NEW_DTB_SHA,
        'base_dtb_replaced_not_preserved': sha(rb['dtb']) != BASE_DTB_SHA,
        'bootconfig_footer_exact': rb_footer == old_footer,
        'bootconfig_payload_exact': rb_config == old_config,
        'bootconfig_firmware_path_preserved': NEW_FW_PATH in rb_config,
        'msm_kgsl_ko_exact': sha(rb_by_name[KGSL][1]) == KGSL_SHA,
        'tfa98xx_module_exact': sha(rb_by_name[TFA][1]) == TFA_MOD_SHA,
        'tfa_firmware_member_exact': sha(rb_by_name[FW][1]) == FW_SHA and len(rb_by_name[FW][1]) == 3979,
        'sections_exact': sections_exact,
        'second_and_recovery_dtbo_empty': rb['_sizes']['second'] == 0 and rb['_sizes']['recovery_dtbo'] == 0,
        'image_readback_byte_exact': rb_bytes == packed,
        'header_diff_only_ramdisk_and_dtb_sizes': bool(header_diff) and set(header_diff) <= allowed_header
        and struct.unpack_from('<I', rb_bytes, 16)[0] == rb['_sizes']['ramdisk']
        and struct.unpack_from('<I', rb_bytes, 1648)[0] == rb['_sizes']['dtb']
        and all(rb_bytes[i] == base_bytes[i] for i in range(PAGE) if i not in allowed_header),
        'cpio_member_order_preserved': order_exact,
        'additions_immediately_before_trailer': additions_before_trailer,
        'unrelated_cpio_records_raw_identical': unrelated_raw_equal,
        'unrelated_cpio_payloads_identical': unrelated_payload_equal,
        'replacement_metadata_preserved': replacement_metadata_ok,
        'addition_metadata_matches_kgsl_template': add_metadata_ok,
        'modules_load_exact': load_payload == load_expected,
        'modules_dep_exact': dep_payload == dep_expected,
        'module_load_order': load_payload.splitlines()[-2:] == [FEEDBACK_ROW, AW8697_ROW],
        'no_haptic_ko_in_candidate': HAPTIC not in rb_by_name,
        'image_size_within_cap': len(packed) <= CAP,
        'image_size_page_aligned': len(packed) % PAGE == 0,
        'section_extents_consume_image': rb['_end'] == len(rb_bytes),
        'gzip_cpio_readback_ok': len(rb_entries) == len(old_entries) + 2,
        'additions_payload_exact': sha(rb_by_name[FEEDBACK][1]) == FEEDBACK_SHA and sha(rb_by_name[AW8697][1]) == AW8697_SHA,
    }
    failed = [k for k, v in checks.items() if not v]

    records = []
    for i, (name, fields, data, raw) in enumerate(rb_entries):
        if name not in old_by_name:
            status = 'added'
        elif old_by_name[name][1] != data or old_by_name[name][2] != raw:
            status = 'changed'
        else:
            status = 'unchanged'
        records.append({
            'index': i, 'name': name.decode(), 'status': status, 'size': len(data),
            'sha256': sha(data), 'mode': oct(fields[1]), 'uid': fields[2], 'gid': fields[3],
            'nlink': fields[4], 'mtime': fields[5], 'inode': fields[0],
        })

    result = {
        'schema': 'aw8697-hapticbus-image-validation-v1',
        'device_access': False,
        'candidate': {
            'path': str(IMG), 'sha256': sha(packed), 'size_bytes': len(packed),
            'max_size_bytes': CAP, 'headroom_bytes': CAP - len(packed),
        },
        'base_image': {'path': str(BASE_IMG), 'size': len(base_bytes), 'sha256': sha(base_bytes)},
        'dtb': {
            'base_sha256': BASE_DTB_SHA, 'base_size': base['_sizes']['dtb'],
            'candidate_sha256': sha(rb['dtb']), 'candidate_size': rb['_sizes']['dtb'],
            'work_artifact': str(NEW_DTB),
            'delta': 'remove dmas and dma-names from /soc/i2c@a8c000 only',
            'dtb_validation': str(OUT / 'dtb-validation.json'),
        },
        'module_set': {
            'load_order': ['haptic_feedback.ko', 'aw8697.ko'],
            'haptic_ko_excluded': True,
            'modules': [
                {'name': 'haptic_feedback.ko', 'size': len(feedback_data), 'sha256': sha(feedback_data)},
                {'name': 'aw8697.ko', 'size': len(aw8697_data), 'sha256': sha(aw8697_data)},
            ],
        },
        'preserved': {
            'kernel': {'size': rb['_sizes']['kernel'], 'sha256': sha(rb['kernel'])},
            'msm_kgsl_ko': {'sha256': sha(rb_by_name[KGSL][1])},
            'tfa98xx_v6_dlkm_ko': {'sha256': sha(rb_by_name[TFA][1])},
            'tfa98xx_cnt': {'size': len(rb_by_name[FW][1]), 'sha256': sha(rb_by_name[FW][1]), 'path': '/vendor/firmware/tfa98xx.cnt'},
            'bootconfig': {'payload_sha256': sha(rb_config), 'firmware_path': NEW_FW_PATH.decode()},
        },
        'sections': {
            'ramdisk': {'size': rb['_sizes']['ramdisk'], 'sha256': sha(rb['ramdisk'])},
            'dtb': {'size': rb['_sizes']['dtb'], 'sha256': sha(rb['dtb'])},
        },
        'cpio': {
            'member_count_base': len(old_entries),
            'member_count_candidate': len(rb_entries),
            'member_order_preserved': order_exact,
            'unrelated_records_unchanged': unrelated_raw_equal and unrelated_payload_equal,
            'records': records,
        },
        'header_diff_offsets': header_diff,
        'checks': checks,
        'failed_checks': failed,
        'pass': len(failed) == 0,
    }
    VALIDATION.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({
        'pass': result['pass'], 'failed_checks': failed, 'candidate': result['candidate'],
        'header_diff_offsets': header_diff, 'cpio_members': len(rb_entries),
        'unrelated_records_unchanged': unrelated_raw_equal and unrelated_payload_equal,
    }, indent=2))
    return 0 if result['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
