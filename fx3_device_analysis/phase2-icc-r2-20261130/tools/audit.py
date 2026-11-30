#!/usr/bin/env python3
"""Offline audit for phase2-icc-r2.img: boot layout, ABI CRCs, DT/ICC,
DWC3/ACM/ADB/FFS, SMMU ordering, and the HS-host baseline for SS claims."""
import gzip,hashlib,json,os,re,shutil,struct,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent; TASK=HERE.parent; OUT=TASK/'candidate'; EV=OUT/'evidence'; TMP=TASK/'tmp/audit-modules'
A=TASK.parent

def sh(b): return hashlib.sha256(b).hexdigest()
def sha(p): return sh(Path(p).read_bytes())
def parse_newc(data):
 rows=[];off=0
 while off+110<=len(data):
  h=data[off:off+110];f=[int(h[6+i*8:14+i*8],16) for i in range(13)];ns,sz=f[11],f[6];no=off+110
  name=data[no:no+ns-1].decode();fo=(no+ns+3)&~3;end=fo+sz
  rows.append({'name':name,'data':data[fo:end],'trailer':name=='TRAILER!!!'})
  if rows[-1]['trailer']: break
  off=(end+3)&~3
 return rows
def symvers(p):
 d={}
 for l in Path(p).read_text().splitlines():
  x=l.split()
  if len(x)>=4: d[x[1]]=int(x[0],16)
 return d
def modvers(p):
 r=subprocess.run(['modprobe','--dump-modversions',str(p)],capture_output=True,text=True)
 return {x[1]:int(x[0],16) for x in (l.split() for l in r.stdout.splitlines()) if len(x)==2}
def main():
 EV.mkdir(parents=True,exist_ok=True); shutil.rmtree(TMP,ignore_errors=True); TMP.mkdir(parents=True)
 checks={}; image=OUT/'phase2-icc-r2.img'; blob=image.read_bytes()
 checks['boot_magic']=blob[:8]==b'ANDROID!'
 ks,ka,rs,ra=struct.unpack_from('<IIII',blob,8); page=struct.unpack_from('<I',blob,36)[0]; hv=struct.unpack_from('<I',blob,40)[0]; ds=struct.unpack_from('<I',blob,1648)[0]
 checks['boot_header_v2_page4096']=page==4096 and hv==2
 checks['sizes_match_files']=(ks==(OUT/'kernel.Image').stat().st_size and rs==(OUT/'initramfs-kcap.cpio.gz').stat().st_size and ds==(OUT/'dtb-v3e.dtb').stat().st_size)
 kseg=blob[page:page+ks]; roff=page+(ks+page-1)//page*page; rseg=blob[roff:roff+rs]; doff=roff+(rs+page-1)//page*page; dseg=blob[doff:doff+ds]
 checks['kernel_segment_hash']=sh(kseg)==sha(OUT/'kernel.Image'); checks['ramdisk_segment_hash']=sh(rseg)==sha(OUT/'initramfs-kcap.cpio.gz'); checks['dtb_segment_hash']=sh(dseg)==sha(OUT/'dtb-v3e.dtb')
 checks['kernel_equals_s2_arm_b']=sha(OUT/'kernel.Image')=='5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4'
 checks['cmdline_equals_s2']=sha(OUT/'cmdline.txt')=='91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27'
 rows=parse_newc(gzip.decompress((OUT/'initramfs-kcap.cpio.gz').read_bytes()))
 mods={r['name']:r['data'] for r in rows if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
 checks['module_count_41']=len(mods)==41; checks['no_dwc3_no_pullup']='modules/dwc3-no-pullup.ko' not in mods
 checks['qnoc_modules_present']='modules/qnoc-qos.ko' in mods and 'modules/qnoc-kona.ko' in mods
 checks['qnoc_hashes_pinned']=(sh(mods.get('modules/qnoc-qos.ko',b''))=='473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a' and sh(mods.get('modules/qnoc-kona.ko',b''))=='d21d43b28f740a6720e65c035e89c55297b37b33caeaf54999d6fd91e99e0bae')
 checks['arm_smmu_pinned']=sh(mods['modules/arm_smmu.ko'])=='926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86'
 init=next(r['data'] for r in rows if r['name']=='init'); src=(OUT/'init_kexecfull.c').read_text()
 binary_tokens=[(b'FX3P2','init_fx3p2'),(b'/modules/qnoc-qos.ko','init_qnoc_qos_bin'),(b'/modules/qnoc-kona.ko','init_qnoc_kona_bin'),(b'FX3ADB','init_adb_marker'),(b'ffs.adb','init_ffs_adb'),(b'FX3S1','init_early_smmu'),(b'FX3S2','init_s2_marker')]
 for tok,k in binary_tokens: checks[k]=tok in init
 checks['init_source_order']=(src.index('loadrep_params("/modules/arm_smmu.ko","disable_bypass=0")')<src.index('loadrep("/modules/gcc-sm8250.ko");')<src.index('loadrep("/modules/icc-rpmh.ko");')<src.index('loadrep("/modules/qnoc-qos.ko");')<src.index('loadrep("/modules/qnoc-kona.ko");')<src.index('loadrep("/modules/dwc3-msm.ko");'))
 checks['init_source_adb_ffs_acm_fallback']=('phase2_adb_start();' in src and 'ffs.adb' in src and 'fallback=configfs-acm' in src and 'configure_acm_gadget();' in src)
 checks['init_source_udc_speed_marker']='FX3P2: udc_speed current=' in src
 checks['init_source_no_d1d0_skip']=('apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src)
 checks['real_pullup']='gadget_pullup=real' in src and 'dwc3-no-pullup' not in src
 diff=json.loads((TASK/'dtb/diff-vs-s2.json').read_text()); checks['dtb_structural_checks']=not diff['failed']
 for k in ['max_phandle_still_704','ssusb_icc_three','ssusb_icc_endpoints','apps_smmu_icc_path','ssusb_iommus_kept','apps_smmu_skip_init_kept','maximum_speed_super']:
  checks['dtb_'+k]=bool(diff['checks'].get(k))
 # ABI: kernel + peer symvers.  All temp module files stay inside the task.
 kern=symvers(A/'arm_smmu-breadcrumb-20261129/kernel/Module.symvers'); peer=symvers(A/'adc5-channel-repair-20261129/build/kbuild-out/Module.symvers')
 abi={'modules':{},'mismatches':0,'untracked':0,'checked':0,'module_layout_counts':{}}
 for name,data in sorted(mods.items()):
  p=TMP/Path(name).name; p.write_bytes(data); mv=modvers(p); bad=[]; unt=[]
  for sym,crc in mv.items():
   if sym=='module_layout': continue
   abi['checked']+=1
   if sym in kern:
    if kern[sym]!=crc: bad.append([sym,hex(crc),hex(kern[sym])])
   elif sym in peer:
    if peer[sym]!=crc: bad.append([sym,hex(crc),hex(peer[sym])])
   else: unt.append(sym)
  ml=hex(mv.get('module_layout',0)); abi['module_layout_counts'][ml]=abi['module_layout_counts'].get(ml,0)+1
  abi['modules'][name]={'imports':len(mv),'module_layout':ml,'mismatches':bad,'untracked':unt}
  abi['mismatches']+=len(bad); abi['untracked']+=len(unt)
 checks['abi_zero_mismatch']=abi['mismatches']==0; checks['abi_zero_untracked']=abi['untracked']==0; checks['abi_module_layout_0222dd63_all']=all(m['module_layout']=='0x222dd63' for m in abi['modules'].values())
 # SS host baseline: historical verified runs were on the HS topology; this is
 # evidence for why SS must be re-tested on a true SS host port, not a defect.
 hostbase={}
 for tag in ['usbfix-msm-dwc3-s2-iommus-20261130','usbfix-msm-dwc3-phase2-adb-r2-20261130']:
  p=A/'exp-boot1/device-logs'/tag/'usb-watch.log'
  txt=p.read_text(errors='replace') if p.exists() else ''
  hostbase[tag]={'path':str(p),'has_1d6b_0104':'1d6b:0104' in txt,'has_usb_5_1':'5-1' in txt or 'Bus 005' in txt,'interpretation':'HS host topology observed; no SuperSpeed conclusion'}
 checks['ss_baseline_documents_hs_host']=all(v['has_usb_5_1'] for v in hostbase.values())
 # determinism: rebuild once and compare outputs.
 before={'img':sha(image),'cpio':sha(OUT/'initramfs-kcap.cpio'),'gz':sha(OUT/'initramfs-kcap.cpio.gz'),'init':sha(OUT/'init_kexecfull')}
 env=dict(os.environ); env['TMPDIR']=str(TASK/'tmp')
 r=subprocess.run([sys.executable,str(TASK/'tools/build.py')],capture_output=True,text=True,env=env)
 after={'img':sha(image),'cpio':sha(OUT/'initramfs-kcap.cpio'),'gz':sha(OUT/'initramfs-kcap.cpio.gz'),'init':sha(OUT/'init_kexecfull')}
 checks['deterministic_rebuild']=(r.returncode==0 and before==after)
 (EV/'module-abi-audit.json').write_text(json.dumps(abi,indent=2,sort_keys=True)+'\n')
 (EV/'host-ss-baseline.json').write_text(json.dumps(hostbase,indent=2,sort_keys=True)+'\n')
 report={'image':str(image),'image_sha256':before['img'],'image_size':image.stat().st_size,'initramfs_cpio_sha256':before['cpio'],'initramfs_cpio_gz_sha256':before['gz'],'init_binary_sha256':before['init'],'abi':{k:abi[k] for k in ['mismatches','untracked','checked','module_layout_counts']},'checks':checks,'failed':[k for k,v in checks.items() if not v]}
 (EV/'static-checks.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 print(json.dumps(report,indent=2,sort_keys=True)); return 1 if report['failed'] else 0
if __name__=='__main__': sys.exit(main())
