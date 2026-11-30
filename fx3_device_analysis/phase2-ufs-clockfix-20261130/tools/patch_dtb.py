#!/usr/bin/env python3
"""Patch UFS clock IDs in the custom DTB to the 5.15 gcc-sm8250 bindings."""
import struct, sys, json, hashlib
from pathlib import Path

FDT_MAGIC=0xD00DFEED
BEGIN=1; END=2; PROP=3; NOP=4; ENDT=5

def parse(blob):
    magic,total,offst,offstr,offrsv,ver,compat,bootcpuid,szstr,szstruct=struct.unpack_from('>10I',blob,0)
    assert magic==FDT_MAGIC
    nodes={}; order=[]; stack=[]; pos=offst; end=offst+szstruct
    while pos<end:
        tok=struct.unpack_from('>I',blob,pos)[0]; pos+=4
        if tok==BEGIN:
            z=blob.index(b'\0',pos); name=blob[pos:z].decode();
            pos=(z+4)&~3
            if not stack: path='/' if name=='' else '/'+name
            else: path=(stack[-1].rstrip('/')+'/'+name) if stack[-1]!='/' else '/'+name
            stack.append(path); nodes[path]={'props':{},'order':[]}; order.append(path)
        elif tok==END: stack.pop()
        elif tok==PROP:
            ln,noff=struct.unpack_from('>II',blob,pos); pos+=8
            e=blob.index(b'\0',offstr+noff); pname=blob[offstr+noff:e].decode()
            data_off=pos; val=blob[pos:pos+ln]
            nodes[stack[-1]]['props'][pname]=(data_off,ln,val)
            nodes[stack[-1]]['order'].append(pname)
            pos=(pos+ln+3)&~3
        elif tok==NOP: pass
        elif tok in (ENDT,9): break
        else: raise ValueError(f'bad token {tok} at {pos-4:x}')
    return nodes, order

def u32s(data): return list(struct.unpack('>'+'I'*(len(data)//4),data))
def pack32(xs): return struct.pack('>'+'I'*len(xs),*xs)

def main(src,dst):
    blob=bytearray(Path(src).read_bytes())
    nodes,_=parse(blob)
    host='/soc/ufshc@1d84000'; phy='/soc/ufsphy_mem@1d87000'
    host_new=[0x16,0xa2,0x16,0x06,0x16,0xa1,0x16,0xab,0x16,0xa4,0x15,0x00,0x16,0xaa,0x16,0xa8,0x16,0xa9]
    phy_new=[0x15,0x00,0x16,0xa6]
    changes=[]
    for path,new in ((host,host_new),(phy,phy_new)):
        off,ln,old=nodes[path]['props']['clocks']
        ow=u32s(old)
        assert len(ow)==len(new),(path,len(ow),len(new))
        assert ln==len(old)
        blob[off:off+ln]=pack32(new)
        changes.append({'path':path,'prop':'clocks','old':[hex(x) for x in ow],'new':[hex(x) for x in new]})
    Path(dst).write_bytes(blob)
    print(json.dumps({'src':src,'dst':dst,'changes':changes,'sha256':hashlib.sha256(blob).hexdigest()},indent=2))

if __name__=='__main__':
    main(sys.argv[1],sys.argv[2])
