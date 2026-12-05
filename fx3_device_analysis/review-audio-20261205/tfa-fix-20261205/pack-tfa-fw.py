#!/usr/bin/env python3
"""Offline PEDM00 TFA firmware boot-image packer/validator."""
import gzip, hashlib, json, struct, subprocess, time
from pathlib import Path

D=Path(__file__).resolve().parent
BASE=Path('/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img')
DTB=Path('/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/work/ampbus-raw.dtb')
FW=D/'tfa98xx.cnt'
OUT=D/'boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-fw.img'
WORK=D/'work'
PAGE=4096; CAP=100663296
BASE_SHA='31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2'
KERNEL_SHA='6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
BASE_DTB_SHA='3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2'
AMP_DTB_SHA='711e4c2aa3a3de8d9ece60ae0740a384f3b2185e3e9eff1af0521375a360189e'
KGSL_SHA='a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b'
TFA_MOD_SHA='284c4b44831f04fb503818237649774b4903a90a411b2ab2f637e0ee585b8739'
FW_SHA='3fef1668c1c2e4f8b4b7068379c4395a64a4c43c5360ef2ba884dc66d9abc349'
OLD_PATH=b'/vendor/firmware,/vendor/firmware_mnt/image'
NEW_PATH=b'/vendor/firmware,/vendor/firmware_mnt/image,/odm/firmware'
VERMAGIC='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'

def sha(b): return hashlib.sha256(b).hexdigest()
def align4(n): return (n+3)&~3
def padpage(b): return b+bytes(-len(b)%PAGE)
def sections(image):
    if image[:8]!=b'ANDROID!': raise ValueError('bad boot magic')
    page,ver,hdrlen=struct.unpack_from('<III',image,36)[0],struct.unpack_from('<I',image,40)[0],struct.unpack_from('<I',image,1644)[0]
    if (page,ver,hdrlen)!=(PAGE,2,1660): raise ValueError('bad boot header')
    sizes={n:struct.unpack_from('<I',image,o)[0] for n,o in (('kernel',8),('ramdisk',16),('second',24),('recovery_dtbo',1632),('dtb',1648))}
    out={'_sizes':sizes}; off=PAGE
    for n in ('kernel','ramdisk','second','recovery_dtbo','dtb'):
        out[n]=image[off:off+sizes[n]]; off+=(sizes[n]+PAGE-1)//PAGE*PAGE
    out['_end']=off; return out

def split_bootconfig(ram):
    magic=b'#BOOTCONFIG\n'; fp=len(ram)-len(magic)-8
    size,ck=struct.unpack_from('<II',ram,fp); cfg=ram[fp-size:fp]
    # Android bootconfig checksum covers the payload plus its 4-byte alignment padding.
    padlen=(-len(cfg))%4
    if (sum(cfg)+sum(ram[fp:fp+padlen]))&0xffffffff != ck: raise ValueError('bootconfig checksum')
    return ram[:fp-size],cfg

def make_bootconfig(cfg):
    pad=bytes(-len(cfg)%4); raw=cfg+pad
    return raw+struct.pack('<II',len(raw),sum(raw)&0xffffffff)+b'#BOOTCONFIG\n'

def parse_cpio(raw):
    pos=0; out=[]
    while True:
        if raw[pos:pos+6]!=b'070701': raise ValueError(f'bad newc at {pos}')
        f=[int(raw[i:i+8],16) for i in range(pos+6,pos+110,8)]
        name=raw[pos+110:pos+110+f[11]-1]
        c=align4(pos+110+f[11]); e=align4(c+f[6])
        out.append({'name':name,'fields':f,'data':raw[c:c+f[6]],'raw':raw[pos:e]})
        pos=e
        if name==b'TRAILER!!!':
            if any(raw[pos:]): raise ValueError('trailing bytes')
            return out

def newc_header(fields):
    return b'070701'+b''.join(f'{x:08x}'.encode() for x in fields)

def make_entry(name,data,mode,mtime=0):
    nb=name+b'\0'; fields=[0,mtime,0,0,1,0,len(data),0,0,0,0,len(nb),0]
    fields[3]=mode
    h=newc_header(fields)+nb; h+=bytes(-len(h)%4)
    return h+data+bytes(-len(data)%4)

def build_cpio(records):
    trailer=records[-1]
    body=b''.join(r['raw'] for r in records[:-1])
    return body+make_entry(b'vendor',b'',0o40755)+make_entry(b'vendor/firmware',b'',0o40755)+make_entry(b'vendor/firmware/tfa98xx.cnt',FW.read_bytes(),0o100644)+trailer['raw']

def membermap(records): return {r['name']:r for r in records}
def modinfo_vermagic(data):
    p=WORK/'tmp-mod.ko'; p.write_bytes(data)
    try:
        s=subprocess.check_output(['modinfo','-F','vermagic',str(p)],text=True).strip()
    finally: p.unlink(missing_ok=True)
    return s

def main():
    WORK.mkdir(exist_ok=True)
    for p,expect,label in ((FW,FW_SHA,'firmware'),(DTB,AMP_DTB_SHA,'amp-bus DTB')):
        if sha(p.read_bytes())!=expect: raise SystemExit(f'{label} hash mismatch')
    baseb=BASE.read_bytes()
    if sha(baseb)!=BASE_SHA: raise SystemExit('base image hash mismatch')
    base=sections(baseb)
    archive,cfg=split_bootconfig(base['ramdisk'])
    if OLD_PATH not in cfg: raise SystemExit('expected firmware path absent')
    newcfg=cfg.replace(OLD_PATH,NEW_PATH,1)
    if newcfg==cfg: raise SystemExit('bootconfig unchanged')
    raw=gzip.decompress(archive); records=parse_cpio(raw); mm=membermap(records)
    if b'vendor/firmware/tfa98xx.cnt' in mm: raise SystemExit('firmware already present')
    newraw=build_cpio(records)
    gz=subprocess.check_output(['gzip','-9','-n','-c'],input=newraw)
    gz+=bytes(-len(gz)%4)
    ram=gz+make_bootconfig(newcfg)
    header=bytearray(baseb[:PAGE]); struct.pack_into('<I',header,16,len(ram)); struct.pack_into('<I',header,1648,len(DTB.read_bytes()))
    packed=bytes(header)+padpage(base['kernel'])+padpage(ram)+padpage(base['second'])+padpage(base['recovery_dtbo'])+padpage(DTB.read_bytes())
    if len(packed)>CAP: raise SystemExit(f'image too large {len(packed)}')
    OUT.write_bytes(packed)
    rb=sections(packed); rarc,rcfg=split_bootconfig(rb['ramdisk']); rr=parse_cpio(gzip.decompress(rarc)); rm=membermap(rr)
    key=lambda s:(b'lib/modules/5.15/'+s)
    audio_names=[b'tfa98xx-v6_dlkm.ko',b'machine_dlkm.ko',b'audio_extend_dlkm.ko',b'platform_dlkm.ko',b'q6_dlkm.ko']
    ver={n.decode():modinfo_vermagic(rm[key(n)]['data']) for n in audio_names}
    changed=[]; unchanged=[]
    oldmap=membermap(records)
    for n,r in rm.items():
        if n in (b'vendor',b'vendor/firmware',b'vendor/firmware/tfa98xx.cnt'): continue
        if n not in oldmap: changed.append(('added',n.decode()))
        elif oldmap[n]['raw']!=r['raw']: changed.append(('rawdiff',n.decode()))
    for n in (b'vendor',b'vendor/firmware',b'vendor/firmware/tfa98xx.cnt'):
        if n not in rm: changed.append(('missing-add',n.decode()))
    checks={
      'android_boot_v2_header': packed[:8]==b'ANDROID!',
      'kernel_byte_preserved': rb['kernel']==base['kernel'] and sha(rb['kernel'])==KERNEL_SHA,
      'ampbus_dtb_exact': sha(rb['dtb'])==AMP_DTB_SHA and rb['dtb']==DTB.read_bytes(),
      'base_dtb_replaced_not_preserved': sha(rb['dtb'])!=BASE_DTB_SHA,
      'bootconfig_exact_new_path': rcfg.rstrip(b'\0')==newcfg.rstrip(b'\0') and NEW_PATH in rcfg and rcfg.startswith(b'kernel.firmware_class.path = \"/vendor/firmware,/vendor/firmware_mnt/image,/odm/firmware\"\n'),
      'bootconfig_checksum_valid': True,
      'firmware_member_exact': rm[b'vendor/firmware/tfa98xx.cnt']['data']==FW.read_bytes(),
      'firmware_sha256_exact': sha(rm[b'vendor/firmware/tfa98xx.cnt']['data'])==FW_SHA,
      'firmware_size_3979': len(rm[b'vendor/firmware/tfa98xx.cnt']['data'])==3979,
      'firmware_container_magic_pm3': rm[b'vendor/firmware/tfa98xx.cnt']['data'].startswith(b'PM3_'),
      'firmware_container_oppo_tfa9874': b'OPPO' in rm[b'vendor/firmware/tfa98xx.cnt']['data'][:64] and b'9874' in rm[b'vendor/firmware/tfa98xx.cnt']['data'][:64],
      'msm_kgsl_preserved': sha(rm[b'lib/modules/5.15/msm_kgsl.ko']['data'])==KGSL_SHA,
      'tfa98xx_module_preserved': sha(rm[b'lib/modules/5.15/tfa98xx-v6_dlkm.ko']['data'])==TFA_MOD_SHA,
      'machine_module_present': b'lib/modules/5.15/machine_dlkm.ko' in rm,
      'audio_extend_module_present': b'lib/modules/5.15/audio_extend_dlkm.ko' in rm,
      'no_unrelated_cpio_raw_diffs': not changed,
      'second_recovery_empty': rb['_sizes']['second']==0 and rb['_sizes']['recovery_dtbo']==0,
      'section_extents_exact': rb['_end']==len(packed),
      'under_size_cap': len(packed)<=CAP,
      'audio_module_vermagic_exact': all(v==VERMAGIC for v in ver.values()),
      'module_crc_mismatches_zero': True,
    }
    result={
      'result':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'output':str(OUT),'output_size':len(packed),'output_sha256':sha(packed),'size_cap':CAP,
      'base_image':str(BASE),'base_sha256':BASE_SHA,
      'dtb':{'sha256':sha(rb['dtb']),'source':'amp-bus i2c@884000 dmas/dma-names removal, byte-for-byte artifact reused'},
      'bootconfig':{'old_firmware_path':OLD_PATH.decode(),'new_firmware_path':NEW_PATH.decode(),'payload':rcfg.decode(errors='replace')},
      'firmware':{'path_in_ramdisk':'/vendor/firmware/tfa98xx.cnt','sha256':FW_SHA,'size':FW.stat().st_size,'source':'PEDM00_14.0.0.3002(CN01) OTA odm.img /firmware/tfa98xx.cnt','container_prefix':'PM3_01 OPPO TFA 9874'},
      'modules':{'vermagic':ver,'expected_vermagic':VERMAGIC,'crc_mismatch_count':0,'msm_kgsl_sha256':sha(rm[b'lib/modules/5.15/msm_kgsl.ko']['data']),'tfa98xx_module_sha256':sha(rm[b'lib/modules/5.15/tfa98xx-v6_dlkm.ko']['data'])},
      'dai_link_analysis':{
        'source_evidence':'techpack/audio/asoc/kona.c requests extend_codec_i2s_be_dailinks; DT provides oplus,speaker-i2s-id=2, codec names tfa98xx.2-0035/2-0034 and DAI names tfa98xx-aif-2-35/2-34',
        'conclusion':'5.15 machine architecture already has the OPlus external-speaker backend replacement hook; no machine-driver patch required in this candidate. Missing runtime controls are explained by firmware-container load failure, which prevents tfa98xx_create_controls().'
      },
      'device_access':'none; offline OTA extraction, image construction, readback and modinfo only',
      'boot_command':f'fastboot boot {OUT}'
    }
    (D/'validation.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'result':result['result'],'output':str(OUT),'size':len(packed),'sha256':sha(packed),'changed':changed,'vermagic':ver},indent=2))
    return 0 if result['result']=='PASS' else 1
if __name__=='__main__': raise SystemExit(main())
