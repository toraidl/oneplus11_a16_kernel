#!/usr/bin/env python3
"""Pack the rebuilt oplus_hans.ko into the verified KSU 3.2.2 + KGSL boot image.

Offline only: no device, no flashing. The kernel Image, DTBO, bootconfig
footer and every untouched CPIO member stay byte-identical.

Adds:
  lib/modules/5.15/oplus_hans.ko          (new member, 0644 root:root)
  lib/modules/5.15/modules.load          (+ "oplus_hans.ko\\n")
  lib/modules/5.15/modules.dep           (+ "oplus_hans.ko:\\n")
"""
import gzip
import hashlib
import json
import struct
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
BASE_IMG = Path('/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/'
                'kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img')
MODULE = D / 'out/oplus_hans.ko'
OUT = D / 'boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-hans.img'

BASE_SHA = '31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2'
BASE_SIZE = 98844672
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
KGSL_SHA = 'a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b'
DTB_SHA = '3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2'
FOOTER_SHA = '87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c'
PAGE = 4096
MAX_IMAGE_BYTES = 100663296

KO_NAME = b'lib/modules/5.15/oplus_hans.ko'
LOAD_NAME = b'lib/modules/5.15/modules.load'
DEP_NAME = b'lib/modules/5.15/modules.dep'
TEMPLATE_NAME = b'lib/modules/5.15/fx3e5d8_observer.ko'
KGSL_NAME = b'lib/modules/5.15/msm_kgsl.ko'
BOOTOPT_MAGIC = b'#BOOTCONFIG\n'


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def align4(n):
    return (n + 3) & ~3


def pad_page(data):
    return data + bytes(-len(data) % PAGE)


def parse_cpio(raw):
    """Yield (name, fields, payload, raw_record); records are kept verbatim."""
    pos = 0
    while True:
        if raw[pos:pos + 6] != b'070701':
            raise ValueError(f'bad newc magic at {pos}')
        fields = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        name_end = pos + 110 + fields[11]
        name = raw[pos + 110:name_end - 1]
        if raw[name_end - 1] != 0 or not name:
            raise ValueError('malformed cpio name')
        content = align4(name_end)
        end = align4(content + fields[6])
        if end > len(raw):
            raise ValueError('truncated cpio record')
        yield name, fields, raw[content:content + fields[6]], raw[pos:end]
        pos = end
        if name == b'TRAILER!!!':
            if any(raw[pos:]):
                raise ValueError('trailing bytes after TRAILER!!!')
            return


def cpio_record(fields, name, data):
    fields = list(fields)
    nb = name + b'\0'
    fields[6], fields[11] = len(data), len(nb)
    prefix = b'070701' + b''.join(f'{v:08x}'.encode() for v in fields) + nb
    prefix += bytes(align4(len(prefix)) - len(prefix))
    return prefix + data + bytes(-len(data) % 4)


def boot_sections(image):
    if image[:8] != b'ANDROID!':
        raise ValueError('missing ANDROID! magic')
    page = struct.unpack_from('<I', image, 36)[0]
    version = struct.unpack_from('<I', image, 40)[0]
    hdr = struct.unpack_from('<I', image, 1644)[0]
    if (page, version, hdr) != (PAGE, 2, 1660):
        raise ValueError(f'unexpected boot header page={page} version={version} hdr={hdr}')
    sizes = {n: struct.unpack_from('<I', image, o)[0] for n, o in
             (('kernel', 8), ('ramdisk', 16), ('second', 24),
              ('recovery_dtbo', 1632), ('dtb', 1648))}
    out, off = {'_sizes': sizes}, PAGE
    for name in ('kernel', 'ramdisk', 'second', 'recovery_dtbo', 'dtb'):
        out[name] = image[off:off + sizes[name]]
        off += (sizes[name] + PAGE - 1) // PAGE * PAGE
    out['_end'] = off
    return out


def split_bootconfig(ramdisk):
    if not ramdisk.endswith(BOOTOPT_MAGIC):
        raise ValueError('bootconfig trailer missing')
    footer_pos = len(ramdisk) - len(BOOTOPT_MAGIC) - 8
    size, checksum = struct.unpack_from('<II', ramdisk, footer_pos)
    config = ramdisk[footer_pos - size:footer_pos]
    if sum(config) & 0xffffffff != checksum:
        raise ValueError('bootconfig checksum mismatch')
    return ramdisk[:footer_pos - size], ramdisk[footer_pos - size:], config


def fail(msg):
    raise SystemExit(f'FAIL: {msg}')


def main():
    if not MODULE.is_file() or not MODULE.stat().st_size:
        fail('out/oplus_hans.ko missing')
    ko = MODULE.read_bytes()
    base_bytes = BASE_IMG.read_bytes()
    if sha256(base_bytes) != BASE_SHA or len(base_bytes) != BASE_SIZE:
        fail('base image identity mismatch')
    base = boot_sections(base_bytes)
    if sha256(base['kernel']) != KERNEL_SHA:
        fail('kernel Image hash mismatch')
    if sha256(base['dtb']) != DTB_SHA:
        fail('dtb hash mismatch')
    if base['_sizes']['second'] or base['_sizes']['recovery_dtbo']:
        fail('unexpected second/recovery_dtbo')
    archive, footer, config = split_bootconfig(base['ramdisk'])
    if sha256(footer) != FOOTER_SHA:
        fail('bootconfig footer hash mismatch')

    records = list(parse_cpio(gzip.decompress(archive)))
    names = [r[0] for r in records]
    for need in (LOAD_NAME, DEP_NAME, KGSL_NAME):
        if names.count(need) != 1:
            fail(f'base cpio entry {need!r} missing/duplicated')
    if KO_NAME in names:
        fail('oplus_hans.ko already present in base ramdisk')
    by_name = {n: f for n, f, _, _ in records}
    payloads = {n: d for n, _, d, _ in records}
    if sha256(payloads[KGSL_NAME]) != KGSL_SHA:
        fail('base msm_kgsl.ko is not the expected a688a055 build')

    # Replacement payloads: original content + one appended line each.
    load = payloads[LOAD_NAME]
    if not load.endswith(b'\n'):
        load += b'\n'
    load += b'oplus_hans.ko\n'
    dep = payloads[DEP_NAME]
    if not dep.endswith(b'\n'):
        dep += b'\n'
    dep += b'oplus_hans.ko:\n'
    if b'oplus_hans' in payloads[DEP_NAME] or b'oplus_hans' in payloads[LOAD_NAME]:
        fail('base module lists already reference oplus_hans')

    template = by_name[TEMPLATE_NAME]
    if template[1] != 0o100644 or template[4] != 1:
        fail('module template metadata unexpected')
    inode = 1 + max(f[0] for _, f, _, _ in records)

    new_records = []
    for name, fields, payload, raw in records:
        if name == LOAD_NAME:
            raw = cpio_record(fields, name, load)
        elif name == DEP_NAME:
            raw = cpio_record(fields, name, dep)
        elif name == b'TRAILER!!!':
            f = list(template)
            f[0] = inode
            new_records.append(cpio_record(f, KO_NAME, ko))
        new_records.append(raw)
    cpio = b''.join(new_records)

    compressed = gzip.compress(cpio, compresslevel=9, mtime=0)
    compressed += bytes(-len(compressed) % 4)
    new_ramdisk = compressed + footer
    if len(new_ramdisk) % 4:
        fail('ramdisk not 4-byte aligned')

    header = bytearray(base_bytes[:PAGE])
    struct.pack_into('<I', header, 16, len(new_ramdisk))
    packed = bytes(header) + pad_page(base['kernel']) + pad_page(new_ramdisk) \
        + pad_page(base['second']) + pad_page(base['recovery_dtbo']) + pad_page(base['dtb'])
    if len(packed) > MAX_IMAGE_BYTES:
        fail(f'image overflow: {len(packed)} > {MAX_IMAGE_BYTES}')
    if OUT.exists():
        fail(f'refusing to overwrite existing candidate {OUT}')
    OUT.write_bytes(packed)

    # ---- readback verification ---------------------------------------------
    rb = boot_sections(packed)
    rb_archive, rb_footer, rb_config = split_bootconfig(rb['ramdisk'])
    new = list(parse_cpio(gzip.decompress(rb_archive)))
    old = records

    order_ok = ([r[0] for r in new if r[0] != KO_NAME] == [r[0] for r in old]
                and [r[0] for r in new][-2:] == [KO_NAME, b'TRAILER!!!']
                and [r[0] for r in new].index(KO_NAME) == len(new) - 2)
    touched = {LOAD_NAME, DEP_NAME, KO_NAME}
    unrelated_identical = True
    metadata_ok = True
    payload_diffs = []
    for o, n in zip([r for r in old if r[0] != b'TRAILER!!!'],
                    [r for r in new if r[0] != b'TRAILER!!!' and r[0] != KO_NAME]):
        if o[0] != n[0]:
            metadata_ok = False
            continue
        if o[0] not in touched and o[3] != n[3]:
            unrelated_identical = False
        if o[0] in (LOAD_NAME, DEP_NAME):
            # size field (index 6) is allowed to change, everything else is not
            if o[1][:6] != n[1][:6] or o[1][7:] != n[1][7:]:
                metadata_ok = False
        if o[2] != n[2]:
            payload_diffs.append(o[0].decode())
    new_map = {r[0]: r for r in new}
    if new_map[LOAD_NAME][2] != load or new_map[DEP_NAME][2] != dep:
        fail('modules.load/modules.dep readback mismatch')
    if new_map[KO_NAME][2] != ko:
        fail('oplus_hans.ko readback mismatch')
    nf = new_map[KO_NAME][1]
    if nf[1:6] != list(template[1:6]) or nf[7:11] != list(template[7:11]) or \
            nf[12:] != list(template[12:]):
        fail('oplus_hans.ko metadata not taken from template')
    if sha256(payloads[KGSL_NAME]) != sha256(new_map[KGSL_NAME][2]):
        fail('msm_kgsl.ko payload changed')
    header_diff = sorted(i for i in range(PAGE) if base_bytes[i] != packed[i])

    checks = {
        'android_magic': packed[:8] == b'ANDROID!',
        'boot_v2_page4096_header1660': True,
        'base_identity_sha256_and_size': sha256(base_bytes) == BASE_SHA,
        'header_diff_only_ramdisk_size_bytes_16_to_19': set(header_diff) <= set(range(16, 20)),
        'kernel_readback_exact': rb['kernel'] == base['kernel'] and sha256(rb['kernel']) == KERNEL_SHA,
        'dtb_readback_exact': rb['dtb'] == base['dtb'] and sha256(rb['dtb']) == DTB_SHA,
        'bootconfig_footer_exact': rb_footer == footer and sha256(rb_footer) == FOOTER_SHA,
        'bootconfig_payload_exact': rb_config == config,
        'second_recovery_empty': rb['_sizes']['second'] == 0 and rb['_sizes']['recovery_dtbo'] == 0,
        'section_extents_exact': rb['_end'] == len(packed),
        'cpio_member_order_exact_with_hans_appended': order_ok,
        'cpio_only_expected_payloads_differ': payload_diffs == sorted([LOAD_NAME.decode(), DEP_NAME.decode()]) or
                                              set(payload_diffs) == {LOAD_NAME.decode(), DEP_NAME.decode()},
        'cpio_unrelated_records_byte_identical': unrelated_identical,
        'cpio_metadata_exact_except_list_filesize': metadata_ok,
        'oplus_hans_member_readback_exact': new_map[KO_NAME][2] == ko,
        'msm_kgsl_payload_identical': new_map[KGSL_NAME][2] == payloads[KGSL_NAME],
        'modules_load_has_hans_last': load.splitlines()[-1] == b'oplus_hans.ko',
        'modules_dep_has_hans_last': dep.splitlines()[-1] == b'oplus_hans.ko:',
        'under_size_cap': len(packed) <= MAX_IMAGE_BYTES,
    }
    result = {
        'result': 'PASS' if all(checks.values()) else 'FAIL',
        'base_image': str(BASE_IMG),
        'base_sha256': BASE_SHA,
        'base_size': len(base_bytes),
        'output': str(OUT),
        'output_size': len(packed),
        'output_sha256': sha256(packed),
        'growth_vs_base': len(packed) - len(base_bytes),
        'size_cap': MAX_IMAGE_BYTES,
        'headroom_bytes': MAX_IMAGE_BYTES - len(packed),
        'module': str(MODULE),
        'module_sha256': sha256(ko),
        'module_size': len(ko),
        'module_cpio_path': 'lib/modules/5.15/oplus_hans.ko',
        'component_hashes': {
            'kernel': sha256(rb['kernel']),
            'ramdisk': sha256(rb['ramdisk']),
            'dtb': sha256(rb['dtb']),
            'footer': sha256(rb_footer),
        },
        'payload_diffs': sorted(payload_diffs),
        'header_diff_offsets': header_diff,
        'appended': {'modules.load': 'oplus_hans.ko',
                     'modules.dep': 'oplus_hans.ko:'},
        'checks': checks,
        'boot_command': f'fastboot boot {OUT}',
    }
    (D / 'build/pack-validation.json').write_text(
        json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'result': result['result'], 'output': str(OUT),
                      'size': len(packed), 'sha256': result['output_sha256'],
                      'growth_vs_base': result['growth_vs_base'],
                      'headroom_bytes': result['headroom_bytes'],
                      'payload_diffs': sorted(payload_diffs),
                      'checks': checks}, indent=2, sort_keys=True))
    return 0 if result['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
