#!/usr/bin/env python3
# pack reader initramfs: init_reader as /init + dev nodes + /ps mount point
from pathlib import Path
import gzip,stat,hashlib
E=Path('/home/bruce/kernel_build/fx3_device_analysis/exp-boot1')
init=(E/'init_reader').read_bytes()
ko=Path('/home/bruce/kernel_build/fx3_device_analysis/stockmod/fx3pmem.ko').read_bytes()
def p4(b):return b+b'\0'*((4-len(b)%4)%4)
es=[]
def a(n,m,d=b'',x=0,y=0):es.append((n,m,d,x,y))
a('dev',stat.S_IFDIR|0o755);a('proc',stat.S_IFDIR|0o755);a('sys',stat.S_IFDIR|0o755);a('ps',stat.S_IFDIR|0o755)
a('init',stat.S_IFREG|0o755,init)
a('fx3pmem.ko',stat.S_IFREG|0o644,ko)
a('dev/sdf17',stat.S_IFBLK|0o600,b'',259,1)
a('dev/console',stat.S_IFCHR|0o600,b'',5,1);a('dev/kmsg',stat.S_IFCHR|0o600,b'',1,11);a('dev/null',stat.S_IFCHR|0o666,b'',1,3)
r=[];i=1
for n,m,d,x,y in es:
 h=('070701'+''.join(f'{z:08x}' for z in [i,m,0,0,1,0,len(d),0,0,x,y,len(n)+1,0])).encode();r += [p4(h+n.encode()+b'\0'),p4(d)];i+=1
n='TRAILER!!!';h=('070701'+''.join(f'{z:08x}' for z in [0,0,0,0,1,0,0,0,0,0,0,len(n)+1,0])).encode();r.append(p4(h+n.encode()+b'\0'))
c=E/'out/reader-initramfs.cpio';c.write_bytes(b''.join(r))
g=E/'out/reader-initramfs.cpio.gz';g.write_bytes(gzip.compress(c.read_bytes(),9))
print(g,g.stat().st_size,hashlib.sha256(g.read_bytes()).hexdigest()[:16])
