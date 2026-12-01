#!/usr/bin/env python3
"""Per-section SHA-256 of an ELF relocatable, for path-independent module comparison."""
import hashlib, struct, sys

def sections(path):
    d = open(path, 'rb').read()
    assert d[:4] == b'\x7fELF' and d[4] == 2
    shoff, = struct.unpack_from('<Q', d, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', d, 0x3a)
    hdrs = [struct.unpack_from('<IIQQQQIIQQ', d, shoff + i * shentsize) for i in range(shnum)]
    stro = hdrs[shstrndx][4]
    out = {}
    for h in hdrs:
        name = d[stro + h[0]:d.index(b'\0', stro + h[0])].decode()
        data = b'' if h[1] == 8 else d[h[4]:h[4] + h[5]]
        out[name] = (h[1], h[5], hashlib.sha256(data).hexdigest())
    return out

if __name__ == '__main__':
    a, b = sections(sys.argv[1]), sections(sys.argv[2])
    same = diff = 0
    for n in sorted(set(a) | set(b)):
        if a.get(n) == b.get(n):
            same += 1
        else:
            diff += 1
            print('DIFF', n, a.get(n, ('-', '-', '-'))[1:], b.get(n, ('-', '-', '-'))[1:])
    print(f'sections identical={same} different={diff}')
