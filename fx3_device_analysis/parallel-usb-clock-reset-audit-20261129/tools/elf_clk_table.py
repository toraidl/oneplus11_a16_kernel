#!/usr/bin/env python3
"""Reconstruct a qcom clk provider's clock table from the packaged .ko.

The driver's `static struct clk_regmap *gcc_*_clocks[]` is a 1-D array of
pointers.  In the linked module each non-NULL slot has an R_AARCH64_ABS64
relocation whose addend is the address of the `.clkr` member inside one of
the static clock objects; NULL slots have no relocation (zero-initialised).
This tool reads the actual ELF, so the id -> object mapping is taken from
the shipped module rather than from the current source tree.

Usage: elf_clk_table.py <module.ko> <array-symbol> <out.json>
"""
import json
import re
import subprocess
import sys


def elf_symbols(path):
    objs = []
    for line in subprocess.check_output(['readelf', '-sW', path], text=True).splitlines():
        m = re.match(r'\s*\d+:\s+([0-9a-f]{16})\s+(\d+)\s+OBJECT\s+\w+\s+DEFAULT\s+(\d+)\s+(\S+)', line)
        if m:
            objs.append((int(m.group(3)), int(m.group(1), 16), int(m.group(2)), m.group(4)))
    objs.sort(key=lambda x: (x[0], x[1]))
    return objs


def containing(objs, sec, addr):
    for s, a, size, name in objs:
        if s == sec and a <= addr < a + size:
            return name, addr - a
    return None, None


def relocs(path):
    out = {}
    for line in subprocess.check_output(['readelf', '-rW', path], text=True).splitlines():
        m = re.match(r'^([0-9a-f]{16})\s+[0-9a-f]+\s+R_AARCH64_ABS64\s+\S+\s+\.data \+ ([0-9a-f]+)', line)
        if m:
            out[int(m.group(1), 16)] = int(m.group(2), 16)
    return out


def main(path, arraysym, outpath):
    syms = elf_symbols(path)
    arr = [x for x in syms if x[3] == arraysym]
    if len(arr) != 1:
        raise SystemExit('array symbol not found/unique: %r' % arr)
    sec, start, size, _ = arr[0]
    table = {}
    for i in range(size // 8):
        add = relocs(path).get(start + 8 * i)
        if add is None:
            table[i] = {'registered': False, 'object': None, 'member_offset': None}
        else:
            name, off = containing(syms, sec, add)
            table[i] = {'registered': True, 'object': name, 'member_offset': off}
    d = {'module': path, 'array': arraysym, 'section': sec, 'start': start,
         'bytes': size, 'entries': len(table), 'table': table}
    open(outpath, 'w').write(json.dumps(d, indent=1, sort_keys=True) + '\n')
    print(json.dumps({k: d[k] for k in ('array', 'bytes', 'entries')}))


if __name__ == '__main__':
    main(*sys.argv[1:4])
