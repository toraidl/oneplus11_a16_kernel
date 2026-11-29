#!/usr/bin/env python3
"""Hash snapshot of shared vendor payload/build outputs and key shared Image inputs.

Read-only scanner. JSONL records include content hash plus inode/mtime/size so a
same-content replacement is still visible. Comparison scans the same fixed scope
at both times and reports added/missing/changed paths.
"""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ONEPLUS = Path('/home/bruce/kernel_build/oneplus11_a16')
COMMON = ONEPLUS / 'kernel_platform/common'
VENDOR_ROOTS = [
    ONEPLUS / 'vendor/oplus/kernel/cpu',
    ONEPLUS / 'vendor/oplus/kernel/storage',
]
KEY_FILES = [
    COMMON / 'arch/arm64/boot/Image',
    COMMON / 'vmlinux',
    COMMON / 'vmlinux.o',
    COMMON / 'Module.symvers',
    COMMON / 'System.map',
    COMMON / '.config',
    COMMON / '.config.old',
    COMMON / 'drivers/usb/phy/phy.c',
    COMMON / 'drivers/usb/phy/phy.o',
    COMMON / 'drivers/usb/phy/.phy.o.cmd',
    COMMON / 'drivers/of/kexec.c',
    COMMON / 'drivers/of/kexec.o',
    COMMON / 'drivers/of/.kexec.o.cmd',
    COMMON / 'kernel/module.c',
    COMMON / 'kernel/module.o',
    COMMON / 'kernel/.module.o.cmd',
    COMMON / 'mm/cont_pte_hugepage.c',
    COMMON / 'mm/cont_pte_hugepage.o',
    COMMON / 'mm/.cont_pte_hugepage.o.cmd',
    COMMON / 'init/version.o',
    COMMON / 'init/.version.o.cmd',
    COMMON / 'include/config/kernel.release',
    COMMON / 'include/generated/autoconf.h',
    COMMON / 'include/generated/compile.h',
    COMMON / 'include/generated/utsrelease.h',
    COMMON / 'arch/arm64/configs/consolidate_defconfig',
    COMMON / '.version',
    COMMON / '.vmlinux.cmd',
    COMMON / 'arch/arm64/boot/.Image.cmd',
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def record(path: Path, origin: str):
    try:
        st = path.lstat()
    except FileNotFoundError:
        return {'path': str(path), 'origin': origin, 'type': 'missing'}
    base = {
        'path': str(path), 'origin': origin, 'mode': oct(st.st_mode & 0o777777),
        'size': st.st_size, 'mtime_ns': st.st_mtime_ns, 'inode': st.st_ino,
        'nlink': st.st_nlink,
    }
    if path.is_symlink():
        base.update(type='symlink', target=os.readlink(path), realpath=os.path.realpath(path))
    elif path.is_file():
        base.update(type='file', sha256=sha256_file(path))
    elif path.is_dir():
        base.update(type='dir')
    else:
        base.update(type='other')
    return base


def scan():
    entries = {}
    for root in VENDOR_ROOTS:
        if not root.exists():
            entries[str(root)] = record(root, 'vendor-root')
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort(); filenames.sort()
            for name in filenames:
                p = Path(dirpath) / name
                entries[str(p)] = record(p, 'vendor-all-files')
            for name in dirnames:
                p = Path(dirpath) / name
                if p.is_symlink():
                    entries[str(p)] = record(p, 'vendor-all-files')
    for p in KEY_FILES:
        entries[str(p)] = record(p, 'key-shared-image-source-or-output')
    return [entries[k] for k in sorted(entries)]


def load(path: Path):
    rows = []
    with path.open() as f:
        for line in f:
            if line.strip() and not line.startswith('#'):
                rows.append(json.loads(line))
    return {r['path']: r for r in rows if 'path' in r}


def scan_command(out: Path):
    rows = scan()
    with out.open('w') as f:
        f.write(json.dumps({'scope': 'shared vendor all files plus key shared Image source/outputs', 'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}) + '\n')
        for row in rows:
            f.write(json.dumps(row, sort_keys=True) + '\n')
    print(json.dumps({'snapshot': str(out), 'records': len(rows)}))


def compare_command(pre_path: Path, post_path: Path, out: Path):
    pre = load(pre_path); post = load(post_path)
    added = sorted(set(post) - set(pre))
    missing = sorted(set(pre) - set(post))
    changed = []
    for path in sorted(set(pre) & set(post)):
        a, b = pre[path], post[path]
        fields = ['type', 'mode', 'size', 'mtime_ns', 'inode', 'nlink', 'sha256', 'target', 'realpath']
        diff = {k: {'pre': a.get(k), 'post': b.get(k)} for k in fields if a.get(k) != b.get(k)}
        if diff:
            changed.append({'path': path, 'diff': diff})
    result = {'pre': str(pre_path), 'post': str(post_path), 'added': added, 'missing': missing,
              'changed': changed, 'unchanged_count': len(set(pre) & set(post)) - len(changed),
              'pass_no_difference': not added and not missing and not changed}
    out.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'compare': str(out), 'pass_no_difference': result['pass_no_difference'],
                      'added': len(added), 'missing': len(missing), 'changed': len(changed)}))
    return 0 if result['pass_no_difference'] else 2


def main():
    if len(sys.argv) == 3 and sys.argv[1] == 'scan':
        scan_command(Path(sys.argv[2])); return 0
    if len(sys.argv) == 5 and sys.argv[1] == 'compare':
        return compare_command(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
    print(__doc__)
    return 2

if __name__ == '__main__':
    sys.exit(main())
