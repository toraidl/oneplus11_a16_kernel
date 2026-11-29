#!/usr/bin/env python3
import sys,time
import usb.core,usb.util
out=sys.argv[1] if len(sys.argv)>1 else 'pyusb-cap.bin'
total=int(sys.argv[2]) if len(sys.argv)>2 else 26000
dev=None
for _ in range(30):
    dev=usb.core.find(idVendor=0x22d9,idProduct=0x2767)
    if dev: break
    time.sleep(1)
if not dev:
    print('nodev');sys.exit(2)
try:
    dev.set_configuration()
except Exception: pass
cfg=dev.get_active_configuration()
intf=cfg[(0,0)]
ep=None
for e in intf:
    if usb.util.endpoint_direction(e.bEndpointAddress)==usb.util.ENDPOINT_IN:
        ep=e;break
print('ep',hex(ep.bEndpointAddress) if ep else None)
n=0
with open(out,'wb') as f:
    deadline=time.time()+25
    while n<total and time.time()<deadline:
        try:
            d=dev.read(ep.bEndpointAddress,65536,timeout=2000)
            if d:
                f.write(bytes(d));n+=len(d)
        except usb.core.USBTimeoutError:
            continue
        except usb.core.USBError as e:
            print('usb-err',e);time.sleep(0.5)
print('read bytes',n)
