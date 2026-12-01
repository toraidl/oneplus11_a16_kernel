#!/usr/bin/env python3
"""Minimal read-only FDT parser: dtb -> {path: {prop: bytes}} preserving order."""
import struct, sys
def parse(blob):
    magic, tot, off_struct, off_strings, off_rsv, ver, lcv, bcpu, sz_str, sz_struct = struct.unpack_from(">10I", blob, 0)
    assert magic == 0xd00dfeed
    strs = blob[off_strings:off_strings+sz_str]
    def s(o): return strs[o:strs.index(b"\0", o)].decode()
    p = off_struct; stack = []; nodes = {}; order = []
    while True:
        tok, = struct.unpack_from(">I", blob, p); p += 4
        if tok == 1:
            e = blob.index(b"\0", p); name = blob[p:e].decode(); p = (e + 4) & ~3
            stack.append(name); path = "/" + "/".join(stack[1:]); nodes[path] = {}; order.append(path)
        elif tok == 2: stack.pop()
        elif tok == 3:
            ln, no = struct.unpack_from(">II", blob, p); p += 8
            nodes["/" + "/".join(stack[1:])][s(no)] = blob[p:p+ln]; p = (p + ln + 3) & ~3
        elif tok == 4: continue
        elif tok == 9: break
    return nodes, order
def load(path):
    return parse(open(path, "rb").read())
def cells(b): return list(struct.unpack(">%dI" % (len(b)//4), b)) if len(b) % 4 == 0 else None
def strlist(b): return b.rstrip(b"\0").decode(errors="replace").split("\0")
def phandles(nodes):
    m = {}
    for path, props in nodes.items():
        for k in ("phandle", "linux,phandle"):
            if k in props: m[cells(props[k])[0]] = path
    return m
