#!/usr/bin/env python3
"""Find X3 vendor fix: 6f58895b + qrtr_mhi.ko holding the AP IPCR HELLO until the modem HELLO.

Only one path changes: lib/modules/5.15/qrtr_mhi.ko. fs_config / file_contexts are untouched and every
other file must re-extract byte-identical.
"""
import hashlib
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys

sys.path.insert(0, '/home/bruce/kernel_sm8250_5.15/tools/sm8250')
from pack_boot import decompress_ramdisk, parse_cpio
from elf_abi import (evaluate_abi_closure, load_vendor_module_dir,
                     load_vmlinux_symvers, parse_elf64_ko, strip_ko_debug)

REPO = pathlib.Path('/home/bruce/kernel_sm8250_5.15')
OUT = REPO / 'out/release-20261218-qrtr-hello'
KDIR = REPO / 'out/core'
BASE = REPO / 'out/release-20261218-qrtr-ipcr/vendor-findx3-5.15.197-qrtr-ipcr-20261218.img'
BASE_SHA = '6f58895b5e0031e389786727646ae96f690778e6420c81978400d9a3c525e23f'
DEV_BOOT = REPO / 'out/release-20261218-qrtr-ipcr/device-boot-prefix-b7f4bc46.img'
QRTR_MHI = next((KDIR / 'oplus-modules-qrtr-hello').glob('*/findx3/artifacts/qrtr_mhi.ko'))
QRTR_MHI_SHA = '426a644760a80373a062382bbff0086b4949e79a7c272f1c1091d941e667ea5c'
LLVM_STRIP = pathlib.Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-strip')
EROFS_BIN = pathlib.Path('/home/bruce/coloros_port/bin/Linux/x86_64')
FSCK_EROFS = pathlib.Path('/home/bruce/coloros_port/otatools/bin/fsck.erofs')
OUT_IMG = OUT / 'vendor-findx3-5.15.197-qrtr-hello-20261218.img'
WORK = pathlib.Path('/tmp/pack-qrtr-hello-findx3')

CHANGES = {
    'lib/modules/5.15/qrtr_mhi.ko': (None, 0o644),
}
STOCK_CLASS_MAIN_SHA = '2e5b3d36ce4403e9eef5d505b525e3d929d608c456ed84fe4fa5e31b4a05b31f'


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()


def tree(root):
    out = {}
    for p in sorted(root.rglob('*')):
        rel = str(p.relative_to(root))
        if p.is_symlink():
            out[rel] = 'L:' + os.readlink(p)
        elif p.is_file():
            out[rel] = sha(p)
        else:
            out[rel] = 'D'
    return out


def read_cfg(p, prefix, newprefix):
    out = {}
    for l in p.read_text().splitlines():
        sp = l.split()
        if not sp:
            continue
        k = sp[0].replace(r'\.', '.').replace(r'\+', '+')
        if k.startswith(prefix):
            k = newprefix + k[len(prefix):]
        out[k] = ' '.join(sp[1:])
    return out


def extract(img, dest):
    subprocess.run([str(EROFS_BIN / 'extract.erofs'), '-x', '-i', str(img), '-o', str(dest), '-T0'],
                   check=True, stdout=subprocess.DEVNULL)


def device_boot_elfs():
    d = DEV_BOOT.read_bytes()
    ks, _ka, rs = struct.unpack_from('<3I', d, 8)
    r0 = 4096 + ((ks + 4095) // 4096) * 4096
    cpio, _ = decompress_ramdisk(d[r0:r0 + rs])
    elfs = {}
    for name, _f, data in parse_cpio(cpio):
        if name.startswith(b'lib/modules/5.15/') and name.endswith(b'.ko'):
            elfs[name[len(b'lib/modules/5.15/'):].decode()] = parse_elf64_ko(data)
    return elfs


def main():
    assert sha(BASE) == BASE_SHA
    assert sha(QRTR_MHI) == QRTR_MHI_SHA
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    shutil.copyfile(BASE, WORK / 'vendor.img')
    extract(WORK / 'vendor.img', WORK / 'ext')
    vroot = WORK / 'ext/vendor'
    fs_cfg = WORK / 'ext/config/vendor_fs_config'
    fc_cfg = WORK / 'ext/config/vendor_file_contexts'
    base_tree = tree(vroot)
    base_fs = read_cfg(fs_cfg, 'vendor', 'vendor')
    base_fc = read_cfg(fc_cfg, '/vendor', '/vendor')

    baked = {}
    for rel, (src, mode) in CHANGES.items():
        dst = vroot / rel
        assert dst.is_file(), f'missing {rel}'
        if rel.endswith('qrtr_mhi.ko'):
            dst.write_bytes(strip_ko_debug(str(LLVM_STRIP), QRTR_MHI.read_bytes(), 'qrtr_mhi.ko', {}))
        else:
            shutil.copyfile(src, dst)
        os.chmod(dst, mode)
        baked[rel] = sha(dst)

    boot_elfs = device_boot_elfs()
    vendor_elfs = {k: parse_elf64_ko(v) for k, v in load_vendor_module_dir(vroot / 'lib/modules/5.15').items()}
    assert not vendor_elfs['qrtr_mhi.ko']['debug_sections'] and vendor_elfs['qrtr_mhi.ko']['has_symtab']
    abi = evaluate_abi_closure(load_vmlinux_symvers(KDIR / 'vmlinux.symvers'), boot_elfs, vendor_elfs,
                               allowed_mismatches=set())
    assert abi['ok'] and not abi['missing'] and not abi['crc_mismatches'], abi

    subprocess.run([str(EROFS_BIN / 'mkfs.erofs'), '-zlz4hc,1', '-T', '1648635685', '--mount-point=/vendor',
                    f'--fs-config-file={fs_cfg}', f'--file-contexts={fc_cfg}', str(OUT_IMG), str(vroot)],
                   check=True, stdout=subprocess.DEVNULL)
    subprocess.run([str(FSCK_EROFS), str(OUT_IMG)], check=True, stdout=subprocess.DEVNULL)

    shutil.copyfile(OUT_IMG, WORK / 'verify_in.img')
    extract(WORK / 'verify_in.img', WORK / 'verify')
    ver_tree = tree(WORK / 'verify/verify_in')
    ver_fs = read_cfg(WORK / 'verify/config/verify_in_fs_config', 'verify_in', 'vendor')
    ver_fc = read_cfg(WORK / 'verify/config/verify_in_file_contexts', '/verify_in', '/vendor')

    assert set(ver_tree) == set(base_tree), 'path set changed'
    changed = sorted(k for k in base_tree if base_tree[k] != ver_tree[k])
    assert changed == sorted(CHANGES), changed
    for rel, h in baked.items():
        assert ver_tree[rel] == h, rel
    assert ver_fs == base_fs, [(k, base_fs.get(k), ver_fs.get(k)) for k in set(base_fs) | set(ver_fs) if base_fs.get(k) != ver_fs.get(k)][:5]
    assert ver_fc == base_fc, [(k, base_fc.get(k), ver_fc.get(k)) for k in set(base_fc) | set(ver_fc) if base_fc.get(k) != ver_fc.get(k)][:5]

    ctx = {}
    for v in ver_fc.values():
        ctx[v] = ctx.get(v, 0) + 1
    report = {
        'image': str(OUT_IMG),
        'size': OUT_IMG.stat().st_size,
        'sha256': sha(OUT_IMG),
        'base': {'image': str(BASE), 'sha256': BASE_SHA},
        'source_head': subprocess.check_output(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], text=True).strip(),
        'fix': 'qrtr_mhi holds the AP IPCR HELLO until the SDX55 router sends its own HELLO',
        'qrtr_mhi_unstripped_sha256': QRTR_MHI_SHA,
        'changed_paths': changed,
        'baked': baked,
        'fs_config': {k: ver_fs[f'vendor/{k}'] for k in CHANGES},
        'file_contexts': {k: ver_fc.get(f'/vendor/{k}') for k in CHANGES},
        'abi_gate': {'boot_ko': len(boot_elfs), 'vendor_ko': len(vendor_elfs), 'missing': 0, 'crc_mismatches': 0,
                     'boot_source': f'{DEV_BOOT.name} sha256={sha(DEV_BOOT)}'},
        'selinux_counts': ctx,
        'fs_regressions': 0,
        'fc_regressions': 0,
    }
    (OUT / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    shutil.rmtree(WORK)
    print(json.dumps({k: report[k] for k in ('size', 'sha256', 'changed_paths', 'fs_config', 'file_contexts', 'abi_gate')}, indent=1))
    print('VENDOR_GATE_PASS')


if __name__ == '__main__':
    main()
