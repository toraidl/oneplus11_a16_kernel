#!/usr/bin/env python3
# scsi_read.py - read USB mass-storage gadget data as unprivileged user via raw usbfs BOT protocol.
# Detaches usb-storage kernel driver (USBDEVFS_DISCONNECT needs only write perm on usbfs node).
import os,sys,struct,fcntl,glob,re

USBDEVFS_DISCONNECT=0x5516
USBDEVFS_CLAIMINTERFACE=0x8004550f
USBDEVFS_BULK=0xc0185502  # struct: ep(u32) len(u32) timeout(u32) data(ptr)
USBDEVFS_CONTROL=0x5500

def find_dev():
    for f in glob.glob('/sys/bus/usb/devices/*/idVendor'):
        d=os.path.dirname(f)
        try:
            if open(f).read().strip()=='22d9' and open(d+'/idProduct').read().strip()=='2767':
                bus=open(d+'/busnum').read().strip().zfill(3)
                dev=open(d+'/devnum').read().strip().zfill(3)
                return f'/dev/bus/usb/{bus}/{dev}',d
        except: pass
    return None,None

def get_endpoints(sysd):
    # parse bEndpointAddress in sysfs interface dir
    eps=[]
    iface=glob.glob(sysd+'/*:1.0')+glob.glob(sysd+'/*:*.*')
    for idir in iface:
        for ep in glob.glob(idir+'/ep_*'):
            try:
                ad=open(ep+'/bEndpointAddress').read().strip()
                ty=open(ep+'/type').read().strip()
                if ty=='Bulk': eps.append(int(ad,16))
            except: pass
    if eps: return sorted(eps)
    return [0x81,0x01]

def bulk(fd,ep,data_or_len,timeout=3000):
    if isinstance(data_or_len,int):
        buf=bytearray(data_or_len)
        pkt=struct.pack('III',ep,data_or_len,timeout)+struct.pack('Q',fcntl.array if False else 0)
    # use ioctl with packed struct: ep,len,timeout,data-ptr
    import ctypes
    if isinstance(data_or_len,int):
        buf=ctypes.create_string_buffer(data_or_len)
        pkt=struct.pack('IIIIQ',ep,data_or_len,timeout,0,ctypes.addressof(buf))[:24]
        # struct usbdevfs_bulktransfer: ep u32, len u32, timeout u32, data void* (8 bytes aligned)
        pkt=struct.pack('III',ep,data_or_len,timeout)+struct.pack('Q',ctypes.addressof(buf))
        r=fcntl.ioctl(fd,USBDEVFS_BULK,pkt,True)
        return bytes(buf.raw[:r]) if r>=0 else b''
    else:
        data=bytes(data_or_len)
        buf=ctypes.create_string_buffer(data,len(data))
        pkt=struct.pack('III',ep,len(data),timeout)+struct.pack('Q',ctypes.addressof(buf))
        r=fcntl.ioctl(fd,USBDEVFS_BULK,pkt,True)
        return r

def cbw(fd,ep_out,ep_in,lba,nblk,outf):
    # READ(10): opcode 0x28
    blklen=nblk*512
    cb=bytearray(31)
    struct.pack_into('<I',cb,0,0x43425355)  # dCBWSignature 'USBC'
    struct.pack_into('<I',cb,4,0x12345678)  # tag
    struct.pack_into('<I',cb,8,blklen)      # data transfer length
    cb[12]=0x80  # flags: data-in
    cb[14]=10    # cmd len
    cb[15]=0x28  # READ(10)
    struct.pack_into('>I',cb,17,lba)
    struct.pack_into('>H',cb,22,nblk)
    r=bulk(fd,ep_out,bytes(cb))
    if r is None or (isinstance(r,int) and r<0): return False
    data=bulk(fd,ep_in,blklen)
    if isinstance(data,bytes) and data:
        outf.write(data)
    # CSW
    csw=bulk(fd,ep_in,13)
    return len(data)==blklen

def main():
    path,sysd=find_dev()
    if not path:
        print('nodev');sys.exit(2)
    eps=get_endpoints(sysd)
    ep_in=[e for e in eps if e&0x80];ep_out=[e for e in eps if not e&0x80]
    if not ep_in or not ep_out:
        ep_in=[0x81];ep_out=[0x01]
    ep_in=ep_in[0];ep_out=ep_out[0]
    fd=os.open(path,os.O_RDWR)
    try:
        fcntl.ioctl(fd,USBDEVFS_DISCONNECT,struct.pack('I',0))
    except Exception as e:
        pass
    try:
        fcntl.ioctl(fd,USBDEVFS_CLAIMINTERFACE,struct.pack('I',0))
    except Exception as e:
        print('claim fail',e);sys.exit(3)
    nblocks=int(sys.argv[1]) if len(sys.argv)>1 else 17000
    outf=open(sys.argv[2] if len(sys.argv)>2 else 'out-cap.bin','wb')
    done=0;lba=0
    while lba<nblocks:
        chunk=min(64,nblocks-lba)  # 32KB per transaction
        ok=cbw(fd,ep_out,ep_in,lba,chunk,outf)
        if not ok:
            print('xfer fail at lba',lba);break
        lba+=chunk;done+=chunk*512
    outf.close()
    print('read bytes',done)

main()
