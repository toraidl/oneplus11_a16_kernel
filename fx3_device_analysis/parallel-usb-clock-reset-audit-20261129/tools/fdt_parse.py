#!/usr/bin/env python3
"""Minimal flattened-device-tree reader (read-only).

Prints nodes/properties of a .dtb with the absolute byte offset of every
property inside the DTB blob, so the audit can cite the packed artifact
rather than a re-decompiled text file.
"""
import json
import struct
import sys

FDT_MAGIC = 0xd00dfeed
BEGIN_NODE, END_NODE, PROP, NOP, END = 1, 2, 3, 4, 9


def parse(path):
    buf = open(path, 'rb').read()
    magic, totalsize, off_struct, off_strings, off_rsv, version, last_comp, \
        boot_cpuid, size_strings, size_struct = struct.unpack('>10I', buf[:40])
    if magic != FDT_MAGIC:
        raise SystemExit('not a DTB')
    nodes = {}
    path_stack = []
    pos = off_struct
    cur = None
    while True:
        tok = struct.unpack('>I', buf[pos:pos + 4])[0]
        pos += 4
        if tok == BEGIN_NODE:
            end = buf.index(b'\0', pos)
            name = buf[pos:end].decode('utf-8', 'replace')
            pos = (end + 4) & ~3
            path_stack.append(name)
            cur = {'path': '/'.join(path_stack) or '/', 'props': {}}
            nodes[cur['path']] = cur
        elif tok == END_NODE:
            path_stack.pop()
            cur = nodes.get('/'.join(path_stack) or '/')
        elif tok == PROP:
            ln, nameoff = struct.unpack('>II', buf[pos:pos + 8])
            pos += 8
            name_end = buf.index(b'\0', off_strings + nameoff)
            name = buf[off_strings + nameoff:name_end].decode('utf-8', 'replace')
            val = buf[pos:pos + ln]
            cur['props'][name] = {'offset': pos, 'len': ln, 'hex': val.hex()}
            pos = (pos + ln + 3) & ~3
        elif tok == NOP:
            continue
        elif tok == END:
            break
        else:
            raise SystemExit('bad token %d at %d' % (tok, pos))
    return {'path': path, 'size': len(buf), 'nodes': nodes}


def cells(node, prop):
    v = node['props'][prop]['hex']
    return [int(v[i:i + 8], 16) for i in range(0, len(v), 8)]


def find(nodes, path):
    return nodes.get(path)


if __name__ == '__main__':
    tree = parse(sys.argv[1])
    print(json.dumps({'dtb': tree['path'], 'size': tree['size'],
                      'node_count': len(tree['nodes'])}, indent=1))
