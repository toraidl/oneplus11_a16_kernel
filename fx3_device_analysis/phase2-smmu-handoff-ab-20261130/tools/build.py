#!/usr/bin/env python3
"""Build phase2-smmu-handoff-ab.img from the verified Phase2 ICC R3 image.

Host-only offline integration.  The R3 initramfs is used as the byte-pinned
base; exactly one cpio payload, modules/arm_smmu.ko, is replaced with the
pinned skip-init hardware-handoff scan module.  Kernel, DTB, cmdline, init, module order,
module metadata, and all other module bytes are preserved.
"""
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
OUT = TASK / 'candidate'
LOG = OUT / 'logs'
A = TASK.parent
R3 = A / 'phase2-icc-r3-20261130' / 'candidate'
NEW_MODULE = A / 'smmu-handoff-20261130' / 'module' / 'arm_smmu.ko'
NEW_MODULE_ALIAS = A / 'smmu-handoff-20261130' / 'module' / 'arm_smmu.handoff.ko'

EXPECTED = {
    'r3_image': '2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e',
    'r3_cpio': 'b2c7b8b5fb1982cc4710f0e65b617b0a6a466a6de051440297f555d474ba916f',
    'r3_cpio_gz': '546feab07b933f13395d2fa351158c851918a2a474d540987495129a1c4cd4ef',
    'kernel': '5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4',
    'dtb': '49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef',
    'cmdline': '91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
    'r3_init_binary': '5963ee877c7ea7f50241af452b1ca24313eaac2b466a0e237e18e9f7217ba411',
    'r3_init_source': '71fac46724d9e6e88a4794e12b86a51b1b9d4479ef1fcb9ec3b657c6eaad3101',
    'r3_arm_smmu': '926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86',
    'new_arm_smmu': '6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423',
}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def shb(b):
    return hashlib.sha256(b).hexdigest()


def must(c, m):
    if not c:
        raise SystemExit('FAIL: ' + m)


def parse_newc(data):
    rows = []
    off = 0
    while off + 110 <= len(data):
        h = data[off:off + 110]
        must(h[:6] == b'070701', f'bad newc magic at {off}')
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


def newc(rows):
    out = bytearray()
    for r in rows:
        f = list(r['fields'])
        name = r['name'].encode() + b'\0'
        data = r['data']
        if r['trailer']:
            f = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0]
            data = b''
        else:
            f[6] = len(data)
            f[11] = len(name)
        out += b'070701' + b''.join(f'{x:08x}'.encode() for x in f) + name
        out += b'\0' * ((4 - (110 + len(name)) % 4) % 4) + data + b'\0' * ((4 - len(data) % 4) % 4)
    return bytes(out)


def copy_bytes(src, dst):
    Path(dst).write_bytes(Path(src).read_bytes())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    LOG.mkdir(parents=True, exist_ok=True)
    (OUT / 'evidence').mkdir(parents=True, exist_ok=True)
    (TASK / 'tmp').mkdir(exist_ok=True)

    pins = [
        ('r3_image', R3 / 'phase2-icc-r3.img'),
        ('r3_cpio', R3 / 'initramfs-kcap.cpio'),
        ('r3_cpio_gz', R3 / 'initramfs-kcap.cpio.gz'),
        ('kernel', R3 / 'kernel.Image'),
        ('dtb', R3 / 'dtb-v3e.dtb'),
        ('cmdline', R3 / 'cmdline.txt'),
        ('r3_init_binary', R3 / 'init_kexecfull'),
        ('r3_init_source', R3 / 'init_kexecfull.c'),
        ('new_arm_smmu', NEW_MODULE),
    ]
    for k, p in pins:
        must(p.exists(), f'missing {p}')
        must(sha(p) == EXPECTED[k], f'{k} hash {sha(p)} != {EXPECTED[k]}')
    must(NEW_MODULE_ALIAS.exists() and sha(NEW_MODULE_ALIAS) == EXPECTED['new_arm_smmu'],
         'handoff module alias missing or hash mismatch')

    r3cpio = (R3 / 'initramfs-kcap.cpio').read_bytes()
    rows = parse_newc(r3cpio)
    must(newc(rows) == r3cpio, 'R3 cpio parse/re-serialize is not lossless')

    arm_rows = [r for r in rows if r['name'] == 'modules/arm_smmu.ko']
    must(len(arm_rows) == 1, 'expected exactly one modules/arm_smmu.ko entry')
    must(shb(arm_rows[0]['data']) == EXPECTED['r3_arm_smmu'],
         'R3 embedded arm_smmu.ko is not the pinned S2 fallback module')
    arm_rows[0]['data'] = NEW_MODULE.read_bytes()

    module_names = sorted(r['name'][8:] for r in rows if r['name'].startswith('modules/') and r['name'].endswith('.ko'))
    must(len(module_names) == 41, f'module count {len(module_names)}')
    must('dwc3-no-pullup.ko' not in module_names, 'no-pullup packed')

    cpio = newc(rows)
    gz = gzip.compress(cpio, compresslevel=9, mtime=0)
    (OUT / 'initramfs-kcap.cpio').write_bytes(cpio)
    (OUT / 'initramfs-kcap.cpio.gz').write_bytes(gz)

    for name in ['kernel.Image', 'dtb-v3e.dtb', 'cmdline.txt', 'modules.dep', 'init_kexecfull', 'init_kexecfull.c']:
        copy_bytes(R3 / name, OUT / name)

    embedded_modules_dep = next(r['data'] for r in rows if r['name'] == 'modules/modules.dep')
    must(embedded_modules_dep == (OUT / 'modules.dep').read_bytes(),
         'candidate modules.dep differs from cpio modules/modules.dep')

    image = OUT / 'phase2-smmu-handoff-ab.img'
    cmdline = (OUT / 'cmdline.txt').read_text().strip()
    r = subprocess.run([
        sys.executable, str(TASK / 'tools/pack_boot.py'), str(image),
        str(OUT / 'kernel.Image'), str(OUT / 'initramfs-kcap.cpio.gz'),
        str(OUT / 'dtb-v3e.dtb'), cmdline
    ], capture_output=True, text=True)
    (LOG / 'pack_boot.log').write_text(r.stdout + r.stderr)
    must(r.returncode == 0, 'pack_boot failed')

    prov = {
        'package': 'msm-dwc3-phase2-smmu-handoff-ab',
        'base': {
            'r3_image': EXPECTED['r3_image'],
            'r3_cpio': EXPECTED['r3_cpio'],
            'r3_cpio_gz': EXPECTED['r3_cpio_gz'],
            'r3_arm_smmu': EXPECTED['r3_arm_smmu'],
        },
        'replacement': {
            'path': 'modules/arm_smmu.ko',
            'source': str(NEW_MODULE),
            'sha256': EXPECTED['new_arm_smmu'],
            'size': NEW_MODULE.stat().st_size,
            'alias_sha256': sha(NEW_MODULE_ALIAS),
        },
        'boot_image_sha256': sha(image),
        'boot_image_size': image.stat().st_size,
        'kernel_image_sha256': sha(OUT / 'kernel.Image'),
        'dtb_sha256': sha(OUT / 'dtb-v3e.dtb'),
        'cmdline_sha256': sha(OUT / 'cmdline.txt'),
        'initramfs_cpio_sha256': sha(OUT / 'initramfs-kcap.cpio'),
        'initramfs_cpio_gz_sha256': sha(OUT / 'initramfs-kcap.cpio.gz'),
        'init_binary_sha256': sha(OUT / 'init_kexecfull'),
        'init_source_sha256': sha(OUT / 'init_kexecfull.c'),
        'module_count': 41,
        'single_variable': 'only cpio entry modules/arm_smmu.ko payload differs from R3',
        'device_operations_performed': False,
        'git_committed': False,
    }
    text = json.dumps(prov, indent=2, sort_keys=True) + '\n'
    (OUT / 'build-provenance.json').write_text(text)
    (LOG / 'build.log').write_text(text)
    print(text, end='')


if __name__ == '__main__':
    main()
