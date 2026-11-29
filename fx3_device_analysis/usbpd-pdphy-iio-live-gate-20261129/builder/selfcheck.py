#!/usr/bin/env python3
"""Exercise the exact freestanding gate's reject paths on host fixtures."""
import ctypes
import json
from pathlib import Path
import struct
import subprocess
import tempfile

TASK=Path(__file__).resolve().parents[1]

def main():
    mapping=json.loads((TASK.parent/"usbpd-pdphy-iio-map-20261129/source/usbpd-smb5-iio-map.json").read_text())
    ids=[c["channel_id"] for c in mapping["channels"]]
    names=b"".join(c["consumer_name"].encode()+b"\0" for c in mapping["channels"])
    def refs(ph):
        return b"".join(struct.pack(">II",ph,i) for i in ids)
    results=[]
    with tempfile.TemporaryDirectory(prefix="iio-gate-host-") as scratch:
        d=Path(scratch)
        source=d/"check.c"
        source.write_text((TASK/"source/iio_live_gate.h").read_text()+"\nint check(const unsigned char*r,long nr,const char*n,long nn,const unsigned char*p,long np,const unsigned char*c,long nc){return pdphy_validate_iio(r,nr,n,nn,p,np,c,nc);}\n")
        subprocess.run(["cc","-shared","-fPIC","-Wall","-Wextra","-Werror","-O2",str(source),"-o",str(d/"check.so")],check=True)
        gate=ctypes.CDLL(str(d/"check.so")).check
        gate.argtypes=[ctypes.c_char_p,ctypes.c_long]*4
        gate.restype=ctypes.c_int
        def check(label,r=refs(1963),n=names,p=struct.pack(">I",1963),c=struct.pack(">I",1),expected=0,nr=None):
            actual=gate(r,len(r) if nr is None else nr,n,len(n),p,len(p),c,len(c))
            results.append({"case":label,"actual":actual,"expected":expected,"pass":actual==expected})
            assert actual==expected,(label,actual,expected)
        check("valid merged mapping")
        check("provider handle is resolved live, not hardcoded",r=refs(12345),p=struct.pack(">I",12345))
        check("unmerged base handle disagrees with predicted overlay references",p=struct.pack(">I",1764),expected=3)
        check("short channel array",r=refs(1963)[:-1],expected=1)
        check("extra channel bytes",r=refs(1963)+b"\0",expected=1)
        check("missing property error",nr=-2,expected=1)
        check("wrong channel ID",r=refs(1963)[:-4]+struct.pack(">I",99),expected=3)
        check("wrong provider in middle",r=refs(1963)[:40]+struct.pack(">I",123)+refs(1963)[44:],expected=3)
        check("wrong provider cell count",c=struct.pack(">I",2),expected=2)
        check("provider phandle zero",p=struct.pack(">I",0),expected=2)
        check("reserved provider handle",p=struct.pack(">I",0xffffffff),expected=2)
        check("short provider property",p=b"\0\0\0",expected=1)
        check("missing final name terminator",n=names[:-1],expected=4)
        check("extra name",n=names+b"extra\0",expected=4)
        check("wrong channel name",n=names.replace(b"pd_active",b"xx_active",1),expected=4)
    (TASK/"host-selfcheck.json").write_text(json.dumps({"result":"PASS","cases":results},indent=2)+"\n")
    print(f"PASS: {len(results)} host fixtures of the exact C gate")

if __name__=="__main__":
    main()
