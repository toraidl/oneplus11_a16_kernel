#!/usr/bin/env python3
"""Resolve a qcom clk object's runtime .name string from the shipped .ko.

This walks the actual ELF (ET_REL) relocations:
  array slot -> &obj.clkr -> clkr.hw.init -> clk_init_data.name -> C string
so the result does not depend on the symbol name or on the current header.

Usage: elf_clock_name.py <module.ko> <array-symbol> <index>
"""
import struct
import sys

ABS64 = 257


def sections(b):
    shoff = struct.unpack_from('<Q', b, 0x28)[0]
    shent = struct.unpack_from('<H', b, 0x3a)[0]
    shnum = struct.unpack_from('<H', b, 0x3c)[0]
    shstr = struct.unpack_from('<H', b, 0x3e)[0]
    secs = [struct.unpack_from('<IIQQQQIIQQ', b, shoff + i * shent) for i in range(shnum)]
    names = {}
    for i, h in enumerate(secs):
        end = b.index(b'\0', secs[shstr][4] + h[0])
        names[i] = b[secs[shstr][4] + h[0]:end].decode()
    return secs, names


def symtab(b, secs, names):
    st = [h for i, h in enumerate(secs) if names[i] == '.symtab'][0]
    strtab = secs[st[6]]
    out = {}
    for k in range(st[5] // st[9]):
        nameoff, info, other, shndx, value, size = struct.unpack_from('<IBBHQQ', b, st[4] + k * st[9])
        end = b.index(b'\0', strtab[4] + nameoff)
        out[k] = {'name': b[strtab[4] + nameoff:end].decode(),
                  'shndx': shndx, 'value': value, 'size': size,
                  'type': info & 0xf}
    return out


def relocs(b, secs, names):
    """(target_shndx, r_offset) -> (sym_index, addend, type)."""
    out = {}
    for i, h in enumerate(secs):
        if h[1] != 4:  # SHT_RELA
            continue
        target = h[7]
        for k in range(h[5] // h[9]):
            off, info, add = struct.unpack_from('<QQq', b, h[4] + k * h[9])
            out[(target, off)] = (info >> 32, add, info & 0xffffffff)
    return out


def resolve(secs, syms, rel, target_sec, off, add=None, symidx=None):
    """Resolve a pointer stored at (target_sec, off) to (section, offset)."""
    if add is None:
        r = rel.get((target_sec, off))
        if not r:
            return None
        symidx, add, typ = r
        if typ != ABS64:
            return None
    if symidx == 0:
        return (target_sec, add)
    s = syms[symidx]
    if s['type'] == 3:  # STT_SECTION
        return (s['shndx'], add)
    return (s['shndx'], s['value'] + add)


def cstr(b, secs, loc):
    sec, off = loc
    h = secs[sec]
    start = h[4] + off
    end = b.index(b'\0', start)
    return b[start:end].decode(errors='replace')


def main(path, arraysym, index):
    b = open(path, 'rb').read()
    secs, names = sections(b)
    syms = symtab(b, secs, names)
    rel = relocs(b, secs, names)
    arr = [s for s in syms.values() if s['name'] == arraysym]
    if len(arr) != 1:
        raise SystemExit('array not found')
    a = arr[0]
    # array entry pointer
    ent = a['value'] + 8 * int(index)
    loc = resolve(secs, syms, rel, a['shndx'], ent)
    if not loc:
        print('%s[%s] = NULL (no relocation)' % (arraysym, index))
        return
    clkr_sec, clkr_off = loc
    # clk_hw.init is at clkr+16
    init = resolve(secs, syms, rel, clkr_sec, clkr_off + 16)
    if not init:
        print('init pointer unresolved')
        return
    name = resolve(secs, syms, rel, init[0], init[1])
    print('%s[%s] clkr=%s+0x%x init=%s+0x%x name=%r' % (
        arraysym, index, names[clkr_sec], clkr_off,
        names[init[0]], init[1], cstr(b, secs, name) if name else None))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3])
