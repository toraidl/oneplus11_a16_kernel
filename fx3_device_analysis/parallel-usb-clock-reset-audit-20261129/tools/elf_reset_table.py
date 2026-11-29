#!/usr/bin/env python3
"""Read a qcom_reset_map[] array out of a linked module (read-only).

struct qcom_reset_map in this tree (drivers/clk/qcom/reset.h) is packed as
u32 reg; u8 bit; u8 udelay; u32 bitmask = 12 bytes.  The array is static
const data in .rodata with no relocations, so the shipped .ko carries the
exact offset/bit values used by reset_control_{assert,deassert}().

Usage: elf_reset_table.py <module.ko> <array-symbol> <out.json>
"""
import json
import struct
import sys


def sh(b, off):
    return struct.unpack_from('<IIQQQQIIQQ', b, off)


def main(path, arraysym, outpath):
    b = open(path, 'rb').read()
    e_shoff = struct.unpack_from('<Q', b, 0x28)[0]
    e_shentsize = struct.unpack_from('<H', b, 0x3a)[0]
    e_shnum = struct.unpack_from('<H', b, 0x3c)[0]
    e_shstrndx = struct.unpack_from('<H', b, 0x3e)[0]
    secs = [sh(b, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    strtab = secs[e_shstrndx]
    names = {}
    for i, h in enumerate(secs):
        end = b.index(b'\0', strtab[4] + h[0])
        names[b[strtab[4] + h[0]:end].decode()] = i
    symtab = secs[names['.symtab']]
    symstr = secs[symtab[6]]
    res = None
    for k in range(symtab[5] // symtab[9]):
        st_name, st_info, st_other, st_shndx, st_value, st_size = struct.unpack_from(
            '<IBBHQQ', b, symtab[4] + k * symtab[9])
        end = b.index(b'\0', symstr[4] + st_name)
        nm = b[symstr[4] + st_name:end].decode()
        if nm == arraysym:
            res = (st_shndx, st_value, st_size)
            break
    if not res:
        raise SystemExit('symbol not found')
    secidx, value, size = res
    h = secs[secidx]
    base = h[4] + (value - h[3])
    table = {}
    for j in range(size // 12):
        reg, bit, udelay, bitmask = struct.unpack_from('<IBBI', b, base + j * 12)
        table[j] = {'reg': '0x%x' % reg, 'bit': bit,
                    'udelay': udelay, 'bitmask': '0x%x' % bitmask}
    d = {'module': path, 'array': arraysym, 'section': names['.rodata'],
         'bytes': size, 'entries': len(table), 'table': table}
    open(outpath, 'w').write(json.dumps(d, indent=1, sort_keys=True) + '\n')
    print(json.dumps({k: d[k] for k in ('array', 'bytes', 'entries')}))


if __name__ == '__main__':
    main(*sys.argv[1:4])
