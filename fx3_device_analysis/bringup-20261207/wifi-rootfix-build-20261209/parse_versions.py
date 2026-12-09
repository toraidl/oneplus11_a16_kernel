#!/usr/bin/env python3
"""Parse __versions (imports) from a .ko: entries of {u64 crc; char name[56]}."""
import struct, subprocess, re, sys, json

def get_versions(path):
    data=open(path,'rb').read()
    out=subprocess.run(["readelf","-S","-W",path],capture_output=True,text=True).stdout
    secs={}
    for line in out.splitlines():
        m=re.match(r"\s*\[\s*\d+\]\s+(\S+)\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)",line)
        if m: secs[m.group(1)]=(int(m.group(4),16),int(m.group(5),16))
    if "__versions" not in secs: return {}
    off,size=secs["__versions"]
    res={}
    for i in range(size//64):
        crc,=struct.unpack_from("<Q",data,off+i*64)
        name=data[off+i*64+8:off+i*64+64].split(b"\x00")[0].decode()
        if name: res[name]=crc
    return res

def load_symvers(path):
    d={}
    for line in open(path):
        p=line.split("\t")
        if len(p)>=3:
            try: d[p[1]]=(int(p[0],16),p[2],p[3] if len(p)>3 else "")
            except: pass
    return d

if __name__=="__main__":
    shipments=get_versions(sys.argv[1])
    kern=load_symvers("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/Module.symvers")
    dist=load_symvers("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/Module.symvers")
    plat=load_symvers(sys.argv[2]) if len(sys.argv)>2 else {}
    print(f"imports={len(shipments)}")
    providers={}
    mismatch=[]; missing=[]
    for sym,crc in shipments.items():
        src=None
        for label,db in [("platform",plat),("kernel",kern),("dist",dist)]:
            if sym in db:
                src=(label,db[sym]); break
        if not src:
            missing.append((sym,crc)); continue
        providers.setdefault(src[0]+":"+src[1][1],[]).append(sym)
        if src[1][0]!=crc: mismatch.append((sym,hex(crc),src[0],hex(src[1][0])))
    for k,v in sorted(providers.items()): print(k,len(v))
    print("MISMATCH",mismatch)
    print("MISSING",missing[:50], "count",len(missing))
    json.dump({"imports":{k:v for k,v in shipments.items()},"providers":{k:len(v) for k,v in providers.items()}},open(sys.argv[3],"w"),indent=1) if len(sys.argv)>3 else None
