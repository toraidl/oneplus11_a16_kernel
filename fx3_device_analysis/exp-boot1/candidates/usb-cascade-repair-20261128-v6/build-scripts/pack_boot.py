#!/usr/bin/env python3
# Minimal Android boot image v2 packer replicating stock PEDM00 header fields.
# Layout verified against stock images/boot.img (unpack.log):
#   kernel_addr 0x8000, ramdisk_addr 0x01000000, tags 0x100, page 4096,
#   dtb_addr 0x1f00000, os 12.0.0, patch 2026-07, header_version 2.
import sys, struct, hashlib
from pathlib import Path

def os_version(a=12,b=0,c=0,y=2026,m=7):
    return (a<<25)|(b<<18)|(c<<11)|((y-2000)<<4)|m

def main():
    out,kernel,ramdisk,dtb,cmdline,outp=sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]),Path(sys.argv[4]),sys.argv[5],None
    page=4096
    k=kernel.read_bytes(); r=ramdisk.read_bytes(); d=dtb.read_bytes()
    osv=os_version()
    hdr=bytearray(1660)
    hdr[0:8]=b'ANDROID!'
    struct.pack_into('<IIII',hdr,8,len(k),0x8000,len(r),0x01000000)
    struct.pack_into('<IIII',hdr,24,0,0,0x100,page)
    struct.pack_into('<I',hdr,40,2)           # header_version
    struct.pack_into('<I',hdr,44,osv)         # os_version incl. patch level
    cb=cmdline.encode("ascii")
    # Boot header v2 has a 512-byte cmdline at 64 and a separate 1024-byte
    # extra_cmdline at 608. Offset 576..607 is the boot ID/reserved area.
    # Treat the two fields as one logical command line without crossing that
    # gap, and leave a terminating NUL in the combined 1536-byte capacity.
    if b"\0" in cb:
        raise SystemExit("cmdline must not contain NUL")
    if len(cb) > 1535:
        raise SystemExit(f"cmdline too long for boot header v2: {len(cb)} > 1535")
    first=cb[:512]
    extra=cb[512:]
    hdr[64:64+len(first)]=first
    hdr[608:608+len(extra)]=extra
    struct.pack_into('<I',hdr,1632,0)      # recovery_dtbo_size
    struct.pack_into('<Q',hdr,1636,0)      # recovery_dtbo_offset
    struct.pack_into('<I',hdr,1644,1660)   # header_size
    struct.pack_into('<I',hdr,1648,len(d)) # dtb_size
    struct.pack_into('<Q',hdr,1652,0x1f00000) # dtb_addr
    def pad(b): return b+b'\0'*((page-len(b)%page)%page)
    img=pad(bytes(hdr))+pad(k)+pad(r)+pad(d)
    Path(out).write_bytes(img)
    print(out,len(img),hashlib.sha256(img).hexdigest())

if __name__=='__main__':
    main()
