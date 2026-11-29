#!/usr/bin/env python3
"""Offline ELF __versions and Module.symvers audit. No build actions."""
from __future__ import annotations

import csv
import hashlib
import json
import struct
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def parse_elf_sections(path: Path):
    data = path.read_bytes()
    if data[:4] != b'\x7fELF':
        raise ValueError(f'{path}: not ELF')
    ei_class, ei_data = data[4], data[5]
    endian = '<' if ei_data == 1 else '>' if ei_data == 2 else None
    if endian is None:
        raise ValueError(f'{path}: unknown ELF endianness')
    if ei_class == 2:
        ehdr = struct.unpack_from(endian + 'HHIQQQIHHHHHH', data, 16)
        shoff, shentsize, shnum, shstrndx = ehdr[5], ehdr[10], ehdr[11], ehdr[12]
        shfmt = endian + 'IIQQQQIIQQ'
    elif ei_class == 1:
        ehdr = struct.unpack_from(endian + 'HHIIIIIHHHHHH', data, 16)
        shoff, shentsize, shnum, shstrndx = ehdr[5], ehdr[10], ehdr[11], ehdr[12]
        shfmt = endian + 'IIIIIIIIII'
    else:
        raise ValueError(f'{path}: unknown ELF class')
    if shoff == 0 or shnum == 0:
        raise ValueError(f'{path}: no section table')
    raw_sections = []
    for i in range(shnum):
        vals = struct.unpack_from(shfmt, data, shoff + i * shentsize)
        if ei_class == 2:
            name, typ, flags, addr, off, size, link, info, align, entsize = vals
        else:
            name, typ, flags, addr, off, size, link, info, align, entsize = vals
        raw_sections.append(dict(index=i, name_off=name, type=typ, flags=flags, addr=addr,
                                 offset=off, size=size, link=link, info=info,
                                 align=align, entsize=entsize))
    shstr = raw_sections[shstrndx]
    strings = data[shstr['offset']:shstr['offset'] + shstr['size']]
    def cstr(off):
        end = strings.find(b'\0', off)
        return strings[off:end].decode('utf-8', 'replace') if end >= 0 else ''
    for sec in raw_sections:
        sec['name'] = cstr(sec['name_off'])
    return data, raw_sections, endian, ei_class


def parse_versions(path: Path):
    data, sections, endian, ei_class = parse_elf_sections(path)
    sec = next((s for s in sections if s['name'] == '__versions'), None)
    if sec is None:
        raise ValueError(f'{path}: no __versions section')
    # Linux struct modversion_info is 64 bytes on LP64: unsigned long crc
    # followed by 64-sizeof(unsigned long) bytes of NUL-padded name.  The CRC
    # values themselves are 32-bit genksyms values stored in the low half.
    ent = 64 if ei_class == 2 else 32
    if sec['size'] % ent:
        raise ValueError(f"{path}: __versions size 0x{sec['size']:x} not multiple of {ent}")
    rows = []
    for idx in range(sec['size'] // ent):
        off = sec['offset'] + idx * ent
        if ei_class == 2:
            crc64 = struct.unpack_from(endian + 'Q', data, off)[0]
            crc = crc64 & 0xffffffff
            name_raw = data[off + 8:off + 64]
        else:
            crc = struct.unpack_from(endian + 'I', data, off)[0]
            name_raw = data[off + 4:off + 32]
        name = name_raw.split(b'\0', 1)[0].decode('ascii', 'replace')
        rows.append(dict(index=idx, section_offset=idx * ent, file_offset=off,
                         crc=crc, crc_hex=f'0x{crc:08x}', symbol=name))
    return dict(path=str(path), sha256=sha256(path), section=sec, entry_size=ent,
                elf_class=ei_class, rows=rows)


def parse_symvers(path: Path):
    rows = []
    result = {}
    for line_no, line in enumerate(path.read_text(errors='replace').splitlines(), 1):
        fields = line.split('\t')
        if len(fields) < 3 or not fields[0].startswith('0x'):
            continue
        row = dict(line=line_no, crc=int(fields[0], 16), crc_hex=fields[0],
                   symbol=fields[1], owner=fields[2], export=fields[3] if len(fields) > 3 else '')
        rows.append(row)
        result.setdefault(row['symbol'], row)
    return dict(path=str(path), sha256=sha256(path), rows=rows, by_symbol=result)


def compare(module_path: Path, kernel_path: Path, peer_path: Path):
    mv = parse_versions(module_path)
    kern = parse_symvers(kernel_path)
    peer = parse_symvers(peer_path)
    comparisons = []
    counts = dict(kernel=0, peer=0, untracked=0, match=0, mismatch=0)
    for row in mv['rows']:
        sym = row['symbol']
        if sym in kern['by_symbol']:
            source = 'kernel'
            target = kern['by_symbol'][sym]
        elif sym in peer['by_symbol']:
            source = 'peer'
            target = peer['by_symbol'][sym]
        else:
            source = 'untracked'
            target = None
        counts[source] += 1
        status = 'untracked' if target is None else ('match' if target['crc'] == row['crc'] else 'mismatch')
        if status in counts:
            counts[status] += 1
        comparisons.append(dict(
            module_index=row['index'], file_offset=f"0x{row['file_offset']:x}",
            symbol=sym, module_crc=row['crc_hex'], source=source,
            target_crc=(target['crc_hex'] if target else ''),
            target_owner=(target['owner'] if target else ''),
            target_line=(target['line'] if target else 0), status=status,
        ))
    return dict(module={k: mv[k] for k in ('path','sha256','entry_size','elf_class')},
                section={k: mv['section'][k] for k in ('name','offset','size','align')},
                counts=counts, comparisons=comparisons)


def main():
    base = Path('/home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129/source')
    aud = Path('/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129')
    kernel = base / 'kernel/kernel-Module.symvers'
    peer = base / 'kernel/peer-Module.symvers'
    modules = [base / 'modules/qcom_iommu_util.ko', base / 'modules/iommu-logger.ko']
    out = {
        'kernel_symvers': {'path': str(kernel), 'sha256': sha256(kernel)},
        'peer_symvers': {'path': str(peer), 'sha256': sha256(peer)},
        'modules': [],
        'totals': dict(imports=0, kernel=0, peer=0, untracked=0, match=0, mismatch=0),
    }
    all_rows = []
    for mp in modules:
        r = compare(mp, kernel, peer)
        out['modules'].append(r)
        for k in out['totals']:
            if k == 'imports':
                out['totals'][k] += len(r['comparisons'])
            else:
                out['totals'][k] += r['counts'][k]
        for row in r['comparisons']:
            all_rows.append({'module': mp.name, **row})
    (aud / 'raw/modversion-comparison.json').write_text(json.dumps(out, indent=2, sort_keys=True) + '\n')
    with (aud / 'raw/modversion-comparison.tsv').open('w', newline='') as f:
        fields = ['module','module_index','file_offset','symbol','module_crc','source','target_crc','target_owner','target_line','status']
        w = csv.DictWriter(f, fields, delimiter='\t')
        w.writeheader(); w.writerows(all_rows)
    print(json.dumps(out['totals'], sort_keys=True))
    for r in out['modules']:
        print(r['module']['path'], r['counts'])
        for row in r['comparisons']:
            if row['status'] != 'match':
                print('NONMATCH', r['module']['path'], row)

if __name__ == '__main__':
    main()
