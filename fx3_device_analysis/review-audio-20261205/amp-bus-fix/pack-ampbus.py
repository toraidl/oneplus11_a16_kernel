#!/usr/bin/env python3
"""Pack the i2c@884000 amp-bus DTB repair into the pinned KGSL candidate.

Only the DTB payload and its boot-header size field change.  The kernel Image,
ramdisk bytes, bootconfig footer, CPIO records, KGSL module and all other boot
sections are byte-carried from the pinned base image.  Offline only.
"""
import gzip
import hashlib
import json
import struct
import zlib
from pathlib import Path

OUT = Path('/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix')
W = OUT / 'work'
BASE_IMG = Path('/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img')
KGSL_MODULE = Path('/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/kgsl-fix/msm_kgsl.ko')
PATCHED_DTB = W / 'ampbus-raw.dtb'
DTB_VALIDATION = OUT / 'dtb-validation.json'
OUT_IMG = OUT / 'boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus.img'
PAGE = 4096
MAX_IMAGE_BYTES = 100663296
BASE_IMG_SHA = '31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2'
BASE_KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
BASE_RAMDISK_SHA = 'd75aacff61152b2640cb58f5d58e9aa839b15398516328afea2c8312f6bf8875'
BASE_DTB_SHA = '3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2'
FOOTER_SHA = '87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c'
KGSL_MODULE_SHA = 'a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b'
MSM_KGSL = b'lib/modules/5.15/msm_kgsl.ko'
TFA98XX = b'lib/modules/5.15/tfa98xx-v6_dlkm.ko'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sha_file(path):
    return sha(path.read_bytes())


def pad(data):
    return data + bytes(-len(data) % PAGE)


def align4(value):
    return (value + 3) & ~3


def page_padded_len(size):
    return (size + PAGE - 1) // PAGE * PAGE


def sections(image):
    if image[:8] != b'ANDROID!':
        raise ValueError('missing ANDROID! magic')
    page = struct.unpack_from('<I', image, 36)[0]
    version = struct.unpack_from('<I', image, 40)[0]
    header_size = struct.unpack_from('<I', image, 1644)[0]
    if (page, version, header_size) != (PAGE, 2, 1660):
        raise ValueError(f'unexpected boot header page={page} version={version} header={header_size}')
    sizes = {name: struct.unpack_from('<I', image, off)[0] for name, off in (
        ('kernel', 8), ('ramdisk', 16), ('second', 24), ('recovery_dtbo', 1632), ('dtb', 1648))}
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
        raise ValueError('bootconfig trailer missing')
    footer_pos = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from('<II', ramdisk, footer_pos)
    config = ramdisk[footer_pos - size:footer_pos]
    if sum(config) & 0xffffffff != checksum:
        raise ValueError('bootconfig checksum mismatch')
    return ramdisk[:footer_pos - size], ramdisk[footer_pos - size:], config


def gzip_member_length(buf):
    decoder = zlib.decompressobj(31)
    decoder.decompress(buf)
    decoder.flush()
    if not decoder.eof:
        raise ValueError('ramdisk gzip member incomplete')
    return len(buf) - len(decoder.unused_data)


def cpio_entries(raw):
    pos = 0
    while True:
        if pos + 110 > len(raw) or raw[pos:pos + 6] != b'070701':
            raise ValueError(f'bad newc magic at {pos}')
        fields = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        name = raw[pos + 110:pos + 110 + fields[11] - 1]
        content_start = align4(pos + 110 + fields[11])
        end = align4(content_start + fields[6])
        yield name, fields, raw[content_start:content_start + fields[6]], raw[pos:end]
        pos = end
        if name == b'TRAILER!!!':
            if any(raw[pos:]):
                raise ValueError('nonzero data after TRAILER!!!')
            return


def parse_archive(archive):
    gz_len = gzip_member_length(archive)
    compressed = archive[:gz_len]
    padding = archive[gz_len:]
    if any(padding):
        raise ValueError('nonzero gzip padding before bootconfig')
    raw = gzip.decompress(compressed)
    return compressed, padding, raw, list(cpio_entries(raw))


def fail(message):
    raise SystemExit(message)


def main():
    for path in (BASE_IMG, KGSL_MODULE, PATCHED_DTB, DTB_VALIDATION):
        if not path.is_file():
            fail(f'missing required input: {path}')
    dtb_validation = json.loads(DTB_VALIDATION.read_text())
    if dtb_validation.get('result') != 'PASS':
        fail('dtb-validation.json is not PASS')
    patched_dtb = PATCHED_DTB.read_bytes()
    expected_patched_sha = dtb_validation['artifacts']['patched_dtb']['sha256']
    if sha(patched_dtb) != expected_patched_sha:
        fail('patched DTB hash does not match dtb-validation.json')

    base_bytes = BASE_IMG.read_bytes()
    if sha(base_bytes) != BASE_IMG_SHA:
        fail('KGSL base image hash mismatch')
    base = sections(base_bytes)
    if sha(base['kernel']) != BASE_KERNEL_SHA:
        fail('base kernel hash mismatch')
    if sha(base['ramdisk']) != BASE_RAMDISK_SHA:
        fail('base ramdisk hash mismatch')
    if sha(base['dtb']) != BASE_DTB_SHA:
        fail('base DTB hash mismatch')
    if base['_sizes']['second'] or base['_sizes']['recovery_dtbo']:
        fail('unexpected second or recovery_dtbo section in base')
    if not patched_dtb or len(patched_dtb) >= len(base['dtb']):
        fail('patched DTB must be present and smaller than base DTB')

    base_archive, base_footer, base_config = split_footer(base['ramdisk'])
    if sha(base_footer) != FOOTER_SHA:
        fail('base bootconfig footer hash mismatch')
    base_compressed, base_gz_padding, base_cpio_raw, base_records = parse_archive(base_archive)
    base_map = {name: (fields, data, raw) for name, fields, data, raw in base_records}
    if MSM_KGSL not in base_map or TFA98XX not in base_map:
        fail('base ramdisk lacks msm_kgsl.ko or tfa98xx-v6_dlkm.ko')
    if sha(base_map[MSM_KGSL][1]) != KGSL_MODULE_SHA:
        fail('base ramdisk msm_kgsl.ko is not the KGSL ABI-fix module')
    if KGSL_MODULE.read_bytes() != base_map[MSM_KGSL][1]:
        fail('base ramdisk msm_kgsl.ko differs from the KGSL delivery artifact')

    header = bytearray(base_bytes[:PAGE])
    struct.pack_into('<I', header, 1648, len(patched_dtb))
    packed = bytes(header) + b''.join(pad(x) for x in (
        base['kernel'], base['ramdisk'], base['second'], base['recovery_dtbo'], patched_dtb))
    if len(packed) > MAX_IMAGE_BYTES:
        fail(f'image overflow: {len(packed)} > {MAX_IMAGE_BYTES}')
    OUT_IMG.write_bytes(packed)
    out_sha = sha(packed)
    OUT_IMG.with_suffix('.img.sha256').write_text(f'{out_sha}  {OUT_IMG.name}\n')

    readback_bytes = OUT_IMG.read_bytes()
    rb = sections(readback_bytes)
    rb_archive, rb_footer, rb_config = split_footer(rb['ramdisk'])
    rb_compressed, rb_gz_padding, rb_cpio_raw, rb_records = parse_archive(rb_archive)
    rb_map = {name: (fields, data, raw) for name, fields, data, raw in rb_records}

    base_names = [x[0] for x in base_records]
    rb_names = [x[0] for x in rb_records]
    added = sorted((set(rb_names) - set(base_names)).__iter__())
    removed = sorted((set(base_names) - set(rb_names)).__iter__())
    common = set(base_names) & set(rb_names)
    payload_diffs = sorted(name for name in common if base_map[name][1] != rb_map[name][1])
    metadata_diffs = sorted(name for name in common if base_map[name][0] != rb_map[name][0])
    raw_record_diffs = sorted(name for name in common if base_map[name][2] != rb_map[name][2])
    header_diff = sorted(i for i in range(PAGE) if base_bytes[i] != packed[i])
    preceding_names = ('kernel', 'ramdisk', 'second', 'recovery_dtbo')
    dtb_offset = PAGE + sum(page_padded_len(base['_sizes'][name]) for name in preceding_names)
    base_dtb_padded_size = page_padded_len(len(base['dtb']))
    patched_dtb_padded_size = page_padded_len(len(patched_dtb))
    patched_padding_start = dtb_offset + len(patched_dtb)
    patched_padding_end = dtb_offset + patched_dtb_padded_size
    dtb_padding_zero = all(x == 0 for x in packed[patched_padding_start:patched_padding_end])

    checks = {
        'output_readback_file_exact': readback_bytes == packed and sha(readback_bytes) == out_sha,
        'android_magic': packed[:8] == b'ANDROID!',
        'boot_v2_page4096_header1660': True,
        'kernel_readback_byte_identical': rb['kernel'] == base['kernel'] and sha(rb['kernel']) == BASE_KERNEL_SHA,
        'ramdisk_readback_byte_identical': rb['ramdisk'] == base['ramdisk'] and sha(rb['ramdisk']) == BASE_RAMDISK_SHA,
        'dtb_readback_exact_patched': rb['dtb'] == patched_dtb and sha(rb['dtb']) == expected_patched_sha,
        'second_readback_byte_identical': rb['second'] == base['second'],
        'recovery_dtbo_readback_byte_identical': rb['recovery_dtbo'] == base['recovery_dtbo'],
        'second_recovery_empty': rb['_sizes']['second'] == 0 and rb['_sizes']['recovery_dtbo'] == 0,
        'bootconfig_footer_byte_identical': rb_footer == base_footer and sha(rb_footer) == FOOTER_SHA,
        'bootconfig_payload_byte_identical': rb_config == base_config,
        'gzip_member_byte_identical': rb_compressed == base_compressed,
        'gzip_padding_byte_identical': rb_gz_padding == base_gz_padding,
        'cpio_member_order_exact': rb_names == base_names,
        'cpio_no_added_or_removed_members': not added and not removed,
        'cpio_payloads_all_byte_identical': not payload_diffs,
        'cpio_metadata_all_byte_identical': not metadata_diffs,
        'cpio_raw_records_all_byte_identical': not raw_record_diffs,
        'msm_kgsl_payload_preserved': sha(rb_map[MSM_KGSL][1]) == KGSL_MODULE_SHA and rb_map[MSM_KGSL][1] == base_map[MSM_KGSL][1],
        'tfa98xx_module_present_and_preserved': TFA98XX in rb_map and rb_map[TFA98XX][1] == base_map[TFA98XX][1],
        'header_only_dtb_size_field_changed': packed[:1648] == base_bytes[:1648] and packed[1652:PAGE] == base_bytes[1652:PAGE] and set(header_diff) <= set(range(1648, 1652)),
        'all_non_dtb_bytes_before_dtb_section_identical': packed[1652:dtb_offset] == base_bytes[1652:dtb_offset],
        'dtb_section_padding_is_zero': dtb_padding_zero,
        'dtb_padded_section_size_unchanged': patched_dtb_padded_size == base_dtb_padded_size,
        'section_extents_exact': rb['_end'] == len(packed),
        'under_size_cap': len(packed) <= MAX_IMAGE_BYTES,
    }
    result = {
        'result': 'PASS' if all(checks.values()) else 'FAIL',
        'base_image': str(BASE_IMG),
        'base_sha256': BASE_IMG_SHA,
        'base_size': len(base_bytes),
        'output': str(OUT_IMG),
        'output_size': len(packed),
        'output_sha256': out_sha,
        'growth_vs_base': len(packed) - len(base_bytes),
        'size_cap': MAX_IMAGE_BYTES,
        'component_hashes': {
            'kernel': sha(rb['kernel']),
            'ramdisk': sha(rb['ramdisk']),
            'dtb': sha(rb['dtb']),
            'base_dtb': sha(base['dtb']),
            'footer': sha(rb_footer),
            'gzip_member': sha(rb_compressed),
        },
        'dtb': {
            'patched_dtb': str(PATCHED_DTB),
            'patched_dtb_sha256': sha(patched_dtb),
            'patched_dtb_size': len(patched_dtb),
            'base_dtb_size': len(base['dtb']),
            'size_reduction': len(base['dtb']) - len(patched_dtb),
            'dtb_section_offset': dtb_offset,
            'base_dtb_padded_section_size': base_dtb_padded_size,
            'patched_dtb_padded_section_size': patched_dtb_padded_size,
            'patched_dtb_padding_bytes': patched_dtb_padded_size - len(patched_dtb),
            'dtb_validation': str(DTB_VALIDATION),
        },
        'cpio': {
            'member_count': len(rb_records),
            'member_order_exact': rb_names == base_names,
            'added': [x.decode() for x in added],
            'removed': [x.decode() for x in removed],
            'payload_diffs': [x.decode() for x in payload_diffs],
            'metadata_diffs': [x.decode() for x in metadata_diffs],
            'raw_record_diffs': [x.decode() for x in raw_record_diffs],
            'msm_kgsl_sha256': sha(rb_map[MSM_KGSL][1]),
            'tfa98xx_v6_dlkm_sha256': sha(rb_map[TFA98XX][1]),
            'modules_load_sha256': sha(rb_map[b'lib/modules/5.15/modules.load'][1]) if b'lib/modules/5.15/modules.load' in rb_map else None,
        },
        'header_diff_offsets': header_diff,
        'checks': checks,
        'boot_command': f'fastboot boot {OUT_IMG}',
        'device_access': 'none; no adb, fastboot, flash, partition write or device operation performed',
    }
    (OUT / 'validation.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps({
        'result': result['result'],
        'output': str(OUT_IMG),
        'size': len(packed),
        'sha256': out_sha,
        'growth_vs_base': len(packed) - len(base_bytes),
        'cpio_members': len(rb_records),
        'header_diff_offsets': header_diff,
    }, indent=2))
    return 0 if result['result'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
