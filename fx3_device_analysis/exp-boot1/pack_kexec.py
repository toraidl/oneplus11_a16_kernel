#!/usr/bin/env python3
# pack kexec test initramfs: /init + /fx3dtb.ko + /rkernel + /rinitrd + dev nodes
from pathlib import Path
import gzip,stat,hashlib,sys
E=Path('/home/bruce/kernel_build/fx3_device_analysis/exp-boot1')
A=Path('/home/bruce/kernel_build/fx3_device_analysis')
init=(E/(sys.argv[1] if len(sys.argv)>1 else 'init_kexec')).read_bytes()
ko=(A/'fx3dtb/fx3dtb.ko').read_bytes()
rk=(A/'boot-unpack/kernel').read_bytes()
ri=(E/'out/reader-initramfs.cpio.gz').read_bytes()
def p4(b):return b+b'\0'*((4-len(b)%4)%4)
es=[]
def a(n,m,d=b'',x=0,y=0):es.append((n,m,d,x,y))
a('dev',stat.S_IFDIR|0o755);a('proc',stat.S_IFDIR|0o755);a('sys',stat.S_IFDIR|0o755)
a('init',stat.S_IFREG|0o755,init)
a('fx3dtb.ko',stat.S_IFREG|0o644,ko)
a('rkernel',stat.S_IFREG|0o644,rk)
a('rinitrd',stat.S_IFREG|0o644,ri)
a('dev/console',stat.S_IFCHR|0o600,b'',5,1);a('dev/kmsg',stat.S_IFCHR|0o600,b'',1,11);a('dev/null',stat.S_IFCHR|0o666,b'',1,3)
r=[];i=1
for n,m,d,x,y in es:
 h=('070701'+''.join(f'{z:08x}' for z in [i,m,0,0,1,0,len(d),0,0,x,y,len(n)+1,0])).encode();r += [p4(h+n.encode()+b'\0'),p4(d)];i+=1
n='TRAILER!!!';h=('070701'+''.join(f'{z:08x}' for z in [0,0,0,0,1,0,0,0,0,0,0,len(n)+1,0])).encode();r.append(p4(h+n.encode()+b'\0'))
c=E/'out/initramfs-kexec.cpio';c.write_bytes(b''.join(r))
# NOTE: kexec test initramfs is loaded by fastboot-booted 5.15 kernel - kernel needs gz support; keep gz
g=E/'out/initramfs-kexec.cpio.gz';g.write_bytes(gzip.compress(c.read_bytes(),9))
print(g,g.stat().st_size,hashlib.sha256(g.read_bytes()).hexdigest()[:16])
