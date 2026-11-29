#!/usr/bin/env python3
"""Inventory symvers files and dist directories under kernel_build; targeted CRC hits only.

This is filename/metadata plus small-text scanning.  It deliberately does not
scan huge vmlinux/Image payloads wholesale.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
AUD = Path('/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129')
TARGETS = {'0x4b0f89f7': 'iommu_get_msi_cookie/module-value', '0xd8813281': 'iommu_put_dma_cookie/module-value'}
RAW_TARGETS = {bytes.fromhex(x): x for x in ('f7890f4b','813281d8')}  # little-endian byte patterns
PRUNE_NAMES = {'.git', '.repo', '.cache', '__pycache__'}
MAX_TEXT_SCAN = 8 * 1024 * 1024


def sha256_file(path: Path, limit=None):
    h = hashlib.sha256()
    n = 0
    try:
        with path.open('rb') as f:
            while True:
                want = 1024 * 1024 if limit is None else min(1024 * 1024, limit - n)
                if want <= 0:
                    break
                b = f.read(want)
                if not b:
                    break
                h.update(b); n += len(b)
    except (OSError, PermissionError) as e:
        return None, str(e)
    return h.hexdigest(), None


def is_probably_text(data: bytes) -> bool:
    if not data:
        return True
    sample = data[:4096]
    if b'\0' in sample:
        return False
    try:
        sample.decode('utf-8')
        return True
    except UnicodeDecodeError:
        return False


def parse_symvers(path: Path):
    rows = []
    target_symbol_rows = []
    target_crc_rows = []
    owners = {}
    try:
        with path.open('r', errors='replace') as f:
            for line_no, line in enumerate(f, 1):
                fields = line.rstrip('\n').split('\t')
                if len(fields) < 3 or not fields[0].startswith('0x'):
                    continue
                crc, sym, owner = fields[0].lower(), fields[1], fields[2]
                rows.append((line_no, crc, sym, owner))
                owners[owner] = owners.get(owner, 0) + 1
                if sym in ('iommu_get_msi_cookie', 'iommu_put_dma_cookie', 'module_layout'):
                    target_symbol_rows.append(dict(line=line_no, crc=crc, symbol=sym, owner=owner))
                if crc in TARGETS:
                    target_crc_rows.append(dict(line=line_no, crc=crc, symbol=sym, owner=owner,
                                                meaning=TARGETS[crc]))
    except (OSError, UnicodeError) as e:
        return {'path': str(path), 'error': str(e)}
    return {'path': str(path), 'rows': len(rows), 'owners': owners,
            'target_symbol_rows': target_symbol_rows,
            'target_crc_rows': target_crc_rows}


def identity_for(path: Path):
    # Locate nearby build identity metadata without hashing large binaries.
    candidates = []
    for base in [path.parent, path.parent.parent, path.parent.parent.parent]:
        if not str(base).startswith(str(ROOT)):
            continue
        for rel in ['.config', 'include/generated/utsrelease.h', 'include/generated/compile.h',
                    'include/config/kernel.release', 'gki-info.txt', 'abi.prop']:
            p = base / rel
            if p.exists() and p.is_file():
                key = str(p)
                if key not in [x['path'] for x in candidates]:
                    item = {'path': key}
                    try:
                        data = p.read_bytes()
                        item['sha256'] = hashlib.sha256(data).hexdigest()
                        if len(data) < 4096:
                            item['text'] = data.decode('utf-8', 'replace')[:1000]
                        elif rel == '.config':
                            text = data.decode('utf-8', 'replace')
                            vals = []
                            for k in ['CONFIG_LOCALVERSION','CONFIG_TRIM_UNUSED_KSYMS','CONFIG_MODVERSIONS',
                                      'CONFIG_IOMMU_DMA','CONFIG_ANDROID_KABI_RESERVE','CONFIG_LTO_CLANG',
                                      'CONFIG_CFI_CLANG','CONFIG_KEXEC','CONFIG_KEXEC_FILE','CONFIG_ZSMALLOC',
                                      'CONFIG_MODULE_SIG_ALL','CONFIG_ARCH_KONA','CONFIG_OPLUS_SYSTEM_KERNEL_QCOM']:
                                for line in text.splitlines():
                                    if line.startswith(k + '=') or line.startswith('# ' + k + ' is not set'):
                                        vals.append(line)
                            item['selected_config'] = vals
                    except OSError as e:
                        item['error'] = str(e)
                    candidates.append(item)
    return candidates


def main():
    symvers = []
    dists = []
    errors = []
    scanned_dirs = 0
    scanned_files = 0
    for dp, dn, fn in os.walk(ROOT, topdown=True, followlinks=False):
        dn[:] = [d for d in dn if d not in PRUNE_NAMES]
        scanned_dirs += 1
        scanned_files += len(fn)
        dpath = Path(dp)
        if dpath.name == 'dist':
            try:
                entries = []
                for child in sorted(dpath.iterdir(), key=lambda p: p.name):
                    try:
                        st = child.lstat()
                        entries.append({'name': child.name, 'size': st.st_size,
                                        'type': 'dir' if child.is_dir() else 'file' if child.is_file() else 'other'})
                    except OSError as e:
                        entries.append({'name': child.name, 'error': str(e)})
                dists.append({'path': str(dpath), 'entries': entries})
            except OSError as e:
                errors.append({'path': str(dpath), 'error': str(e)})
        for name in fn:
            if name == 'Module.symvers' or name.endswith('.symvers'):
                symvers.append(dpath / name)

    symvers_results = []
    crc_hits = []
    for p in sorted(set(symvers)):
        r = parse_symvers(p)
        st = None
        try:
            st = p.stat()
            r['size'] = st.st_size
        except OSError as e:
            r['stat_error'] = str(e)
        h, err = sha256_file(p)
        if h: r['sha256'] = h
        if err: r['hash_error'] = err
        r['identity'] = identity_for(p)
        symvers_results.append(r)
        for hit in r.get('target_crc_rows', []):
            crc_hits.append({'path': str(p), 'kind': 'symvers-target-crc-row', **hit})

    # Bounded scan of direct dist files: all small text-like files and direct
    # relevant module binary payloads.  No huge Image/vmlinux scans.
    dist_file_hits = []
    relevant_modules = []
    for d in dists:
        dp = Path(d['path'])
        for ent in d.get('entries', []):
            if ent.get('type') != 'file':
                continue
            p = dp / ent['name']
            size = ent.get('size', 0)
            scan = False
            mode = None
            if ent['name'] in ('qcom_iommu_util.ko', 'iommu-logger.ko'):
                scan = True; mode = 'relevant-module-binary'
                h, err = sha256_file(p)
                relevant_modules.append({'path': str(p), 'size': size, 'sha256': h, 'error': err})
            elif size <= MAX_TEXT_SCAN and not ent['name'].endswith(('.img', '.gz', '.tar.gz', '.zip')):
                scan = True; mode = 'small-dist-file'
            if not scan:
                continue
            try:
                data = p.read_bytes()
            except OSError as e:
                dist_file_hits.append({'path': str(p), 'mode': mode, 'error': str(e)})
                continue
            ascii_hits = [x for x in TARGETS if x.encode() in data]
            raw_hits = [v for k, v in RAW_TARGETS.items() if k in data]
            if ascii_hits or raw_hits:
                dist_file_hits.append({'path': str(p), 'mode': mode, 'size': size,
                                       'ascii_crc_hits': ascii_hits, 'raw_le_crc_hits': raw_hits,
                                       'probably_text': is_probably_text(data)})
            if mode == 'small-dist-file' and size > 1024 * 1024 and not is_probably_text(data):
                # metadata only; the hit scan above is still bounded by size.
                pass

    result = {
        'root': str(ROOT),
        'walked_directories': scanned_dirs,
        'walked_file_entries': scanned_files,
        'symvers_count': len(set(symvers)),
        'dist_count': len(dists),
        'target_crcs': TARGETS,
        'symvers': symvers_results,
        'crc_hits': crc_hits,
        'dist_file_hits': dist_file_hits,
        'relevant_modules': relevant_modules,
        'dist_directories': [{k: d[k] for k in ('path',)} | {'entry_count': len(d.get('entries', []))} for d in dists],
        'errors': errors,
    }
    (AUD / 'raw/kernel-build-symvers-dist-inventory.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')

    # Compact TSVs for review.
    with (AUD / 'raw/symvers-inventory.tsv').open('w') as f:
        f.write('path\tsha256\tsize\trows\tvmlinux_rows\tiommu_get_msi_cookie\tiommu_put_dma_cookie\tmodule_layout\n')
        for r in symvers_results:
            syms = {x['symbol']: x for x in r.get('target_symbol_rows', [])}
            def cell(sym):
                x = syms.get(sym)
                return (x['crc'] + '/' + x['owner'] + '@' + str(x['line'])) if x else ''
            owners = r.get('owners', {})
            f.write('\t'.join([r['path'], r.get('sha256',''), str(r.get('size','')), str(r.get('rows','')),
                               str(owners.get('vmlinux','')), cell('iommu_get_msi_cookie'),
                               cell('iommu_put_dma_cookie'), cell('module_layout')]) + '\n')
    with (AUD / 'raw/target-crc-hits.tsv').open('w') as f:
        f.write('kind\tpath\tline\tsymbol\tcrc\towner\tmode\n')
        for h in crc_hits:
            f.write('\t'.join([h['kind'], h['path'], str(h.get('line','')), h.get('symbol',''), h.get('crc',''), h.get('owner',''), '']) + '\n')
        for h in dist_file_hits:
            for crc in h.get('ascii_crc_hits', []):
                f.write('\t'.join(['dist-ascii-hit', h['path'], '', '', crc, '', h['mode']]) + '\n')
            for crc in h.get('raw_le_crc_hits', []):
                f.write('\t'.join(['dist-raw-le-hit', h['path'], '', '', crc, '', h['mode']]) + '\n')
    print(json.dumps({k: result[k] for k in ['walked_directories','walked_file_entries','symvers_count','dist_count']}, sort_keys=True))
    print('crc_hits', len(crc_hits), 'dist_file_hits', len(dist_file_hits), 'relevant_modules', len(relevant_modules), 'errors', len(errors))

if __name__ == '__main__':
    main()
