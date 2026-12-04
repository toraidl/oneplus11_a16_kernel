#!/usr/bin/env python3
"""Pack the offline WLAN stage1 candidate on the exact Stage6 boot image."""
import gzip, hashlib, runpy, struct, subprocess, sys, zlib
from pathlib import Path

STAGE = Path(__file__).resolve().parent
BASE_IMG = Path('/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage6/boot.img')
BASE_SHA = '4ca8cc64082d37b366cacbbcc98291de276d29a27ccd534e29484d1bf0156748'
KERNEL_SHA6 = '94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53'
DTB_SHA = '8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae'
FOOTER_SHA = '87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c'
PAGE = 4096
MOD = 'lib/modules/5.15/'

helper = runpy.run_path('/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage6/pack-battery-stage6.py')
edit = runpy.run_path(str(helper['BASE']['EDIT']))

def sha(b): return hashlib.sha256(b).hexdigest()
def pad(b, align): return b + bytes(-len(b) % align)
def parts(image):
    raw = image.read_bytes()
    if raw[:8] != b'ANDROID!' or struct.unpack_from('<I', raw, 40)[0] != 2:
        raise ValueError('not Android boot v2')
    page = struct.unpack_from('<I', raw, 36)[0]
    if page != PAGE: raise ValueError('unexpected page size')
    out={}; off=page
    for name,pos in [('kernel',8),('ramdisk',16),('dtb',1648)]:
        size=struct.unpack_from('<I', raw, pos)[0]
        out[name]=raw[off:off+size]
        off += (size + page - 1)//page*page
    if off != len(raw): raise ValueError('unexpected boot image trailer')
    return raw,out

def unpack_cpio(archive):
    if archive[:2] == b'\x1f\x8b':
        d=zlib.decompressobj(16+zlib.MAX_WBITS)
        out=d.decompress(archive)
        if not d.eof or len(d.unused_data) > 3 or any(d.unused_data):
            raise ValueError('unexpected gzip trailer')
        return out
    if archive[:4] == b'\x28\xb5\x2f\xfd':
        archive = archive.rstrip(b'\0')
        r=subprocess.run(['/home/bruce/coloros_port/bin/Linux/x86_64/zstd','-q','-d','-c'],input=archive,capture_output=True)
        if r.returncode: raise ValueError('zstd ramdisk decompress failed: '+r.stderr.decode(errors='replace'))
        return r.stdout
    raise ValueError('unsupported ramdisk compression')

def read_cpio(archive):
    return list(edit['entries'](unpack_cpio(archive)))

def make_image(kernel_path, modules, out_path):
    base_raw,base = parts(BASE_IMG)
    if sha(base_raw)!=BASE_SHA or sha(base['kernel'])!=KERNEL_SHA6 or sha(base['dtb'])!=DTB_SHA:
        raise ValueError('stage6 input/hash mismatch')
    archive,footer=helper['split_footer'](base['ramdisk'])
    if len(footer)!=140 or sha(footer)!=FOOTER_SHA: raise ValueError('stage6 bootconfig hash mismatch')
    entries=read_cpio(archive)
    names=[x[0] for x in entries]
    load_name=(MOD+'modules.load').encode(); dep_name=(MOD+'modules.dep').encode()
    data={n:d for n,f,d,r in entries}; fields={n:f for n,f,d,r in entries}
    load=data[load_name].decode().splitlines()
    for name in modules:
        if name not in load: load.append(name)
    deps=dict(line.split(':',1) for line in data[dep_name].decode().splitlines() if line)
    for name in modules:
        ko=STAGE/'ko'/name
        info=runpy.run_path('/dev/null') if False else None
    # modules.dep rows are supplied in ko/modules.dep.fragment, already generated from modinfo.
    for line in (STAGE/'ko'/'modules.dep.fragment').read_text().splitlines():
        key,val=line.split(':',1); deps[key]=val
    replacements={load_name:('\n'.join(load)+'\n').encode(),
                  dep_name:(''.join(f'{k}:{v}\n' for k,v in deps.items())).encode()}
    additions={(MOD+name).encode():(STAGE/'ko'/name).read_bytes() for name in modules}
    template=fields[(MOD+'mhi.ko').encode()]
    inode=1+max(f[0] for _,f,_,_ in entries)
    records=[]
    for name,f,d,raw in entries:
        if name in replacements:
            raw=edit['record'](f,name,replacements[name])
        elif name==b'TRAILER!!!':
            for an,ad in additions.items():
                nf=template.copy(); nf[0]=inode; inode+=1
                records.append(edit['record'](nf,an,ad))
        records.append(raw)
    cpio=b''.join(records)
    r=subprocess.run(['/home/bruce/coloros_port/bin/Linux/x86_64/zstd','-q','--ultra','-19','--single-thread','-c'],input=cpio,capture_output=True)
    if r.returncode: raise ValueError('zstd ramdisk compress failed')
    ramdisk=pad(r.stdout,4)+footer
    kernel=kernel_path.read_bytes()
    header=bytearray(base_raw[:PAGE])
    struct.pack_into('<I',header,8,len(kernel))
    struct.pack_into('<I',header,16,len(ramdisk))
    packed=bytes(header)+pad(kernel,PAGE)+pad(ramdisk,PAGE)+pad(base['dtb'],PAGE)
    out_path.write_bytes(packed)
    return packed

def verify(image_path, modules):
    raw,new=parts(image_path); base_raw,base=parts(BASE_IMG)
    assert sha(base_raw)==BASE_SHA
    assert new['dtb']==base['dtb'], 'DTB changed'
    oldarc,oldfoot=helper['split_footer'](base['ramdisk']); newarc,newfoot=helper['split_footer'](new['ramdisk'])
    assert newfoot==oldfoot and sha(newfoot)==FOOTER_SHA, 'bootconfig changed'
    old=list(edit['entries'](unpack_cpio(oldarc))); newe=list(edit['entries'](unpack_cpio(newarc)))
    om={n:(f,d) for n,f,d,r in old}; nm={n:(f,d) for n,f,d,r in newe}
    added=sorted(set(nm)-set(om)); removed=sorted(set(om)-set(nm))
    changed=sorted(n for n in set(om)&set(nm) if om[n][1]!=nm[n][1])
    expected={(MOD+x).encode() for x in modules}
    assert set(added)==expected, f'added mismatch {added}'
    assert not removed, f'removed {removed}'
    assert set(changed)=={(MOD+'modules.load').encode(),(MOD+'modules.dep').encode()}, f'changed {changed}'
    print('ok: DTB byte-identical',sha(new['dtb']))
    print('ok: bootconfig/footer byte-identical',len(newfoot),sha(newfoot))
    print('ok: CPIO added exactly', ', '.join(x.decode() for x in added))
    print('ok: CPIO changed exactly modules.load and modules.dep; removed none')
    print('ok: candidate boot.img',len(raw),'bytes sha256',sha(raw))

def main():
    mode=sys.argv[1] if len(sys.argv)>1 else 'build'
    modules=(STAGE/'ko'/'modules.order.fragment').read_text().split()
    if mode=='build': make_image(Path('/tmp/e5-wifi-out/arch/arm64/boot/Image'),modules,STAGE/'boot.img')
    verify(STAGE/'boot.img',modules)
if __name__=='__main__': main()
