#!/usr/bin/env python3
"""Create a test-only newc initramfs with a fake, unmounted proc/partitions."""
import argparse, gzip, hashlib, json
from pathlib import Path

def align4(n): return (n + 3) & ~3

def entry(name, mode, data=b"", ino=1, nlink=1, rmaj=0, rmin=0):
    nb=name.encode()+b"\0"
    fields=[ino,mode,0,0,nlink,0,len(data),0,0,rmaj,rmin,len(nb),0]
    out=bytearray(b"070701"+b"".join(f"{x & 0xffffffff:08x}".encode() for x in fields))
    out.extend(nb); out.extend(b"\0"*(align4(len(out))-len(out)))
    out.extend(data); out.extend(b"\0"*(align4(len(out))-len(out)))
    return bytes(out)

def main():
    ap=argparse.ArgumentParser()
    for n in ("bootstrap","wrapper","stock","output"):
        ap.add_argument("--"+n, required=True, type=Path)
    ap.add_argument("--partitions",required=True)
    a=ap.parse_args()
    files=[
      ("init",0o100755,a.bootstrap.read_bytes(),1,0,0),
      ("init.wrapper",0o100755,a.wrapper.read_bytes(),1,0,0),
      ("init.stock",0o100755,a.stock.read_bytes(),1,0,0),
      ("dev",0o040755,b"",2,0,0),
      ("dev/null",0o020666,b"",1,3,0),
      ("dev/console",0o020600,b"",5,1,0),
      ("dev/kmsg",0o020600,b"",1,11,0),
      ("dev/ttyAMA0",0o020600,b"",204,64,0),
      ("proc",0o040755,b"",2,0,0),
      ("proc/partitions",0o100444,a.partitions.encode(),1,0,0),
      ("h2",0o040755,b"",2,0,0),
    ]
    out=bytearray()
    for i,(name,mode,data,rmaj,rmin,_x) in enumerate(files,1):
        out.extend(entry(name,mode,data,ino=i,nlink=2 if mode&0o170000==0o040000 else 1,rmaj=rmaj,rmin=rmin))
    out.extend(entry("TRAILER!!!",0,b"",ino=len(files)+1))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    packed=gzip.compress(bytes(out),compresslevel=9,mtime=0)
    a.output.write_bytes(packed)
    meta={"output":str(a.output),"gzip_bytes":len(packed),"cpio_bytes":len(out),
      "bootstrap_sha256":hashlib.sha256(a.bootstrap.read_bytes()).hexdigest(),
      "wrapper_sha256":hashlib.sha256(a.wrapper.read_bytes()).hexdigest(),
      "stock_sha256":hashlib.sha256(a.stock.read_bytes()).hexdigest(),
      "fake_proc_partitions":a.partitions,"proc_mount_performed":False,
      "virtio_blk_device_node_precreated":False,"wrapper_mknod_expected":True}
    Path(str(a.output)+".json").write_text(json.dumps(meta,indent=2)+"\n")
    print(json.dumps(meta,indent=2))
if __name__=="__main__": main()
