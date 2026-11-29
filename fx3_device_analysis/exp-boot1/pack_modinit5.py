from pathlib import Path
import gzip,stat,hashlib
E=Path('/home/bruce/kernel_build/fx3_device_analysis/exp-boot1');K=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto');st=K/'staging/initramfs_staging/lib/modules/5.15.197-g8b939bbf6d30-dirty'
ns=[]
for x in (K/'dist/modules.load').read_text().splitlines():
 if x.strip() and x.strip() not in ns:ns.append(x.strip())
am={p.name:p for p in st.rglob('*.ko')};fs={n:am[n] for n in ns};fs['fx3_memmarker.ko']=Path('/home/bruce/kernel_build/fx3_device_analysis/fx3_memmarker/fx3_memmarker.ko');ns=['fx3_memmarker.ko']+ns
def p4(b):return b+b'\0'*((4-len(b)%4)%4)
es=[]
def a(n,m,d=b'',x=0,y=0):es.append((n,m,d,x,y))
a('dev',stat.S_IFDIR|0o755);a('proc',stat.S_IFDIR|0o755);a('modules',stat.S_IFDIR|0o755);a('init',stat.S_IFREG|0o755,(E/'init_resv').read_bytes());a('modules.load',stat.S_IFREG|0o644,('\n'.join(ns)+'\n').encode())
for n in ns:a('modules/'+n,stat.S_IFREG|0o644,fs[n].read_bytes())
a('dev/console',stat.S_IFCHR|0o600,b'',5,1);a('dev/kmsg',stat.S_IFCHR|0o600,b'',1,11);a('dev/null',stat.S_IFCHR|0o666,b'',1,3)
r=[];i=1
for n,m,d,x,y in es:
 h=('070701'+''.join(f'{z:08x}' for z in [i,m,0,0,1,0,len(d),0,0,x,y,len(n)+1,0])).encode();r+= [p4(h+n.encode()+b'\0'),p4(d)];i+=1
n='TRAILER!!!';h=('070701'+''.join(f'{z:08x}' for z in [0,0,0,0,1,0,0,0,0,0,0,len(n)+1,0])).encode();r.append(p4(h+n.encode()+b'\0'))
c=E/'out/initramfs-modinit5.cpio';c.write_bytes(b''.join(r));g=E/'out/initramfs-modinit5.cpio.gz';g.write_bytes(gzip.compress(c.read_bytes(),9));print(g.stat().st_size,hashlib.sha256(g.read_bytes()).hexdigest())
