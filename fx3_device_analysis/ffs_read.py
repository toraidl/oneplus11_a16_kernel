#!/usr/bin/env python3
# ffs_read.py - read functionfs vendor-bulk stream from gadget as unprivileged user via usbfs.
import os,sys,struct,fcntl,glob,ctypes,time
USBDEVFS_CLAIMINTERFACE=0x8004550f
USBDEVFS_BULK=0xc0185502
def find_dev():
    for f in glob.glob('/sys/bus/usb/devices/*/idVendor'):
        d=os.path.dirname(f)
        try:
            if open(f).read().strip()=='22d9' and open(d+'/idProduct').read().strip()=='2767':
                bus=open(d+'/busnum').read().strip().zfill(3)
                dev=open(d+'/devnum').read().strip().zfill(3)
                return f'/dev/bus/usb/{bus}/{dev}'
        except Exception:
            pass
    return None
def bulk_in(fd,ep,size,timeout=4000):
    buf=ctypes.create_string_buffer(size)
    pkt=struct.pack('IIIIQ',ep,size,timeout,0,ctypes.addressof(buf))
    r=fcntl.ioctl(fd,USBDEVFS_BULK,pkt)
    if not isinstance(r,int) or r<0:
        return b''
    return bytes(buf.raw[:r])
def main():
    out=sys.argv[1] if len(sys.argv)>1 else 'ffs-cap.bin'
    total=int(sys.argv[2]) if len(sys.argv)>2 else 4*1024*1024+16
    path=None
    for attempt in range(10):
        path=find_dev()
        if path: break
        time.sleep(1)
    if not path:
        print('nodev');sys.exit(2)
    fd=os.open(path,os.O_RDWR)
    try:
        fcntl.ioctl(fd,USBDEVFS_CLAIMINTERFACE,struct.pack('I',0))
    except Exception as e:
        print('claimfail',e);sys.exit(3)
    n=0
    deadline=time.time()+90
    empties=0
    with open(out,'wb') as f:
        while n<total and time.time()<deadline:
            try:
                d=bulk_in(fd,0x81,65536)
            except OSError as e:
                print('xfererr',e)
                time.sleep(1);continue
            if not d:
                empties+=1
                if empties>80: print('giveup at',n);break
                continue
            empties=0
            f.write(d);n+=len(d)
    print('read bytes',n)
main()
