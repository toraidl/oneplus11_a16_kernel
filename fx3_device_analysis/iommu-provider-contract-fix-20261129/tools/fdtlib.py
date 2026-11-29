#!/usr/bin/env python3
"""Small reusable flattened-device-tree parser for host-only validation."""
from __future__ import annotations
import struct
from pathlib import Path

def sha256_file(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def cells(blob):
    if len(blob) % 4:
        raise ValueError('property length is not cell aligned')
    return list(struct.unpack('>' + 'I' * (len(blob)//4), blob)) if blob else []

def one(blob):
    if blob is None or len(blob) != 4:
        raise ValueError('property missing or not one u32 cell')
    return struct.unpack('>I', blob)[0]

def strings(blob):
    if not blob:
        return []
    if not blob.endswith(b'\0'):
        raise ValueError('malformed string list')
    return [x.decode('utf-8') for x in blob[:-1].split(b'\0')]

class FDT:
    def __init__(self, path):
        self.path = str(path)
        self.blob = Path(path).read_bytes()
        self.nodes = {}
        self.order = []
        self.phandles = {}
        self._parse()

    def _parse(self):
        b = self.blob
        if len(b) < 40:
            raise ValueError('short DTB')
        magic,total,offst,offstr,offrsv,ver,compat,bootcpuid,szstr,szstruct = struct.unpack('>10I', b[:40])
        if magic != 0xd00dfeed or total > len(b) or offst + szstruct > len(b) or offstr + szstr > len(b):
            raise ValueError('bad DTB header')
        stack=[]; pos=offst
        while pos + 4 <= offst + szstruct:
            tok=struct.unpack_from('>I', b, pos)[0]; pos += 4
            if tok == 1:  # BEGIN_NODE
                end=b.index(b'\0',pos); name=b[pos:end].decode('utf-8','replace'); pos=(end+4)&~3
                if not stack:
                    path='/' if name=='' else '/' + name
                else:
                    path=(stack[-1].rstrip('/') + '/' + name) if stack[-1] != '/' else '/' + name
                stack.append(path)
                self.nodes[path]={'props':{},'prop_order':[]}
                self.order.append(path)
            elif tok == 2:
                if not stack: raise ValueError('END_NODE without node')
                stack.pop()
            elif tok == 3:
                ln,noff=struct.unpack_from('>II', b, pos); pos += 8
                if pos + ln > len(b): raise ValueError('truncated property')
                ne=b.index(b'\0', offstr+noff); name=b[offstr+noff:ne].decode('utf-8','replace')
                if not stack: raise ValueError('property outside node')
                val=b[pos:pos+ln]
                if name in self.nodes[stack[-1]]['props']:
                    raise ValueError(f'duplicate property {name} at {stack[-1]}')
                self.nodes[stack[-1]]['props'][name]=val
                self.nodes[stack[-1]]['prop_order'].append(name)
                pos=(pos+ln+3)&~3
            elif tok == 4:
                pass
            elif tok == 9:
                break
            else:
                raise ValueError(f'bad token {tok} at {pos-4:x}')
        if stack: raise ValueError('unterminated node stack')
        for p,n in self.nodes.items():
            v=n['props'].get('phandle')
            if v is not None:
                h=one(v)
                self.phandles.setdefault(h,[]).append(p)

    def props(self,path):
        return self.nodes[path]['props']

    def cellprop(self,path,prop):
        return cells(self.props(path)[prop])

    def oneprop(self,path,prop):
        return one(self.props(path)[prop])

    def strprop(self,path,prop):
        return strings(self.props(path)[prop])

    def phandle_path(self,h):
        xs=self.phandles.get(h,[])
        if len(xs) != 1:
            raise ValueError(f'phandle 0x{h:x} resolves to {len(xs)} nodes')
        return xs[0]

    def parse_specifiers(self,path,prop,cellprop):
        blob=self.props(path).get(prop,b'')
        words=cells(blob)
        out=[]; pos=0
        while pos < len(words):
            h=words[pos]; pos += 1
            provider=self.phandle_path(h)
            cv=self.nodes[provider]['props'].get(cellprop)
            if cv is None or len(cv) != 4:
                raise ValueError(f'provider {provider} lacks scalar {cellprop}')
            n=one(cv)
            if n > 16 or pos+n > len(words):
                raise ValueError(f'{path}/{prop} truncated or implausible specifier at provider {provider}')
            args=words[pos:pos+n]; pos += n
            out.append({'phandle':h,'provider':provider,'args':args})
        return out

    def canonical(self):
        return {p:{k:v.hex() for k,v in n['props'].items()} for p,n in self.nodes.items()}

def diff_trees(a,b):
    ca,cb=a.canonical(),b.canonical(); out=[]
    for p in sorted(set(ca)|set(cb)):
        if p not in ca:
            out.append({'path':p,'change':'node_added','properties':sorted(cb[p])})
        elif p not in cb:
            out.append({'path':p,'change':'node_removed','properties':sorted(ca[p])})
        else:
            props=[]
            for k in sorted(set(ca[p])|set(cb[p])):
                if ca[p].get(k) != cb[p].get(k):
                    props.append(k)
            if props:
                out.append({'path':p,'change':'properties_changed','properties':props})
    return out
