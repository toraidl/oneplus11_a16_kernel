#!/usr/bin/env python3
import gzip, hashlib, json, struct, subprocess, sys
from pathlib import Path
ROOT=Path('/home/bruce/kernel_build/fx3_device_analysis')
E4F=ROOT/'phase2-ufs-e4f-reserve5-20261130/candidate'
MOD=Path(__file__).with_name('arm_smmu-skip-scr0.ko')
OUT=Path(__file__).with_name('candidate'); OUT.mkdir(exist_ok=True)

def align4(n): return (n+3)&~3

def parse(b):
    rows=[]; off=0
    while True:
        if b[off:off+6]!=b'070701': raise SystemExit('bad newc')
        f=[int(b[off+6+i*8:off+14+i*8],16) for i in range(13)]
        ns,sz=f[11],f[6]; no=off+110; ne=no+ns
        name=b[no:ne-1].decode('utf-8','surrogateescape')
        ds=align4(ne); de=ds+sz
        rows.append((f,b[no:ne],b[ds:de]))
        off=align4(de)
        if name=='TRAILER!!!': break
    return rows

def pack(rows):
    out=bytearray()
    for f,name,data in rows:
        f=list(f); f[6]=len(data); f[11]=len(name)
        out+=b'070701'+b''.join(f'{x&0xffffffff:08x}'.encode() for x in f)+name
        out+=b'\0'*((4-(110+len(name))%4)%4)+data
        out+=b'\0'*((4-len(data)%4)%4)
    return bytes(out)

src=(E4F/'initramfs-stock-e4f.cpio').read_bytes()
rows=parse(src)
found=[r for r in rows if r[1]==b'lib/modules/5.15/arm_smmu.ko\0']
if len(found)!=1: raise SystemExit(f'arm_smmu entries {len(found)}')
old=found[0][2]; new=MOD.read_bytes()
out=bytearray()
for f,name,data in rows:
    if name==b'lib/modules/5.15/arm_smmu.ko\0': data=new
    f=list(f); f[6]=len(data); f[11]=len(name)
    out+=b'070701'+b''.join(f'{x&0xffffffff:08x}'.encode() for x in f)+name
    out+=b'\0'*((4-(110+len(name))%4)%4)+data
    out+=b'\0'*((4-len(data)%4)%4)
cpio=bytes(out)
# verify only the module entry differs
old_rows=parse(src); new_rows=parse(cpio)
if len(old_rows)!=len(new_rows): raise SystemExit('row count changed')
for i,(a,b) in enumerate(zip(old_rows,new_rows)):
    if a[1]==b'lib/modules/5.15/arm_smmu.ko\0':
        if b[2]!=new: raise SystemExit('module not replaced')
    elif a[2]!=b[2] or a[1]!=b[1]:
        raise SystemExit(f'non-module entry changed at {i} {a[1]}')
gz=gzip.compress(cpio,compresslevel=9,mtime=0)
(OUT/'initramfs-stock-e4f-r4.cpio').write_bytes(cpio)
(OUT/'initramfs-stock-e4f-r4.cpio.gz').write_bytes(gz)
cmdline=(ROOT/'phase2-ufs-e4-20261130/candidate/cmdline.txt').read_text().strip()
subprocess.run([sys.executable,str(ROOT/'phase2-ufs-e4f-reserve5-20261130/tools/pack_boot.py'),
                str(OUT/'phase2-ufs-e4f-r4.img'),str(ROOT/'phase2-ufs-e4-20261130/candidate/kernel.Image'),
                str(OUT/'initramfs-stock-e4f-r4.cpio.gz'),str(ROOT/'phase2-ufs-e4-20261130/candidate/dtb-v3e-clockfix.dtb'),cmdline],check=True)
sha=lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
prov={'old_arm_smmu_sha256':hashlib.sha256(old).hexdigest(),
 'new_arm_smmu_sha256':sha(MOD),'old_module_size':len(old),'new_module_size':len(new),
 'cpio_sha256':sha(OUT/'initramfs-stock-e4f-r4.cpio'),'gzip_sha256':sha(OUT/'initramfs-stock-e4f-r4.cpio.gz'),
 'image_sha256':sha(OUT/'phase2-ufs-e4f-r4.img'),'image_size':(OUT/'phase2-ufs-e4f-r4.img').stat().st_size,
 'only_module_entry_changed':True,'note':'skip only final sCR0 write when ARM_SMMU_OPT_SKIP_INIT'}
(OUT/'provenance.json').write_text(json.dumps(prov,indent=2,sort_keys=True)+'\n')
print(json.dumps(prov,indent=2,sort_keys=True))
