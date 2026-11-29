#!/usr/bin/env python3
"""Create the fixed private same-path kernel source tree and audit isolation.

Copies tracked common source content using the preserved NUL manifest, replaces the
three escaping payload symlinks with real private file copies, writes private
.scmversion metadata, and emits full input/hash/symlink/hardlink audits.
"""
import hashlib
import json
import multiprocessing as mp
import os
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

TASK = Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129')
SRC = TASK / 'builds/src-controlled'
EV = TASK / 'evidence'
LOGS = TASK / 'logs'
COMMON = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common')
ABI = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/oplus/config/abi_gki_aarch64_oplus_internal')
VENDOR = {
    'kernel/oplus_cpu': Path('/home/bruce/kernel_build/oneplus11_a16/vendor/oplus/kernel/cpu'),
    'drivers/soc/oplus/storage': Path('/home/bruce/kernel_build/oneplus11_a16/vendor/oplus/kernel/storage'),
}
EXPECTED = {
    'drivers/usb/phy/phy.c': 'ec12426ededa8aa729deb845eec962faa2502beab195e97f38f5cc985e88dcd7',
    'drivers/of/kexec.c': '4a593c79f563de4f0d2e64d0362b5c05485834673ad64beaf98e7277348b01d1',
    'kernel/module.c': 'f3062cd8f9843c139e0bd6cd64f632a5b1ca693d5cad0736855399037b65cd32',
    'mm/cont_pte_hugepage.c': 'e8f28a75e4b7674480cb6a0fdd6dfd05db36d3063dc636ed4ef05906a337f0ea',
    'arch/arm64/configs/consolidate_defconfig': '4a6ec8c25f0e3937af82c9de02343ec4110fd58ab5e98f72f2c942289926b57f',
}
EXPECTED_MANIFEST_SHA = '98acba67d537752db9d8b72848057e3a513cc3d6468f6d25298f3cec9dc3c016'
EXPECTED_ABI_SHA = 'c3dc72bf9abb6c2d0dd19a56ff68a4c2f7a6e5312114abbd88d3c444876f4bed'
SCMVERSION = '-o-g5f6c469e916c-dirty'
GENERATED_NAMES = {'modules.order', 'built-in.a', 'built-in.a.symversions'}
GENERATED_SUFFIXES = ('.o', '.cmd', '.d', '.symversions')


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def rel_hash_one(item):
    root_s, rel_s = item
    root, rel = Path(root_s), Path(rel_s)
    p = root / rel
    st = p.lstat()
    row = {'path': rel_s, 'size': st.st_size, 'mtime_ns': st.st_mtime_ns, 'mode': oct(st.st_mode & 0o777777), 'nlink': st.st_nlink}
    if p.is_symlink():
        target = os.readlink(p)
        row.update(type='symlink', target=target, sha256=hashlib.sha256(target.encode()).hexdigest())
    elif p.is_file():
        row.update(type='file', sha256=sha256_file(p))
    else:
        row.update(type='other')
    return row


def copy_manifest_sources():
    manifest = EV / 'source-files.nul'
    if sha256_file(manifest) != EXPECTED_MANIFEST_SHA:
        raise RuntimeError('preserved source-files.nul hash mismatch')
    if SRC.exists() and any(SRC.iterdir()):
        raise RuntimeError(f'{SRC} already exists and is non-empty; refusing to merge into uncontrolled state')
    SRC.mkdir(parents=True, exist_ok=True)
    copy_log = LOGS / 'source-copy.log'
    with copy_log.open('wb') as log:
        producer = subprocess.Popen(['tar', '--null', '--no-recursion', '-T', str(manifest), '-cf', '-'], cwd=COMMON, stdout=subprocess.PIPE, stderr=log)
        consumer = subprocess.Popen(['tar', '-C', str(SRC), '-xf', '-'], stdin=producer.stdout, stdout=log, stderr=subprocess.STDOUT)
        assert producer.stdout is not None
        producer.stdout.close()
        rc_consumer = consumer.wait()
        rc_producer = producer.wait()
    if rc_producer or rc_consumer:
        raise RuntimeError(f'tar copy failed producer={rc_producer} consumer={rc_consumer}; see {copy_log}')


def generated_like(p: Path) -> bool:
    return p.name in GENERATED_NAMES or p.name.endswith(GENERATED_SUFFIXES)


def copy_vendor_payloads():
    copied = []
    excluded = []
    for dest_rel, root in VENDOR.items():
        dest_root = SRC / dest_rel
        if dest_root.is_symlink() or dest_root.exists():
            if dest_root.is_symlink() or dest_root.is_file():
                dest_root.unlink()
            elif dest_root.is_dir() and not any(dest_root.iterdir()):
                dest_root.rmdir()
            else:
                raise RuntimeError(f'unexpected non-empty destination while replacing escape symlink: {dest_root}')
        dest_root.mkdir(parents=True, exist_ok=True)
        for p in sorted(root.rglob('*')):
            if not p.is_file() or p.is_symlink():
                if p.is_symlink():
                    raise RuntimeError(f'unexpected vendor symlink: {p}')
                continue
            rel = p.relative_to(root)
            st = p.stat()
            row = {'vendor_root': str(root), 'relative_path': str(rel), 'source_path': str(p),
                   'sha256': sha256_file(p), 'size': st.st_size, 'mtime_ns': st.st_mtime_ns, 'nlink': st.st_nlink}
            if generated_like(p):
                excluded.append(row)
                continue
            target = dest_root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, target)
            row['private_path'] = str(target)
            copied.append(row)
    with (EV / 'vendor-source-manifest.jsonl').open('w') as f:
        for row in copied:
            f.write(json.dumps(row, sort_keys=True) + '\n')
    with (EV / 'vendor-generated-excluded.jsonl').open('w') as f:
        for row in excluded:
            f.write(json.dumps(row, sort_keys=True) + '\n')
    # Replace escaping ABI symlink with a regular private copy.
    abi_dest = SRC / 'android/abi_gki_aarch64_oplus_internal'
    if abi_dest.is_symlink() or abi_dest.exists():
        if abi_dest.is_symlink() or abi_dest.is_file():
            abi_dest.unlink()
        else:
            raise RuntimeError(f'unexpected ABI destination type: {abi_dest}')
    if sha256_file(ABI) != EXPECTED_ABI_SHA:
        raise RuntimeError('ABI payload hash mismatch')
    shutil.copy2(ABI, abi_dest)
    return copied, excluded


def audit_links_and_metadata():
    symlink_rows = []
    outside = []
    broken = []
    for p in sorted(SRC.rglob('*')):
        if p.is_symlink():
            target = os.readlink(p)
            real = os.path.realpath(p)
            exists = os.path.exists(real)
            inside = os.path.commonpath([real, str(SRC)]) == str(SRC) if exists or real else False
            row = {'path': str(p.relative_to(SRC)), 'target': target, 'realpath': real, 'exists': exists, 'inside_source': inside}
            symlink_rows.append(row)
            if not inside:
                outside.append(row)
            if not exists:
                broken.append(row)
    with (EV / 'symlink-realpaths.json').open('w') as f:
        json.dump({'source': str(SRC), 'count': len(symlink_rows), 'outside_count': len(outside), 'broken_count': len(broken), 'rows': symlink_rows}, f, indent=2, sort_keys=True)
        f.write('\n')
    hardlinks = []
    for p in sorted(SRC.rglob('*')):
        if p.is_file() and not p.is_symlink() and p.stat().st_nlink > 1:
            hardlinks.append({'path': str(p.relative_to(SRC)), 'nlink': p.stat().st_nlink, 'inode': p.stat().st_ino})
    git_paths = [str(p.relative_to(SRC)) for p in SRC.rglob('.git') if p.name == '.git']
    return symlink_rows, outside, broken, hardlinks, git_paths


def hash_input_tree(rows_count_expected_min=1):
    paths = []
    for p in sorted(SRC.rglob('*')):
        if p.is_file() or p.is_symlink():
            paths.append(str(p.relative_to(SRC)))
    with mp.Pool(processes=min(12, os.cpu_count() or 2)) as pool:
        rows = pool.map(rel_hash_one, [(str(SRC), rel) for rel in paths], chunksize=256)
    with (EV / 'input-tree-manifest.jsonl').open('w') as f:
        for row in rows:
            f.write(json.dumps(row, sort_keys=True) + '\n')
    return rows


def main():
    started = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    copy_manifest_sources()
    copied, excluded = copy_vendor_payloads()
    (SRC / '.scmversion').write_text(SCMVERSION)
    # Ensure no inherited version counter controls the experiment; each build script pins it explicitly.
    if (SRC / '.version').exists():
        (SRC / '.version').unlink()
    symlink_rows, outside, broken, hardlinks, git_paths = audit_links_and_metadata()
    key_hashes = {rel: sha256_file(SRC / rel) for rel in EXPECTED}
    key_ok = key_hashes == EXPECTED
    input_rows = hash_input_tree()
    vendor_generated_present = []
    for dest_rel in VENDOR:
        for p in (SRC / dest_rel).rglob('*'):
            if p.is_file() and generated_like(p):
                vendor_generated_present.append(str(p.relative_to(SRC)))
    audit = {
        'created_utc': started,
        'source': str(SRC),
        'method': 'tar ordinary file copies from preserved NUL manifest; vendor payload copied as real files; no hardlinks; no Git metadata',
        'scmversion': SCMVERSION,
        'scmversion_purpose': 'private release metadata pin preserving -o-g5f6c469e916c-dirty without shared Git index access',
        'key_source_hashes': key_hashes,
        'key_source_hashes_match_expected': key_ok,
        'vendor_source_files_copied': len(copied),
        'vendor_generated_files_excluded': len(excluded),
        'vendor_generated_files_present_in_private_copy': vendor_generated_present,
        'symlink_count': len(symlink_rows),
        'symlinks_outside_source': outside,
        'broken_symlinks': broken,
        'hardlinked_files': hardlinks,
        'git_metadata_paths': git_paths,
        'input_tree_file_or_symlink_count': len(input_rows),
        'external_read_only_inputs': [
            '/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e',
            '/home/bruce/kernel_build/oneplus11_a16/kernel_platform/build/kernel/build-tools/path/linux-x86/dtc',
            '/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/out/stock-boot-fdt.dtb'
        ],
        'escape_pass': not outside and not hardlinks and not git_paths and not vendor_generated_present and key_ok,
    }
    (EV / 'isolation-audit.json').write_text(json.dumps(audit, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'source': str(SRC), 'input_entries': len(input_rows), 'vendor_copied': len(copied),
                      'vendor_generated_excluded': len(excluded), 'symlinks': len(symlink_rows),
                      'escape_pass': audit['escape_pass'], 'broken_symlinks': len(broken)}, indent=2))
    return 0 if audit['escape_pass'] else 2

if __name__ == '__main__':
    sys.exit(main())
