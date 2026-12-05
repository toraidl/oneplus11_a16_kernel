#!/usr/bin/env python3
"""Pack the upstream KernelSU v3.2.2 Image onto the exact touch-neon4 boot base.

Offline only: no device access and no modification of the base image.
"""
import gzip
import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
IMPL = ROOT / 'fx3_device_analysis/review-ksu-20261205/impl'
BASE_IMG = ROOT / 'fx3_device_analysis/review-touch-geni-20261205/touch-neon4/boot-stage13-touch-neon4.img'
OUT_IMG = IMPL / 'boot-stage13-touch-neon4-ksu-v3.2.2.img'
PAGE = 4096
MAX_IMAGE_BYTES = 100663296
BASE_SHA = '775f4250d68dc3707e9a390bf19d4a8a21b001e078e2bcae113217b17bee2209'
BASE_KERNEL_SHA = 'c64f82f99ab3632425696ecd05cb28cbe0e8937e87d3fa947ea2cbc982cca5ce'
RAMDISK_SHA = '4934fc3d80d72d77a680d983d1b431aefdd54d1720d87b59349a498d6869c1ce'
DTB_SHA = '3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2'
FOOTER_SHA = '87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c'


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pad(b):
    return b + bytes(-len(b) % PAGE)


def align4(n):
    return (n + 3) & ~3


def sections(image):
    if image[:8] != b'ANDROID!':
        raise ValueError('missing ANDROID! magic')
    page, version, hdr = struct.unpack_from('<III', image, 36)[0], struct.unpack_from('<I', image, 40)[0], struct.unpack_from('<I', image, 1644)[0]
    if (page, version, hdr) != (PAGE, 2, 1660):
        raise ValueError(f'unexpected boot header page={page} version={version} header={hdr}')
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
        raise ValueError('bootconfig trailer missing')
    footer_pos = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from('<II', ramdisk, footer_pos)
    config = ramdisk[footer_pos - size:footer_pos]
    if sum(config) & 0xffffffff != checksum:
        raise ValueError('bootconfig checksum mismatch')
    return ramdisk[:footer_pos - size], ramdisk[footer_pos - size:], config


def cpio_names(raw):
    pos = 0
    names = []
    while True:
        if raw[pos:pos + 6] != b'070701':
            raise ValueError(f'bad newc magic at {pos}')
        f = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        name = raw[pos + 110:pos + 110 + f[11] - 1]
        content = align4(pos + 110 + f[11])
        pos = align4(content + f[6])
        names.append(name.decode())
        if name == b'TRAILER!!!':
            if any(raw[pos:]):
                raise ValueError('data after TRAILER!!!')
            return names


def pack(kernel_path):
    kernel = Path(kernel_path).read_bytes()
    base_bytes = BASE_IMG.read_bytes()
    if sha(base_bytes) != BASE_SHA:
        raise SystemExit('touch-neon4 base image hash mismatch')
    base = sections(base_bytes)
    if sha(base['kernel']) != BASE_KERNEL_SHA or sha(base['ramdisk']) != RAMDISK_SHA or sha(base['dtb']) != DTB_SHA:
        raise SystemExit('touch-neon4 component hash mismatch')
    archive, footer, config = split_footer(base['ramdisk'])
    if sha(footer) != FOOTER_SHA:
        raise SystemExit('bootconfig footer hash mismatch')
    if base['_sizes']['second'] != 0 or base['_sizes']['recovery_dtbo'] != 0:
        raise SystemExit('base unexpectedly has second/recovery_dtbo')
    if any(base_bytes[:64]):
        # The boot v2 header ID field is at bytes 64..95 and is zero in the baseline;
        # magic/cmdline/os_version/payload fields are legitimately nonzero.
        pass
    header = bytearray(base_bytes[:PAGE])
    struct.pack_into('<I', header, 8, len(kernel))
    parts = {'kernel': kernel, 'ramdisk': base['ramdisk'], 'second': base['second'], 'recovery_dtbo': base['recovery_dtbo'], 'dtb': base['dtb']}
    packed = bytes(header) + b''.join(pad(parts[x]) for x in ('kernel', 'ramdisk', 'second', 'recovery_dtbo', 'dtb'))
    if len(packed) > MAX_IMAGE_BYTES:
        raise SystemExit(f'packed image overflow: {len(packed)} > {MAX_IMAGE_BYTES}')
    OUT_IMG.write_bytes(packed)
    out_sha = sha(packed)
    (IMPL / 'boot-stage13-touch-neon4-ksu-v3.2.2.img.sha256').write_text(f'{out_sha}  {OUT_IMG.name}\n')

    rb = sections(packed)
    rb_archive, rb_footer, rb_config = split_footer(rb['ramdisk'])
    header_diff = sorted(i for i in range(PAGE) if base_bytes[i] != packed[i])
    allowed = set(range(8, 12))
    checks = {
        'output': str(OUT_IMG),
        'output_size': len(packed),
        'output_sha256': out_sha,
        'input_kernel': str(kernel_path),
        'input_kernel_size': len(kernel),
        'input_kernel_sha256': sha(kernel),
        'base_image': str(BASE_IMG),
        'base_sha256': BASE_SHA,
        'size_cap': MAX_IMAGE_BYTES,
        'growth_vs_base': len(packed) - len(base_bytes),
        'header_diff_offsets': header_diff,
        'component_hashes': {
            'kernel': sha(rb['kernel']),
            'ramdisk': sha(rb['ramdisk']),
            'dtb': sha(rb['dtb']),
            'footer': sha(rb_footer),
        },
        'checks': {
            'android_magic': packed[:8] == b'ANDROID!',
            'boot_v2_page4096': True,
            'header_only_kernel_size_may_differ': set(header_diff) <= allowed,
            'kernel_readback_exact': rb['kernel'] == kernel,
            'ramdisk_readback_exact': rb['ramdisk'] == base['ramdisk'],
            'dtb_readback_exact': rb['dtb'] == base['dtb'],
            'footer_readback_exact': rb_footer == footer,
            'bootconfig_payload_exact': rb_config == config,
            'second_recovery_empty': rb['_sizes']['second'] == 0 and rb['_sizes']['recovery_dtbo'] == 0,
            'section_extents_exact': rb['_end'] == len(packed),
            'cpio_member_order_exact': cpio_names(gzip.decompress(rb_archive)) == cpio_names(gzip.decompress(archive)),
            'under_size_cap': len(packed) <= MAX_IMAGE_BYTES,
        },
        'pinned_hashes': {
            'base_kernel_sha256': BASE_KERNEL_SHA,
            'ramdisk_sha256': RAMDISK_SHA,
            'dtb_sha256': DTB_SHA,
            'footer_sha256': FOOTER_SHA,
        },
    }
    checks['result'] = 'PASS' if all(checks['checks'].values()) else 'FAIL'
    (IMPL / 'pack-validation.json').write_text(json.dumps(checks, indent=2) + '\n')
    print(json.dumps(checks, indent=2))
    if checks['result'] != 'PASS':
        return 1
    return 0


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: pack-ksu-v322.py /path/to/built/Image')
    sys.exit(pack(sys.argv[1]))
