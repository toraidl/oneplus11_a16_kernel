#!/usr/bin/env python3
import gzip,hashlib,struct,json
from pathlib import Path
OUT=Path('/home/bruce/kernel_build/fx3_device_analysis/spmi-apid31-spurious-audit-20261129')
IMG=Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/packages/arm-b-patched/usb-phy-core-arm-b-patched.img')
def sha(b):return hashlib.sha256(b).hexdigest()
def unpack(path):
 b=path.read_bytes();assert b[:8]==b'ANDROID!'
 ks,ka,rs,ra,ss,sa,ta,pg,ver=struct.unpack_from('<9I',b,8);ds,=struct.unpack_from('<I',b,1648)
 al=lambda n:(n+pg-1)//pg*pg
 ko=pg;ro=ko+al(ks);do=ro+al(rs)
 cmd=b[64:576].split(b'\0',1)[0]+b[608:1632].split(b'\0',1)[0]
 return b,b[ko:ko+ks],b[ro:ro+rs],b[do:do+ds],cmd,{'kernel_size':ks,'ramdisk_size':rs,'dtb_size':ds}
def parse_newc(raw):
 entries={};off=0
 while off+110<=len(raw):
  h=raw[off:off+110]
  if h[:6]!=b'070701':raise ValueError(('bad magic',off))
  vals=[int(h[6+i*8:14+i*8],16) for i in range(13)]
  size,nsize=vals[6],vals[11];no=off+110;name=raw[no:no+nsize-1].decode();po=(no+nsize+3)&~3;end=po+size
  entries[name]=raw[po:end];off=(end+3)&~3
  if name=='TRAILER!!!':return entries
 raise ValueError('no trailer')
b,k,r,d,cmd,sizes=unpack(IMG)
cpio=parse_newc(gzip.decompress(r))
for name in ['rkernel','rinitrd','init','modules.dep']:
 data=cpio[name];(OUT/'raw-evidence'/('armb-'+name)).write_bytes(data)
print(json.dumps({
 'image_sha256':sha(b),'outer_kernel_sha256':sha(k),'outer_cmdline':cmd.decode('utf8','replace'),
 'cpio_rkernel_sha256':sha(cpio['rkernel']),'cpio_rkernel_size':len(cpio['rkernel']),
 'cpio_rinitrd_sha256':sha(cpio['rinitrd']),'cpio_rinitrd_size':len(cpio['rinitrd']),
 'init_sha256':sha(cpio['init']),'dtb_sha256':sha(d),'sizes':sizes,
 'rkernel_linux_version_offset':cpio['rkernel'].find(b'Linux version'),
 'rkernel_uts_offset':cpio['rkernel'].find(b'4.19.325-perf+'),
},indent=2))
rk=cpio['rkernel']
for needle in [b'4.19.325-perf+',b'#155',b'Linux version']:
 print('scan',needle,'offset',hex(rk.find(needle)) if rk.find(needle)>=0 else None)
ri=cpio['rinitrd']
print('rinitrd head',ri[:16].hex())
try:
 rr=parse_newc(gzip.decompress(ri))
 print('rinitrd newc entries',len(rr),sorted(rr)[:120])
 for n in sorted(rr):
  if n in ('init','init.rc') or 'ffs' in n or 'usb' in n or n.endswith('.rc'):
   print('entry',n,'size',len(rr[n]),'sha',sha(rr[n]))
   if len(rr[n])<20000:
    txt=rr[n].decode('utf8','replace')
    print('---',n,'---');print(txt[:12000])
except Exception as e:print('rinitrd parse error',repr(e))
