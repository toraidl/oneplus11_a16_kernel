#!/usr/bin/env python3
"""Build the phase2 UFS clockfix + SMMU handoff combined boot image.

Host-only offline integration.  The byte-pinned UFS clockfix boot image is
unpacked in memory; exactly one newc cpio payload, modules/arm_smmu.ko, is
replaced with the pinned handoff module.  Kernel, DTB, cmdline, init, module
order/metadata, modules.dep, rkernel/rinitrd, and every other payload are
preserved.  No device or git operation is performed.
"""
import gzip
import hashlib
import json
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
OUT = TASK / 'candidate'
LOG = OUT / 'logs'
EV = OUT / 'evidence'
A = TASK.parent

BASE_DIR = A / 'phase2-ufs-clockfix-20261130' / 'candidate'
BASE_IMAGE = BASE_DIR / 'phase2-ufs-clockfix.img'
BASE_DTB_FILE = BASE_DIR / 'dtb-v3e-clockfix.dtb'
NEW_MODULE = A / 'smmu-handoff-20261130' / 'module' / 'arm_smmu.ko'
NEW_MODULE_ALIAS = A / 'smmu-handoff-20261130' / 'module' / 'arm_smmu.handoff.ko'
FIRSTSTAGE = A / 'phase2-ufs-firststage-20261130' / 'candidate'

EXPECTED = {
    'base_image': 'c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25',
    'base_kernel': '5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4',
    'base_ramdisk_gz': '267b59ed66cf1520b45329e9c6b4e0e611b62dae3f1194ef173080cbf677d136',
    'base_cpio': 'a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7',
    'base_dtb': '76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b',
    'base_cmdline': '91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
    'base_init': 'c1670702f7e1310bfbb48a0a16fec818cd29fb4e61611de7e4f653cb43e9f992',
    'base_arm_smmu': '926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86',
    'new_arm_smmu': '6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423',
}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def shb(b):
    return hashlib.sha256(b).hexdigest()


def must(cond, msg):
    if not cond:
        raise SystemExit('FAIL: ' + msg)


def align(n, page):
    return (n + page - 1) // page * page


def boot_segments(blob):
    must(blob[:8] == b'ANDROID!', 'boot magic is not ANDROID!')
    page = struct.unpack_from('<I', blob, 36)[0]
    hv = struct.unpack_from('<I', blob, 40)[0]
    header_size = struct.unpack_from('<I', blob, 1644)[0]
    ks, ka, rs, ra = struct.unpack_from('<IIII', blob, 8)
    ds = struct.unpack_from('<I', blob, 1648)[0]
    ko = page
    ro = ko + align(ks, page)
    do = ro + align(rs, page)
    must(len(blob) >= do + ds, 'boot image shorter than dtb segment')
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
    # Android boot header v2 stores the first 512 bytes at offset 64 and any
    # continuation at offset 608.  This baseline uses only the first field.
    return first + extra if len(first) == 512 else first


def parse_newc(data):
    rows = []
    off = 0
    while off + 110 <= len(data):
        h = data[off:off + 110]
        must(h[:6] == b'070701', f'bad newc magic at {off}')
        fields = [int(h[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        namesize, filesize = fields[11], fields[6]
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode()
        file_off = (name_off + namesize + 3) & ~3
        end = file_off + filesize
        rows.append({
            'name': name,
            'fields': fields,
            'data': data[file_off:end],
            'trailer': name == 'TRAILER!!!',
        })
        if rows[-1]['trailer']:
            break
        off = (end + 3) & ~3
    must(rows and rows[-1]['trailer'], 'newc archive has no TRAILER!!!')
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


def pad_page(data, page):
    return data + b'\0' * ((page - len(data) % page) % page)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    LOG.mkdir(parents=True, exist_ok=True)
    EV.mkdir(parents=True, exist_ok=True)

    for path, key in [
        (BASE_IMAGE, 'base_image'),
        (BASE_DTB_FILE, 'base_dtb'),
        (NEW_MODULE, 'new_arm_smmu'),
    ]:
        must(path.exists(), f'missing input {path}')
        actual = sha(path)
        must(actual == EXPECTED[key], f'{key} hash {actual} != {EXPECTED[key]}')
    must(NEW_MODULE_ALIAS.exists() and sha(NEW_MODULE_ALIAS) == EXPECTED['new_arm_smmu'],
         'handoff module alias missing or hash mismatch')

    base_blob = BASE_IMAGE.read_bytes()
    seg = boot_segments(base_blob)
    must(seg['header_version'] == 2 and seg['page'] == 4096 and seg['header_size'] == 1660,
         'baseline is not Android boot header v2/page 4096/header 1660')
    must(shb(seg['kernel']) == EXPECTED['base_kernel'], 'baseline kernel segment hash mismatch')
    must(shb(seg['ramdisk']) == EXPECTED['base_ramdisk_gz'], 'baseline ramdisk segment hash mismatch')
    must(shb(seg['dtb']) == EXPECTED['base_dtb'], 'baseline dtb segment hash mismatch')
    must(seg['dtb'] == BASE_DTB_FILE.read_bytes(), 'baseline dtb segment differs from clockfix dtb file')

    cmdline = extract_cmdline(base_blob)
    must(shb(cmdline) == EXPECTED['base_cmdline'], 'baseline cmdline hash mismatch')
    must(len(cmdline) == 344 and not cmdline[512:], 'unexpected baseline cmdline layout')

    base_cpio = gzip.decompress(seg['ramdisk'])
    must(shb(base_cpio) == EXPECTED['base_cpio'], 'baseline uncompressed cpio hash mismatch')
    rows = parse_newc(base_cpio)
    must(write_newc(rows) == base_cpio, 'baseline cpio parse/re-serialize is not lossless')

    arm_rows = [r for r in rows if r['name'] == 'modules/arm_smmu.ko']
    must(len(arm_rows) == 1, 'expected exactly one modules/arm_smmu.ko entry')
    must(shb(arm_rows[0]['data']) == EXPECTED['base_arm_smmu'],
         'baseline embedded arm_smmu.ko is not the pinned S2 module')
    arm_rows[0]['data'] = NEW_MODULE.read_bytes()

    module_names = [r['name'] for r in rows if r['name'].startswith('modules/') and r['name'].endswith('.ko')]
    must(len(module_names) == 50, f'module count {len(module_names)} != 50')
    must('modules/dwc3-no-pullup.ko' not in module_names, 'dwc3-no-pullup packed')

    byname = {r['name']: r for r in rows}
    for required in ['init', 'rkernel', 'rinitrd', 'modules/modules.dep', 'modules.dep']:
        must(required in byname, f'missing required cpio entry {required}')
    must(shb(byname['init']['data']) == EXPECTED['base_init'], 'baseline init payload hash mismatch')

    new_cpio = write_newc(rows)
    new_gz = gzip.compress(new_cpio, compresslevel=9, mtime=0)

    (OUT / 'kernel.Image').write_bytes(seg['kernel'])
    (OUT / 'dtb-v3e-clockfix.dtb').write_bytes(seg['dtb'])
    (OUT / 'cmdline.txt').write_bytes(cmdline)
    (OUT / 'init').write_bytes(byname['init']['data'])
    (OUT / 'modules.dep').write_bytes(byname['modules/modules.dep']['data'])
    (OUT / 'modules.dep.root').write_bytes(byname['modules.dep']['data'])
    (OUT / 'initramfs-kcap.cpio').write_bytes(new_cpio)
    (OUT / 'initramfs-kcap.cpio.gz').write_bytes(new_gz)

    # Repack using the baseline header as a byte template.  Only the ramdisk
    # size field is updated; kernel/DTB sizes and all other boot parameters stay
    # exactly as in the UFS clockfix image.
    hdr = bytearray(base_blob[:seg['header_size']])
    struct.pack_into('<I', hdr, 16, len(new_gz))
    page = seg['page']
    image_bytes = (
        pad_page(bytes(hdr), page) +
        pad_page(seg['kernel'], page) +
        pad_page(new_gz, page) +
        pad_page(seg['dtb'], page)
    )
    image = OUT / 'phase2-ufs-smmu.img'
    image.write_bytes(image_bytes)

    provenance = {
        'package': 'phase2-ufs-clockfix-plus-smmu-handoff',
        'device_operations_performed': False,
        'git_committed': False,
        'inputs': {
            'base_image': {'path': str(BASE_IMAGE), 'sha256': EXPECTED['base_image']},
            'base_dtb_file': {'path': str(BASE_DTB_FILE), 'sha256': EXPECTED['base_dtb']},
            'replacement_module': {'path': str(NEW_MODULE), 'sha256': EXPECTED['new_arm_smmu'], 'size': NEW_MODULE.stat().st_size},
            'replacement_module_alias': {'path': str(NEW_MODULE_ALIAS), 'sha256': sha(NEW_MODULE_ALIAS)},
        },
        'baseline_extracted': {
            'kernel_sha256': shb(seg['kernel']),
            'ramdisk_gz_sha256': shb(seg['ramdisk']),
            'cpio_sha256': shb(base_cpio),
            'dtb_sha256': shb(seg['dtb']),
            'cmdline_sha256': shb(cmdline),
            'init_sha256': shb(byname['init']['data']),
            'arm_smmu_sha256': EXPECTED['base_arm_smmu'],
            'module_count': len(module_names),
        },
        'single_variable': 'only cpio entry modules/arm_smmu.ko payload differs from UFS clockfix baseline',
        'outputs': {
            'image': {'path': str(image), 'sha256': sha(image), 'size': image.stat().st_size},
            'kernel': {'path': str(OUT / 'kernel.Image'), 'sha256': sha(OUT / 'kernel.Image'), 'size': (OUT / 'kernel.Image').stat().st_size},
            'dtb': {'path': str(OUT / 'dtb-v3e-clockfix.dtb'), 'sha256': sha(OUT / 'dtb-v3e-clockfix.dtb'), 'size': (OUT / 'dtb-v3e-clockfix.dtb').stat().st_size},
            'cmdline': {'path': str(OUT / 'cmdline.txt'), 'sha256': sha(OUT / 'cmdline.txt'), 'size': (OUT / 'cmdline.txt').stat().st_size},
            'initramfs_cpio': {'path': str(OUT / 'initramfs-kcap.cpio'), 'sha256': sha(OUT / 'initramfs-kcap.cpio'), 'size': (OUT / 'initramfs-kcap.cpio').stat().st_size},
            'initramfs_cpio_gz': {'path': str(OUT / 'initramfs-kcap.cpio.gz'), 'sha256': sha(OUT / 'initramfs-kcap.cpio.gz'), 'size': (OUT / 'initramfs-kcap.cpio.gz').stat().st_size},
            'init': {'path': str(OUT / 'init'), 'sha256': sha(OUT / 'init'), 'size': (OUT / 'init').stat().st_size},
            'modules_dep': {'path': str(OUT / 'modules.dep'), 'sha256': sha(OUT / 'modules.dep'), 'size': (OUT / 'modules.dep').stat().st_size},
            'modules_dep_root': {'path': str(OUT / 'modules.dep.root'), 'sha256': sha(OUT / 'modules.dep.root'), 'size': (OUT / 'modules.dep.root').stat().st_size},
        },
    }
    text = json.dumps(provenance, indent=2, sort_keys=True, ensure_ascii=False) + '\n'
    (OUT / 'build-provenance.json').write_text(text)
    (LOG / 'build.log').write_text(text)
    print(text, end='')


if __name__ == '__main__':
    main()
