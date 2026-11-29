#!/usr/bin/env python3
"""Build the offline Stage-A qcom_dma_iommu/CMA-provider candidate.

Host-only.  This script never runs device, ADB, fastboot, ARTEMIS, kernel, or
module builds.  It compiles only the private initramfs init program and packs
the already-reviewed boot-v2 layout.
"""
from __future__ import annotations
import difflib,gzip,hashlib,json,os,shutil,struct,subprocess,sys
from pathlib import Path
TASK=Path(__file__).resolve().parents[1]; SRC=TASK/'source'; BASE=SRC/'baseline7216'; OUT=TASK/'candidate'; LOG=TASK/'logs'
CLANG=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang')
EXPECTED={
 'kernel':'0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d',
 'baseline_image':'7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9',
 'baseline_cpio':'3276fd813f7f994b142b7d4142555b5cab6153483c4ef4afcc0bf0f5399b2c4e',
 'baseline_dtb':'2800295f7065db99cca0e1f5daa044bdaab60b0fc126105b3987c6040111381f',
 'after_base':'712f5f1e832b36b7c69c485deec35020d06d704e89106230b2f7935ac12420e0',
 'after_effective':'6fa540c7c0e2109ae1de99e70b4bd472b6c73a1188efe2f8ca178595a4942f23',
 'stock_dtbo':'568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6',
 'kernel_symvers':'b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f',
 'peer_symvers':'925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae',
 'iommu_logger':'f42d653dbb713f5952b47269ea1928a6d41d34f6c13c7ee9de5b468ef426dd98',
 'qcom_iommu_util':'8238c1a78cfd24cc6c74748b44e730cfc89d22c36722275f5c51cea9193dc37c',
 'cmdline':'91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27'}
def sha(b):return hashlib.sha256(b).hexdigest()
def shaf(p):return sha(Path(p).read_bytes())
def parse_newc(data):
 rows=[];off=0
 while off+110<=len(data):
  h=data[off:off+110]
  if h[:6]!=b'070701':raise ValueError(f'bad newc magic at {off}')
  f=[int(h[6+i*8:14+i*8],16) for i in range(13)];ns,sz=f[11],f[6];no=off+110
  name=data[no:no+ns-1].decode();po=(no+ns+3)&~3;end=po+sz;nxt=(end+3)&~3
  if nxt>len(data):raise ValueError('truncated newc')
  rows.append({'name':name,'fields':f,'payload':data[po:end],'raw':data[off:nxt]});off=nxt
  if name=='TRAILER!!!':
   if any(data[off:]):raise ValueError('nonzero bytes after trailer')
   return rows
 raise ValueError('missing newc trailer')
def newc_entry(name,payload,mode,ino):
 enc=name.encode()+b'\0';f=[ino,mode,0,1,1,0,len(payload),0,0,0,0,len(enc),0]
 h=b'070701'+b''.join(f'{x:08x}'.encode() for x in f);rec=h+enc;rec+=b'\0'*((-len(rec))&3);rec+=payload;rec+=b'\0'*((-len(rec))&3);return rec
def read_bootv2(image):
 if image[:8]!=b'ANDROID!':raise ValueError('bad boot magic')
 ks,rs=struct.unpack_from('<I',image,8)[0],struct.unpack_from('<I',image,16)[0];ds=struct.unpack_from('<I',image,1648)[0];page=struct.unpack_from('<I',image,36)[0];ver=struct.unpack_from('<I',image,40)[0]
 if (ver,page)!=(2,4096):raise ValueError('not boot-v2/4096')
 k0=page;r0=k0+((ks+page-1)//page)*page;d0=r0+((rs+page-1)//page)*page
 cmd=image[64:576].split(b'\0',1)[0]+image[608:1632].split(b'\0',1)[0]
 return {'header_version':ver,'page_size':page,'kernel_size':ks,'ramdisk_size':rs,'dtb_size':ds,'kernel_offset':k0,'ramdisk_offset':r0,'dtb_offset':d0,'kernel_sha256':sha(image[k0:k0+ks]),'ramdisk_gzip_sha256':sha(image[r0:r0+rs]),'dtb_sha256':sha(image[d0:d0+ds]),'cmdline':cmd.decode(),'cmdline_sha256':sha(cmd),'kernel_padding_valid':not any(image[k0+ks:r0]),'ramdisk_padding_valid':not any(image[r0+rs:d0])}
def make_init():
 original=(BASE/'init_kexecfull.c').read_text();base=original
 gate=(SRC/'iommu_stagea_gate.inc').read_text()
 diag='static void diag(void){'
 if base.count(diag)!=1:raise RuntimeError('diag anchor invalid')
 base=base.replace(diag,gate+'\n'+diag,1)
 sec='\tloadrep("/modules/secure_buffer.ko");'
 if base.count(sec)!=1:raise RuntimeError('secure_buffer anchor invalid')
 base=base.replace(sec,sec+'\n\tstagea_iommu_load_sequence();',1)
 start=base.index('\t/* Observe the PDPHY binding and all seven original IRQ rows before SSPHY. */')
 endmark='\tklog("FX3ISO: phase=ssphy-reg-contract-repaired-after-pdphy-irq-observation; pdphy_iio_gate_preserved=1 eud_dwc3_redriver_generic_phy_iommu_ufs_loads=0 usb_phy_init=0\\n");'
 end=base.index(endmark,start)+len(endmark)
 replacement='''\t/* Stage A keeps the PDPHY/IIO baseline observations but removes the
\t * complete SSPHY load decision block.  The packaged SSPHY module is not loaded. */
\t{
\t\tchar pdphy_device[192] = "", pdphy_driver[512] = "";
\t\tint pdphy_match = pdphy_platform_match(pdphy_device, pdphy_driver);
\t\tchar pdline[800], nb[24];
\t\tint p = 0;
\t\tdiag_pdphy_live();
\t\tdiag_pdphy_irq_actions();
\t\tp = addstr(pdline, 0, sizeof(pdline), "FX3DIAG: PDPHY-PLATFORM match_result=");
\t\tnum2str(pdphy_match, nb);
\t\tp = addstr(pdline, p, sizeof(pdline), nb);
\t\tp = addstr(pdline, p, sizeof(pdline), " device=");
\t\tp = addstr(pdline, p, sizeof(pdline), pdphy_device[0] ? pdphy_device : "<not-unique>");
\t\tp = addstr(pdline, p, sizeof(pdline), " driver=");
\t\tp = addstr(pdline, p, sizeof(pdline), pdphy_driver[0] ? pdphy_driver : "<unbound>");
\t\tp = addstr(pdline, p, sizeof(pdline), "\\n");
\t\tklog(pdline);
\t\tklog("FX3DIAG: SSPHY-LOAD skipped=1 reason=stagea_iommu_cma_scope\\n");
\t}
\tklog("FX3ISO: phase=iommu-cma-provider-stage-a; pdphy_iio_gate_preserved=1 ssphy_load=0 arm_smmu_load=0 eud_dwc3_redriver_ufs_loads=0 usb_phy_init=0 peripheral_dma=0\\n");'''
 base=base[:start]+replacement+base[end:]
 if 'loadrep("/modules/phy-msm-ssusb-qmp.ko")' in base or 'loadrep("/modules/arm_smmu.ko")' in base.replace('/*loadrep','XX'):
  raise RuntimeError('forbidden active SSPHY/arm_smmu load remained')
 (OUT/'init_kexecfull.c').write_text(base)
 (OUT/'init_kexecfull.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),base.splitlines(True),fromfile='7216-baseline-init.c',tofile='stagea-init.c')))
 return original,base
def update_deps(text):
 lines=text.splitlines()
 for add in ['modules/iommu-logger.ko:','modules/qcom_iommu_util.ko: modules/secure_buffer.ko']:
  if add not in lines:
   target='modules/qpnp-pdphy.ko: modules/usbpd.ko'
   lines.insert(lines.index(target),add)
 return '\n'.join(lines)+'\n'
def main():
 OUT.mkdir(exist_ok=True);LOG.mkdir(exist_ok=True)
 pins=[(BASE/'kernel.Image','kernel'),(BASE/'usb-cascade-repair.img','baseline_image'),(BASE/'initramfs-kcap.cpio','baseline_cpio'),(BASE/'dtb-v3e.dtb','baseline_dtb'),(SRC/'dt/after-base.dtb','after_base'),(SRC/'dt/after-effective.dtb','after_effective'),(SRC/'dt/stock-dtbo-entry-0','stock_dtbo'),(SRC/'kernel/kernel-Module.symvers','kernel_symvers'),(SRC/'kernel/peer-Module.symvers','peer_symvers'),(SRC/'modules/iommu-logger.ko','iommu_logger'),(SRC/'modules/qcom_iommu_util.ko','qcom_iommu_util')]
 for path,key in pins:
  got=shaf(path)
  if got!=EXPECTED[key]:raise RuntimeError(f'{path} pin mismatch {got} != {EXPECTED[key]}')
 subprocess.run([sys.executable,str(TASK/'builder/audit_init_table.py')],check=True)
 subprocess.run([sys.executable,str(TASK/'builder/validate_dt.py')],check=True)
 original,candidate=make_init()
 cmd=[str(CLANG),'--target=aarch64-linux-gnu','-fuse-ld=lld','-nostdlib','-static','-fno-pie','-fno-builtin','-Werror=implicit-function-declaration','-Wl,-e,_start','-Wl,--build-id=none','-O2','-o',str(OUT/'init_kexecfull'),str(OUT/'init_kexecfull.c')]
 env=os.environ.copy();env['TMPDIR']=str(OUT);subprocess.run(cmd,check=True,env=env)
 (OUT/'init-compile-command.txt').write_text(' '.join(cmd)+'\n')
 rows=parse_newc((BASE/'initramfs-kcap.cpio').read_bytes());out=[]
 logger=(SRC/'modules/iommu-logger.ko').read_bytes();util=(SRC/'modules/qcom_iommu_util.ko').read_bytes()
 rootdep=update_deps(next(r['payload'] for r in rows if r['name']=='modules.dep').decode()).encode()
 nesteddep=update_deps(next(r['payload'] for r in rows if r['name']=='modules/modules.dep').decode()).encode()
 ino=max(r['fields'][0] for r in rows)+1
 for r in rows:
  if r['name']=='init':
   out.append(newc_entry('init',(OUT/'init_kexecfull').read_bytes(),r['fields'][1],r['fields'][0]));continue
  if r['name']=='modules/modules.dep':
   out.append(newc_entry('modules/modules.dep',nesteddep,r['fields'][1],r['fields'][0]));continue
  if r['name']=='modules.dep':
   mode=0o100644
   out.append(newc_entry('modules/iommu-logger.ko',logger,mode,ino));ino+=1
   out.append(newc_entry('modules/qcom_iommu_util.ko',util,mode,ino));ino+=1
   out.append(newc_entry('modules.dep',rootdep,r['fields'][1],r['fields'][0]));continue
  out.append(r['raw'])
 cpio=b''.join(out);newrows=parse_newc(cpio)
 names=[r['name'] for r in newrows]
 if names.count('modules/iommu-logger.ko')!=1 or names.count('modules/qcom_iommu_util.ko')!=1 or names.index('modules/iommu-logger.ko')>names.index('modules/qcom_iommu_util.ko'):raise RuntimeError('module insertion/order failure')
 mods={r['name']:r['payload'] for r in newrows if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
 if len(mods)!=34:raise RuntimeError('expected 34 packaged modules')
 if 'modules/arm_smmu.ko' in mods:raise RuntimeError('arm_smmu must not be packaged')
 gz=gzip.compress(cpio,compresslevel=9,mtime=0)
 (OUT/'initramfs-kcap.cpio').write_bytes(cpio);(OUT/'initramfs-kcap.cpio.gz').write_bytes(gz)
 (OUT/'modules.dep').write_bytes(rootdep)
 for name in ('kernel.Image','cmdline.txt','pack_boot.py'):shutil.copy2(BASE/name,OUT/name)
 shutil.copy2(SRC/'dt/after-base.dtb',OUT/'dtb-v3e.dtb')
 cmdline=(OUT/'cmdline.txt').read_text().strip()
 subprocess.run([sys.executable,str(OUT/'pack_boot.py'),str(OUT/'usb-cascade-repair.img'),str(OUT/'kernel.Image'),str(OUT/'initramfs-kcap.cpio.gz'),str(OUT/'dtb-v3e.dtb'),cmdline],check=True,stdout=subprocess.DEVNULL)
 image=(OUT/'usb-cascade-repair.img').read_bytes();boot=read_bootv2(image)
 if boot['kernel_sha256']!=EXPECTED['kernel'] or boot['dtb_sha256']!=EXPECTED['after_base'] or boot['cmdline_sha256']!=EXPECTED['cmdline']:raise RuntimeError('bootv2 readback mismatch')
 (OUT/'bootv2-readback.json').write_text(json.dumps(boot,indent=2,sort_keys=True)+'\n')
 subprocess.run([sys.executable,str(TASK/'builder/audit_module_abi.py'),str(OUT/'initramfs-kcap.cpio.gz'),'--kernel-image',str(OUT/'kernel.Image'),'--kernel-symvers',str(SRC/'kernel/kernel-Module.symvers'),'--peer-symvers',str(SRC/'kernel/peer-Module.symvers'),'--report',str(OUT/'module-abi-audit.json')],check=False,stdout=subprocess.DEVNULL)
 abi=json.loads((OUT/'module-abi-audit.json').read_text())
 strict_abi=bool(abi['all_import_crcs_match'] and abi['module_count']==34 and not abi['mismatches'] and not abi['untracked_imports'])
 # CPIO logical diff: init, two dependency files and exactly two added modules.
 oldnames=[r['name'] for r in rows];changed=[]
 for n in sorted(set(oldnames)&set(names)):
  a=next(r for r in rows if r['name']==n);b=next(r for r in newrows if r['name']==n)
  if (a['fields'][1:],a['payload'])!=(b['fields'][1:],b['payload']):changed.append(n)
 added=[n for n in names if n not in oldnames];removed=[n for n in oldnames if n not in names]
 if sorted(changed)!=sorted(['init','modules.dep','modules/modules.dep']) or sorted(added)!=sorted(['modules/iommu-logger.ko','modules/qcom_iommu_util.ko']) or removed:raise RuntimeError('unexpected CPIO logical diff '+repr((changed,added,removed)))
 diff={'baseline7216_cpio_sha256':EXPECTED['baseline_cpio'],'candidate_cpio_sha256':sha(cpio),'changed_paths':changed,'added_paths':added,'removed_paths':removed,'module_count':34,'ssphy_module_retained_but_not_loaded':shaf(BASE/'initramfs-kcap.cpio')!=sha(cpio),'arm_smmu_packaged':False,'modules_dep_updated':'alphabetical entries plus iommu-logger/qcom_iommu_util; no dependency CRC or module header modification'}
 (OUT/'cpio-entry-diff-summary.json').write_text(json.dumps(diff,indent=2,sort_keys=True)+'\n')
 prov={'image_sha256':sha(image),'kernel_sha256':EXPECTED['kernel'],'dtb_sha256':boot['dtb_sha256'],'cmdline_sha256':boot['cmdline_sha256'],'baseline7216_cpio_sha256':EXPECTED['baseline_cpio'],'candidate_cpio_sha256':sha(cpio),'module_count':34,'abi':{'all_import_crcs_match':abi['all_import_crcs_match'],'total_imports':abi['total_imports'],'mismatches':abi['mismatches'],'untracked_imports':abi['untracked_imports']},'rebuild_command':'python3 /home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129/builder/build_candidate.py','stagea_build_ready':strict_abi,'strict_abi_zero_mismatch_required':True,'strict_abi_passed':strict_abi,'device_operations_performed':False,'runtime_module_load_performed':False,'kernel_or_module_compilation_performed':False,'permitted_private_init_compilation_performed':True}
 (OUT/'build-provenance.json').write_text(json.dumps(prov,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'image_sha256':sha(image),'dtb_sha256':boot['dtb_sha256'],'cpio_sha256':sha(cpio),'modules':34,'abi_imports':abi['total_imports'],'stagea_build_ready':strict_abi,'strict_abi_mismatches':len(abi['mismatches']),'strict_abi_untracked':len(abi['untracked_imports'])},indent=2))
if __name__=='__main__':main()
