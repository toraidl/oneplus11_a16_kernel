#!/usr/bin/env python3
# Read-only BTF layout comparator for selected kernel ABI structs.
import sys, struct, json
from elftools.elf.elffile import ELFFile

KIND={1:'INT',2:'PTR',3:'ARRAY',4:'STRUCT',5:'UNION',6:'ENUM',7:'FWD',8:'TYPEDEF',9:'VOLATILE',10:'CONST',11:'RESTRICT',12:'FUNC',13:'FUNC_PROTO',14:'VAR',15:'DATASEC',16:'FLOAT',17:'DECL_TAG',18:'TYPE_TAG',19:'ENUM64'}
MODS={9,10,11,17,18}

def load_btf(path):
    with open(path,'rb') as f:
        elf=ELFFile(f)
        sec=elf.get_section_by_name('.BTF')
        if sec is None: raise ValueError('no .BTF')
        data=sec.data()
    magic,ver,flags,hlen,toff,tlen,soff,slen=struct.unpack_from('<HBBIIIII',data,0)
    if magic != 0xeb9f: raise ValueError('bad btf magic')
    types=[None]
    pos=hlen+toff; end=pos+tlen
    strbase=hlen+soff; strend=strbase+slen
    def cstr(o):
        z=data.index(b'\0',strbase+o,strend)
        return data[strbase+o:z].decode('utf-8','replace')
    raw=[]
    while pos<end:
        name_off,info,sztype=struct.unpack_from('<III',data,pos); pos+=12
        vlen=info&0xffff; kind=(info>>24)&0x1f; kflag=(info>>31)&1
        t={'name':cstr(name_off),'kind':KIND.get(kind,str(kind)),'kindno':kind,'vlen':vlen,'size_or_type':sztype,'name_off':name_off,'raw_off':pos-12}
        if kind in (4,5):
            mem=[]
            for _ in range(vlen):
                mo,mt,moff=struct.unpack_from('<III',data,pos); pos+=12
                mem.append({'name':cstr(mo),'type':mt,'bitoff':moff if not kflag else (moff&0xffffff),'bitfield_bits':(moff>>24) if kflag else 0})
            t['members']=mem; t['size']=sztype
        elif kind==6:
            pos += 8*vlen; t['size']=sztype
        elif kind==19:
            pos += 12*vlen; t['size']=sztype
        elif kind==1:
            pos += 4; t['size']=sztype
        elif kind==3:
            pos += 12
        elif kind==13:
            pos += 8*vlen
        elif kind==14:
            pos += 4
        elif kind==15:
            pos += 12*vlen
        elif kind==17:
            pos += 4
        raw.append(t); types.append(t)
    return types

def resolve(types, idx):
    t=types[idx]
    while t and t['kindno'] in MODS or (t and t['kindno']==8):
        if t['kindno'] in MODS or t['kindno']==8:
            n=t['size_or_type']
            if not n or n>=len(types): break
            t=types[n]
        else: break
    return t

def type_name(types,idx,depth=0):
    if not idx or idx>=len(types) or depth>8: return '?'
    t=types[idx]
    if t['kindno'] in MODS or t['kindno']==8:
        return type_name(types,t['size_or_type'],depth+1)
    if t['kindno']==2:
        return type_name(types,t['size_or_type'],depth+1)+' *'
    if t['name']: return t['name']
    return t['kind'].lower()

def struct_layout(types,name):
    target=None
    for t in types:
        if t and t['kindno']==4 and t['name']==name:
            target=t; break
    if not target: return None
    out=[]
    for m in target.get('members',[]):
        rt=resolve(types,m['type'])
        out.append({'name':m['name'],'offset':m['bitoff']//8,'bit_offset':m['bitoff'],'type_id':m['type'],'type':type_name(types,m['type']),'resolved_kind':rt['kind'] if rt else '?','size':rt.get('size') if rt else None,'bitfield_bits':m['bitfield_bits']})
    return {'name':name,'size':target['size'],'members':out}

def compare(files,names):
    loaded={label:load_btf(path) for label,path in files.items()}
    res={}
    for name in names:
        layouts={label:struct_layout(types,name) for label,types in loaded.items()}
        present={k:v is not None for k,v in layouts.items()}
        membermaps={k:{m['name']:m for m in v['members']} if v else {} for k,v in layouts.items()}
        allmembers=[]
        for mm in membermaps.values():
            for n in mm:
                if n not in allmembers: allmembers.append(n)
        diffs=[]
        labels=list(files)
        base=labels[0]
        for n in allmembers:
            vals={k:membermaps[k].get(n) for k in labels}
            b=vals[base]
            sig=lambda x: None if x is None else (x['offset'],x['size'],x['type'],x['resolved_kind'],x['bitfield_bits'])
            if any(sig(vals[k])!=sig(b) for k in labels[1:]):
                diffs.append({'member':n,'values':{k:vals[k] for k in labels}})
        sizediffs={k:(v['size'] if v else None) for k,v in layouts.items()}
        res[name]={'present':present,'sizes':sizediffs,'member_count':{k:(len(v['members']) if v else 0) for k,v in layouts.items()},'layouts':layouts,'diffs_vs_first':diffs,'size_equal':len(set(sizediffs.values()))==1,'member_count_equal':len(set(res and [] or []))==0 and len(set((len(v['members']) if v else 0) for v in layouts.values()))==1}
    return res

if __name__=='__main__':
    names=sys.argv[4].split(',')
    res=compare({'core_vmlinux':sys.argv[1],'arm_smmu':sys.argv[2],'qcom_iommu_util':sys.argv[3]},names)
    print(json.dumps(res,indent=2,sort_keys=True))
