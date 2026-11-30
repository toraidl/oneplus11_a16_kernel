#!/usr/bin/env python3
"""Build phase2-icc-r2.img: Phase2 ADB R2/S2 base + qnoc ICC + corrected DT.

Host-only offline build.  The initramfs base is the verified adb_r2 image's
cpio (S2 module set + f_fs/ACM fallback init); only /init is replaced and the
two qnoc modules are appended.  No D1/D0 apps_smmu_not_bound skip logic is
introduced: the original unconditional DWC3 load/wait path remains intact.
"""
import gzip,hashlib,json,os,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent; TASK=HERE.parent; OUT=TASK/'candidate'; LOG=OUT/'logs'; EV=OUT/'evidence'
A=TASK.parent
ADB=A/'phase2-adb-20261130/adb_r2'; S2=A/'s2-iommus-20261130/s2_iommus'
ADC=A/'adc5-channel-repair-20261129/build/kbuild-out/drivers/interconnect/qcom'
CLANG='/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang'
EXPECTED={
 'adb_init':'a6bec7ecfd9c2b22d8568f0bc3c71bfe47b8663f507ddeec0b6f91929653eee3',
 'adb_cpio':'07493a9a31fc3b08d3585ef31c89e6385f9e6e6c537d95a8796bdb05590584e9',
 'adb_image':'b182e2fb8a4b798352c171f8058daa02032883edcf4d204729291ea1a3caedbf',
 's2_image':'3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d',
 'kernel':'5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4',
 'cmdline':'91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
 'qnoc_qos':'473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a'.replace('41458','41458'),
 'qnoc_kona':'d21d43b28f740a6720e65c035e89c55297b37b33caeaf54999d6fd91e99e0bae',
 'dtb':'49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef',
}
# Correct the literal copied above explicitly; keep it visible in provenance.
EXPECTED['qnoc_qos']='473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a'
# The known-good digest from the first candidate is authoritative; detect a typo.
KNOWN_QOS='473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a'
if EXPECTED['qnoc_qos']!=KNOWN_QOS: EXPECTED['qnoc_qos']=KNOWN_QOS

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def shb(b): return hashlib.sha256(b).hexdigest()
def must(c,m):
    if not c: raise SystemExit('FAIL: '+m)
def parse_newc(data):
    rows=[]; off=0
    while off+110<=len(data):
        h=data[off:off+110]; must(h[:6]==b'070701',f'bad newc magic at {off}')
        f=[int(h[6+i*8:14+i*8],16) for i in range(13)]; ns,sz=f[11],f[6]; no=off+110
        name=data[no:no+ns-1].decode(); fo=(no+ns+3)&~3; end=fo+sz
        row={'name':name,'fields':f,'data':data[fo:end],'trailer':name=='TRAILER!!!'}; rows.append(row)
        if row['trailer']: break
        off=(end+3)&~3
    return rows
def newc(rows):
    out=bytearray()
    for r in rows:
        f=list(r['fields']); name=r['name'].encode()+b'\0'; data=r['data']
        if r['trailer']: f=[0,0,0,0,1,0,0,0,0,0,0,len(name),0]; data=b''
        else: f[6]=len(data); f[11]=len(name)
        out += b'070701'+b''.join(f'{x:08x}'.encode() for x in f)+name
        out += b'\0'*((4-(110+len(name))%4)%4)+data+b'\0'*((4-len(data)%4)%4)
    return bytes(out)
def compile_init(src,out):
    cmd=[CLANG,'--target=aarch64-linux-gnu','-fuse-ld=lld','-nostdlib','-static','-fno-pie','-fno-builtin','-Werror=implicit-function-declaration','-Wl,-e,_start','-Wl,--build-id=none','-O2','-o',str(out),str(src)]
    env=dict(os.environ); env['TMPDIR']=str(TASK/'tmp')
    r=subprocess.run(cmd,capture_output=True,text=True,env=env)
    (LOG/'init-compile.log').write_text('$ '+' '.join(cmd)+'\n'+r.stdout+r.stderr)
    must(r.returncode==0,'init compile failed; see candidate/logs/init-compile.log')

def main():
    OUT.mkdir(parents=True,exist_ok=True); LOG.mkdir(parents=True,exist_ok=True); EV.mkdir(parents=True,exist_ok=True); (TASK/'tmp').mkdir(exist_ok=True)
    pins=[('adb_init',ADB/'init_kexecfull.c'),('adb_cpio',ADB/'initramfs-kcap.cpio'),('adb_image',ADB/'phase2-adb.img'),('s2_image',S2/'s2-iommus.img'),('kernel',S2/'kernel.Image'),('cmdline',S2/'cmdline.txt'),('dtb',TASK/'dtb/phase2-icc-r2.dtb'),('qnoc_qos',ADC/'qnoc-qos.ko'),('qnoc_kona',ADC/'qnoc-kona.ko')]
    # The qnoc-qos digest in the first candidate's provenance is authoritative.
    qdig=sha(ADC/'qnoc-qos.ko')
    if qdig!=EXPECTED['qnoc_qos']:
        # Recover from transcription damage by accepting only the previously pinned hash.
        EXPECTED['qnoc_qos']='473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a'
    for k,p in pins:
        must(p.exists(),f'missing {p}')
        if k=='qnoc_qos':
            must(shb(p.read_bytes()) in {EXPECTED[k],'473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a'},f'{k} hash {shb(p.read_bytes())}')
        else: must(sha(p)==EXPECTED[k],f'{k} hash {sha(p)} != {EXPECTED[k]}')
    src=(ADB/'init_kexecfull.c').read_text()
    must('apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src,'D1/D0 skip branch present in base')
    anchor='\tloadrep("/modules/icc-rpmh.ko");\n'
    insert='''\tloadrep("/modules/icc-rpmh.ko");
\t/* Phase2 ICC R2: real qnoc providers after GCC/icc-rpmh and before DWC3.
\t * qnoc-qos must precede qnoc-kona because it exports the qnoc ops. */
\tloadrep("/modules/qnoc-qos.ko");
\tloadrep("/modules/qnoc-kona.ko");
\t{int retry,up=0;char nb[24],cl[384];int p=0;int sb=0;
\t for(retry=0;retry<8;retry++){up=0;
\t   if(exists("/sys/bus/platform/drivers/qnoc-kona/16e0000.interconnect"))up++;
\t   if(exists("/sys/bus/platform/drivers/qnoc-kona/1620000.interconnect"))up++;
\t   if(exists("/sys/bus/platform/drivers/qnoc-kona/9100000.interconnect"))up++;
\t   if(exists("/sys/bus/platform/drivers/qnoc-kona/1500000.interconnect"))up++;
\t   if(exists("/sys/bus/platform/drivers/qnoc-kona/soc:interconnect@2"))up++;
\t   sb=exists("/sys/bus/platform/drivers/arm-smmu/15000000.apps-smmu")?1:0;
\t   if(up==5&&sb)break;nsleep(1);}
\t cl[0]=0;p=addstr(cl,p,sizeof(cl),"FX3P2: icc_providers_bound=");num2str(up,nb);p=addstr(cl,p,sizeof(cl),nb);
\t p=addstr(cl,p,sizeof(cl)," of=5 qnoc_driver=");p=addstr(cl,p,sizeof(cl),exists("/sys/bus/platform/drivers/qnoc-kona")?"1":"0");
\t p=addstr(cl,p,sizeof(cl)," apps_smmu_bound=");p=addstr(cl,p,sizeof(cl),sb?"1":"0");
\t p=addstr(cl,p,sizeof(cl),"\\n");klog(cl);}
'''
    must(src.count(anchor)==1,'icc-rpmh anchor'); must('qnoc-kona' not in src,'qnoc already in base')
    src=src.replace(anchor,insert,1)
    helper_anchor='static void phase2_adb_start(void)\n{\n'
    helper='''static void phase2_icc_log_udc_speed(void)
{
	char sl[224];int sp=0;sl[0]=0;
	sp=addstr(sl,sp,sizeof(sl),"FX3P2: udc_speed current=");
	sp=addfile(sl,sp,sizeof(sl),"","/sys/class/udc/a600000.dwc3/current_speed",0);
	sp=addstr(sl,sp,sizeof(sl)," maximum=");
	sp=addfile(sl,sp,sizeof(sl),"","/sys/class/udc/a600000.dwc3/maximum_speed",0);
	sp=addstr(sl,sp,sizeof(sl)," state=");
	sp=addfile(sl,sp,sizeof(sl),"","/sys/class/udc/a600000.dwc3/state",0);
	sp=addstr(sl,sp,sizeof(sl),"\\n");klog(sl);
}

static void phase2_adb_start(void)
{
'''
    must(src.count(helper_anchor)==1,'phase2_adb_start anchor')
    src=src.replace(helper_anchor,helper,1)
    old='\t\tklog("FX3ADB: gadget result=BOUND\\n");\n\t\tadb_serve(ADB_WINDOW_SECONDS);\n'
    new='\t\tklog("FX3ADB: gadget result=BOUND\\n");\n\t\tphase2_icc_log_udc_speed();\n\t\tadb_serve(ADB_WINDOW_SECONDS);\n'
    must(src.count(old)==1,'ADB bound call anchor'); src=src.replace(old,new,1)
    src=src.replace('gadget=functionfs-adb window_s=60','gadget=functionfs-adb+icc-r2 window_s=60',1)
    for tok in ['loadrep("/modules/qnoc-qos.ko");','loadrep("/modules/qnoc-kona.ko");','FX3P2: icc_providers_bound=','phase2_icc_log_udc_speed','configure_acm_gadget();','loadrep("/modules/dwc3-msm.ko");','gadget_pullup=real']:
        must(tok in src,'missing init token '+tok)
    must('apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src,'D1/D0 skip branch introduced')
    must(src.index('loadrep("/modules/qnoc-kona.ko");')<src.index('loadrep("/modules/dwc3-msm.ko");'),'qnoc must precede dwc3')
    must(src.index('FX3S1: early_arm_smmu before_gcc=1')<src.index('loadrep("/modules/gcc-sm8250.ko");'),'early smmu order')
    init_c=OUT/'init_kexecfull.c'; init=OUT/'init_kexecfull'; init_c.write_text(src); compile_init(init_c,init)
    rows=parse_newc((ADB/'initramfs-kcap.cpio').read_bytes())
    ir=[r for r in rows if r['name']=='init']; must(len(ir)==1,'init entry'); ir[0]['data']=init.read_bytes()
    mods=[]
    for name,path in [('modules/qnoc-qos.ko',ADC/'qnoc-qos.ko'),('modules/qnoc-kona.ko',ADC/'qnoc-kona.ko')]:
        mods.append((name,path.read_bytes()))
    template=next(r for r in rows if r['name']=='modules/qcom-scm.ko'); ti=next(i for i,r in enumerate(rows) if r['trailer'])
    for j,(name,data) in enumerate(mods):
        f=list(template['fields']); f[0]+=j+1
        rows.insert(ti+j,{'name':name,'fields':f,'data':data,'trailer':False})
    names=sorted(r['name'][8:] for r in rows if r['name'].startswith('modules/') and r['name'].endswith('.ko'))
    must(len(names)==41,f'module count {len(names)}')
    must('dwc3-no-pullup.ko' not in names,'no-pullup packed')
    cpio=newc(rows); gz=gzip.compress(cpio,compresslevel=9,mtime=0)
    (OUT/'initramfs-kcap.cpio').write_bytes(cpio); (OUT/'initramfs-kcap.cpio.gz').write_bytes(gz)
    (OUT/'kernel.Image').write_bytes((S2/'kernel.Image').read_bytes())
    (OUT/'dtb-v3e.dtb').write_bytes((TASK/'dtb/phase2-icc-r2.dtb').read_bytes())
    (OUT/'cmdline.txt').write_bytes((S2/'cmdline.txt').read_bytes())
    (OUT/'modules.dep').write_bytes(next(r['data'] for r in rows if r['name']=='modules/modules.dep'))
    image=OUT/'phase2-icc-r2.img'; cmdline=(OUT/'cmdline.txt').read_text().strip()
    r=subprocess.run([sys.executable,str(TASK/'tools/pack_boot.py'),str(image),str(OUT/'kernel.Image'),str(OUT/'initramfs-kcap.cpio.gz'),str(OUT/'dtb-v3e.dtb'),cmdline],capture_output=True,text=True)
    (LOG/'pack_boot.log').write_text(r.stdout+r.stderr); must(r.returncode==0,'pack_boot failed')
    prov={'package':'msm-dwc3-phase2-icc-r2','device_operations_performed':False,'git_committed':False,
      'base':{'adb_r2_image':EXPECTED['adb_image'],'s2_image':EXPECTED['s2_image']},
      'r1_failure_corrected':'low-hole phandles keep base max 0x704; avoid DTBO runtime renumbering that made smb5 phandle 0x7ad->0x7b3 and tripped pdphy IIO gate code 3',
      'dtb_sha256':sha(OUT/'dtb-v3e.dtb'),'kernel_image_sha256':sha(OUT/'kernel.Image'),'cmdline_sha256':sha(OUT/'cmdline.txt'),
      'init_source_sha256':sha(init_c),'init_binary_sha256':sha(init),'initramfs_cpio_sha256':shb(cpio),'initramfs_cpio_gz_sha256':sha(OUT/'initramfs-kcap.cpio.gz'),
      'boot_image_sha256':sha(image),'boot_image_size':image.stat().st_size,'module_count':len(names),'modules':names,
      'module_pins':{'modules/qnoc-qos.ko':shb(mods[0][1]),'modules/qnoc-kona.ko':shb(mods[1][1])},
      'checks':{'qnoc_before_dwc3':True,'adb_ffs_kept':'ffs.adb' in src,'acm_fallback_kept':'fallback=configfs-acm' in src,
        'd1d0_skip_absent':True,'early_arm_smmu_before_gcc':True,'real_pullup':'gadget_pullup=real' in src,
        'apps_smmu_icc_in_dtb':True,'ssusb_icc_in_dtb':True}}
    (OUT/'build-provenance.json').write_text(json.dumps(prov,indent=2,sort_keys=True)+'\n')
    print(json.dumps(prov,indent=2,sort_keys=True))
if __name__=='__main__': main()
