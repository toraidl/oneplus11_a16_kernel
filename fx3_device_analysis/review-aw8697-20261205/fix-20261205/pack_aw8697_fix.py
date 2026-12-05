#!/usr/bin/env python3
"""Pack the fixed AW8697 modules into the pinned KGSL boot image.

Offline-only transformation: add haptic_feedback.ko and aw8697.ko, append the
two rows to modules.load/modules.dep, and prove that every unrelated CPIO
record, the kernel/Image, the DTB and the bootconfig footer stay byte-identical.
The base image is the reviewed stage13 touch+neon4 KSU v3.2.2 KGSL ABI fix.
"""
import gzip
import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
FIX = ROOT / 'fx3_device_analysis/review-aw8697-20261205/fix-20261205'
BASE_IMG = ROOT / 'fx3_device_analysis/review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img'
OUT_IMG = FIX / 'boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-aw8697-fix.img'
VALIDATION = FIX / 'validation/image-validation.json'

BASE_SHA = '31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2'
BASE_SIZE = 98844672
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
DTB_SHA = '3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2'
FOOTER_SHA = '87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c'
KGSL_SHA = 'a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b'
FEEDBACK_SHA = 'b7dca6895369078b5fa1efa9b9e0f5912fcfc2acb48b8f79785e5711d0b0bb83'
AW8697_SHA = '155c9111be2a4a40f0c0bfe439c0acba5f5a1d6392926a48706f79b22856d8b4'
PAGE = 4096
MAX_IMAGE_BYTES = 100663296

MODDIR = b'lib/modules/5.15/'
LOAD = MODDIR + b'modules.load'
DEP = MODDIR + b'modules.dep'
KGSL = MODDIR + b'msm_kgsl.ko'
FEEDBACK = MODDIR + b'haptic_feedback.ko'
AW8697 = MODDIR + b'aw8697.ko'
HAPTIC = MODDIR + b'haptic.ko'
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


def entry_info(index, entry, base_by_name):
    name, fields, data, raw = entry
    if name not in base_by_name:
        status = 'added'
    elif base_by_name[name][1] != data or base_by_name[name][2] != raw:
        status = 'changed'
    else:
        status = 'unchanged'
    return {
        'index': index,
        'name': name.decode(),
        'status': status,
        'size': len(data),
        'sha256': sha(data),
        'mode': oct(fields[1]),
        'uid': fields[2],
        'gid': fields[3],
        'nlink': fields[4],
        'mtime': fields[5],
        'inode': fields[0],
    }


def main():
    for path in (BASE_IMG, FIX / 'aw8697.ko', FIX / 'haptic_feedback.ko'):
        need(path.is_file(), f'missing input {path}')
    base_bytes = BASE_IMG.read_bytes()
    need(len(base_bytes) == BASE_SIZE and sha(base_bytes) == BASE_SHA, 'base image identity mismatch')
    feedback_data = (FIX / 'haptic_feedback.ko').read_bytes()
    aw8697_data = (FIX / 'aw8697.ko').read_bytes()
    need(sha(feedback_data) == FEEDBACK_SHA, 'haptic_feedback.ko hash mismatch')
    need(sha(aw8697_data) == AW8697_SHA, 'aw8697.ko hash mismatch')

    base = sections(base_bytes)
    need(sha(base['kernel']) == KERNEL_SHA, 'kernel/Image hash mismatch')
    need(sha(base['dtb']) == DTB_SHA, 'DTB hash mismatch')
    need(base['_sizes']['second'] == 0 and base['_sizes']['recovery_dtbo'] == 0, 'unexpected second/recovery_dtbo sections')
    old_archive, old_footer, old_config = split_footer(base['ramdisk'])
    need(sha(old_footer) == FOOTER_SHA, 'bootconfig footer hash mismatch')
    old_entries = list(entries(gzip.decompress(old_archive)))
    old_by_name = {name: (fields, data, raw) for name, fields, data, raw in old_entries}
    need(len(old_by_name) == len(old_entries), 'duplicate CPIO names unsupported')
    for key in (LOAD, DEP, KGSL):
        need(key in old_by_name, f'missing required base member {key!r}')
    need(FEEDBACK not in old_by_name and AW8697 not in old_by_name and HAPTIC not in old_by_name, 'AW8697 members unexpectedly already present')
    need(sha(old_by_name[KGSL][1]) == KGSL_SHA, 'base msm_kgsl.ko hash mismatch')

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
    compressed = gzip.compress(cpio_raw, compresslevel=9, mtime=0)
    compressed += bytes(-len(compressed) % 4)
    new_ramdisk = compressed + old_footer
    header = bytearray(base_bytes[:PAGE])
    struct.pack_into('<I', header, 16, len(new_ramdisk))
    parts = (base['kernel'], new_ramdisk, base['second'], base['recovery_dtbo'], base['dtb'])
    packed = bytes(header) + b''.join(pad_page(part) for part in parts)
    need(len(packed) <= MAX_IMAGE_BYTES, f'image overflow: {len(packed)} > {MAX_IMAGE_BYTES}')
    OUT_IMG.write_bytes(packed)
    OUT_IMG.with_suffix('.img.sha256').write_text(f'{sha(packed)}  {OUT_IMG.name}\n')

    # Full independent readback and byte-level validation.
    rb_bytes = OUT_IMG.read_bytes()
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
    addition_positions = [rb_names.index(FEEDBACK), rb_names.index(AW8697), rb_names.index(TRAILER)]
    additions_before_trailer_in_order = addition_positions[0] + 1 == addition_positions[1] and addition_positions[1] + 1 == addition_positions[2]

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
        # namesize is unchanged; filesize necessarily reflects the updated payload.
        if of[:6] != nf[:6] or of[7:] != nf[7:]:
            replacement_metadata_ok = False

    add_metadata_ok = True
    for name in (FEEDBACK, AW8697):
        f, _, _ = rb_by_name[name]
        if f[1:6] != template[1:6]:
            add_metadata_ok = False

    header_diff = sorted(i for i in range(PAGE) if base_bytes[i] != rb_bytes[i])
    sections_exact = (
        rb['kernel'] == base['kernel']
        and rb['dtb'] == base['dtb']
        and rb['second'] == base['second']
        and rb['recovery_dtbo'] == base['recovery_dtbo']
        and rb_footer == old_footer
        and rb_config == old_config
    )
    sizes_exact = rb['_sizes']['kernel'] == base['_sizes']['kernel'] and rb['_sizes']['dtb'] == base['_sizes']['dtb']

    load_payload = rb_by_name[LOAD][1]
    dep_payload = rb_by_name[DEP][1]
    load_expected = old_by_name[LOAD][1] + FEEDBACK_ROW + b'\n' + AW8697_ROW + b'\n'
    dep_expected = old_by_name[DEP][1] + FEEDBACK_ROW + b':\n' + AW8697_ROW + b':\n'

    checks = {
        'base_image_identity_exact': len(base_bytes) == BASE_SIZE and sha(base_bytes) == BASE_SHA,
        'kernel_image_readback_exact': rb['kernel'] == base['kernel'] and sha(rb['kernel']) == KERNEL_SHA,
        'dtb_readback_exact': rb['dtb'] == base['dtb'] and sha(rb['dtb']) == DTB_SHA,
        'bootconfig_footer_exact': rb_footer == old_footer and sha(rb_footer) == FOOTER_SHA,
        'bootconfig_payload_exact': rb_config == old_config,
        'msm_kgsl_ko_exact': sha(rb_by_name[KGSL][1]) == KGSL_SHA,
        'sections_exact': sections_exact,
        'section_sizes_exact': sizes_exact,
        'second_and_recovery_dtbo_empty': rb['_sizes']['second'] == 0 and rb['_sizes']['recovery_dtbo'] == 0,
        'image_readback_byte_exact': rb_bytes == packed,
        'header_diff_only_ramdisk_size': bool(header_diff) and set(header_diff) <= {16, 17, 18, 19}
        and struct.unpack_from('<I', rb_bytes, 16)[0] == rb['_sizes']['ramdisk']
        and all(rb_bytes[i] == base_bytes[i] for i in range(PAGE) if i not in (16, 17, 18, 19)),
        'cpio_member_order_preserved': order_exact,
        'additions_immediately_before_trailer': additions_before_trailer_in_order,
        'unrelated_cpio_records_raw_identical': unrelated_raw_equal,
        'unrelated_cpio_payloads_identical': unrelated_payload_equal,
        'replacement_metadata_preserved': replacement_metadata_ok,
        'addition_metadata_matches_kgsl_template': add_metadata_ok,
        'modules_load_exact': load_payload == load_expected,
        'modules_dep_exact': dep_payload == dep_expected,
        'no_haptic_ko_in_candidate': HAPTIC not in rb_by_name,
        'image_size_within_cap': len(packed) <= MAX_IMAGE_BYTES,
        'image_size_page_aligned': len(packed) % PAGE == 0,
        'section_extents_consume_image': rb['_end'] == len(rb_bytes),
        'gzip_cpio_readback_ok': len(rb_entries) == len(old_entries) + 2,
        'additions_payload_exact': sha(rb_by_name[FEEDBACK][1]) == FEEDBACK_SHA and sha(rb_by_name[AW8697][1]) == AW8697_SHA,
    }
    failed = [k for k, v in checks.items() if not v]

    records = [entry_info(i, e, old_by_name) for i, e in enumerate(rb_entries)]
    result = {
        'schema': 'aw8697-fix-image-validation-v1',
        'device_access': False,
        'candidate': {
            'path': str(OUT_IMG),
            'sha256': sha(packed),
            'size_bytes': len(packed),
            'max_size_bytes': MAX_IMAGE_BYTES,
            'headroom_bytes': MAX_IMAGE_BYTES - len(packed),
        },
        'base_image': {'path': str(BASE_IMG), 'size': len(base_bytes), 'sha256': sha(base_bytes)},
        'module_set': {
            'load_order': ['haptic_feedback.ko', 'aw8697.ko'],
            'haptic_ko_excluded': True,
            'haptic_ko_reason': 'shares the awinic,aw8697_haptic compatible and may win probe ordering',
            'modules': [
                {'name': 'haptic_feedback.ko', 'path': str(FIX / 'haptic_feedback.ko'), 'size': len(feedback_data), 'sha256': sha(feedback_data)},
                {'name': 'aw8697.ko', 'path': str(FIX / 'aw8697.ko'), 'size': len(aw8697_data), 'sha256': sha(aw8697_data)},
            ],
        },
        'sections': {
            'kernel': {'size': rb['_sizes']['kernel'], 'sha256': sha(rb['kernel'])},
            'ramdisk': {'size': rb['_sizes']['ramdisk'], 'sha256': sha(rb['ramdisk'])},
            'second': {'size': rb['_sizes']['second']},
            'recovery_dtbo': {'size': rb['_sizes']['recovery_dtbo']},
            'dtb': {'size': rb['_sizes']['dtb'], 'sha256': sha(rb['dtb'])},
        },
        'bootconfig': {'footer_sha256': sha(rb_footer), 'payload_sha256': sha(rb_config), 'payload_size': len(rb_config)},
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
    VALIDATION.parent.mkdir(exist_ok=True)
    VALIDATION.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({
        'pass': result['pass'],
        'failed_checks': failed,
        'candidate': result['candidate'],
        'header_diff_offsets': header_diff,
        'cpio_members': len(rb_entries),
        'unrelated_records_unchanged': unrelated_raw_equal and unrelated_payload_equal,
    }, indent=2))
    return 0 if result['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
