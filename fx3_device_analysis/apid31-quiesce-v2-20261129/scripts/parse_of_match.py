#!/usr/bin/env python3
import sys, struct, json, subprocess, re
from pathlib import Path

def sections(path):
    out=subprocess.check_output(['readelf','-SW',path], text=True)
    secs={}
    for line in out.splitlines():
        m=re.match(r'\s*\[\s*(\d+)\]\s+(\S+)\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)', line)
        if m:
            idx,name,typ,addr,off,size=m.groups()
            secs[int(idx)]={'name':name,'type':typ,'addr':int(addr,16),'off':int(off,16),'size':int(size,16)}
    return secs

def symbols(path):
    out=subprocess.check_output(['readelf','-sW',path], text=True)
    syms=[]
    for line in out.splitlines():
        m=re.match(r'\s*(\d+):\s+([0-9a-f]+)\s+(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)', line)
        if m:
            num,val,size,typ,bind,vis,ndx,name=m.groups()
            if ndx.isdigit():
                syms.append({'num':int(num),'value':int(val,16),'size':int(size),'type':typ,'bind':bind,'vis':vis,'ndx':int(ndx),'name':name})
    return syms

def parse(path):
    p=Path(path); data=p.read_bytes(); secs=sections(path); syms=symbols(path)
    mt=next((s for s in syms if s['name']=='match_table' and s['type']=='OBJECT'), None)
    if not mt: raise SystemExit('match_table not found')
    sec=secs[mt['ndx']]
    base=sec['off']+mt['value']
    entries=[]
    for i in range(mt['size']//200):
        off=base+i*200
        raw=data[off:off+200]
        name=raw[0:32].split(b'\0',1)[0].decode('ascii','replace')
        typ=raw[32:64].split(b'\0',1)[0].decode('ascii','replace')
        compat=raw[64:192].split(b'\0',1)[0].decode('ascii','replace')
        ptr=struct.unpack('<Q', raw[192:200])[0]
        entries.append({'index':i,'name':name,'type':typ,'compatible':compat,'data_ptr_unrelocated':ptr,'raw_hex':raw.hex()})
    return {'file':path,'section':sec['name'],'symbol_value':hex(mt['value']),'file_offset':hex(base),'size':mt['size'],'entries':entries}

for path in sys.argv[1:]:
    print(json.dumps(parse(path), indent=2))
