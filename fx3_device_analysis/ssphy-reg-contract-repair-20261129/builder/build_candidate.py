#!/usr/bin/env python3
"""Rebuild the private SS-PHY register-contract-repair boot-v2 candidate offline."""
from __future__ import annotations
import difflib,gzip,hashlib,json,os,shutil,struct,subprocess,sys
from pathlib import Path
TASK=Path(__file__).resolve().parents[1]; OUT=TASK/'candidate'; SRC=TASK/'source'; BASE=SRC/'base-candidate'
CLANG=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang')
EXPECTED_KERNEL='0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d'
EXPECTED_BASE_IMAGE='3ff6adc85c7c3d86b0e09b71e4d7f8033f6e2f3cdc35f0805ea1530e7123ec49'
EXPECTED_3FF6_CPIO='c9cfe328111b3ac48df353cf560f6984c36a601b6ce342049529877649639f5a'
EXPECTED_MODULE='a7c0f5db289182e1af1a77619aafe0b9708571c52b240029497bdddd597ded0d'
def sha(b):return hashlib.sha256(b).hexdigest()
def shaf(p):return sha(Path(p).read_bytes())
def parse_newc(data):
 rows=[];off=0
 while off+110<=len(data):
  h=data[off:off+110]
  if h[:6]!=b'070701':raise ValueError(f'bad newc magic at {off}')
  f=[int(h[6+i*8:14+i*8],16) for i in range(13)]; ns,sz=f[11],f[6]; no=off+110
  name=data[no:no+ns-1].decode();po=(no+ns+3)&~3;end=po+sz;nxt=(end+3)&~3
  if ns<1 or nxt>len(data):raise ValueError('truncated newc')
  rows.append({'name':name,'fields':f,'payload':data[po:end],'raw':data[off:nxt]});off=nxt
  if name=='TRAILER!!!':
   if any(data[off:]):raise ValueError('nonzero bytes after trailer')
   return rows
 raise ValueError('missing newc trailer')
def newc_entry(name,payload,mode,ino):
 enc=name.encode()+b'\0';f=[ino,mode,0,1,1,0,len(payload),0,0,0,0,len(enc),0]
 h=b'070701'+b''.join(f'{x:08x}'.encode() for x in f);rec=h+enc;rec+=b'\0'*((-len(rec))&3);rec+=payload;rec+=b'\0'*((-len(rec))&3);return rec
def replace_init(cpio,init):
 rows=parse_newc(cpio);out=[];changes=[]
 for r in rows:
  if r['name']=='init':out.append(newc_entry('init',init,int(r['fields'][1]),int(r['fields'][0])));changes.append({'path':'init','change':'payload replaced'})
  else:out.append(r['raw'])
 return b''.join(out),rows,changes
def read_bootv2(image):
 if image[:8]!=b'ANDROID!':raise ValueError('bad boot magic')
 ks,rs=struct.unpack_from('<I',image,8)[0],struct.unpack_from('<I',image,16)[0];ds=struct.unpack_from('<I',image,1648)[0];page=struct.unpack_from('<I',image,36)[0];ver=struct.unpack_from('<I',image,40)[0]
 if (ver,page)!=(2,4096):raise ValueError('not boot-v2/4096')
 k0=page;r0=k0+((ks+page-1)//page)*page;d0=r0+((rs+page-1)//page)*page
 cmd=image[64:576].split(b'\0',1)[0]+image[608:1632].split(b'\0',1)[0]
 return {'header_version':ver,'page_size':page,'kernel_size':ks,'ramdisk_size':rs,'dtb_size':ds,'kernel_offset':k0,'ramdisk_offset':r0,'dtb_offset':d0,'kernel_sha256':sha(image[k0:k0+ks]),'ramdisk_gzip_sha256':sha(image[r0:r0+rs]),'dtb_sha256':sha(image[d0:d0+ds]),'cmdline':cmd.decode(),'cmdline_sha256':sha(cmd),'kernel_padding_valid':not any(image[k0+ks:r0]),'ramdisk_padding_valid':not any(image[r0+rs:d0])}
def make_init():
 base=(BASE/'init_kexecfull.c').read_text();original=base
 helper=(SRC/'ssphy_dt_gate_core.h').read_text()+'\n'+(SRC/'ssphy_qmp_init_expected.h').read_text()+'\n'+(SRC/'ssphy_runtime.c.inc').read_text();block=(SRC/'ssphy_load_block.c.inc').read_text()
 diag='static void diag(void){';phase='\tklog("FX3ISO: phase=usbpd-pdphy-live-iio-gated; ssphy_generic_phy_redriver_eud_dwc3_loads=0\\n");'
 wrong='\tif(exists("/sys/bus/platform/devices/88eb000.ssphy/driver"))klog("FX3DIAG: 88eb000.ssphy BOUND\\n");else klog("FX3DIAG: 88eb000.ssphy not-bound\\n");'
 dynamic='\t{char device[192] = "", driver[512] = "";ssphy_platform_match("/soc/ssphy@88e8000", device, driver);}'
 if base.count(diag)!=1 or base.count(phase)!=1 or base.count(wrong)!=1 or 'SSPHY-LOAD' in base:raise RuntimeError('baseline init anchors invalid')
 base=base.replace(wrong,dynamic,1).replace(diag,helper+'\n'+diag,1).replace(phase,block,1)
 (OUT/'init_kexecfull.c').write_text(base)
 (OUT/'init_kexecfull.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),base.splitlines(True),fromfile='frozen-baseline-init.c',tofile='ssphy-clock-contract-repair-init.c')))
 return original,base
def slice_between(text,start,end):
 a=text.index(start);b=text.index(end,a);return text[a:b]
def main():
 OUT.mkdir(exist_ok=True)
 if shaf(SRC/'tested-3ff6-baseline/usb-cascade-repair.img')!=EXPECTED_BASE_IMAGE:raise RuntimeError('tested 3ff6 baseline boot image pin mismatch')
 if shaf(BASE/'kernel.Image')!=EXPECTED_KERNEL:raise RuntimeError('kernel pin mismatch')
 if shaf(SRC/'phy-msm-ssusb-qmp.ko')!=EXPECTED_MODULE:raise RuntimeError('SSPHY module pin mismatch')
 if shaf(SRC/'tested-3ff6-baseline/initramfs-kcap.cpio')!=EXPECTED_3FF6_CPIO:raise RuntimeError('tested 3ff6 CPIO pin mismatch')
 subprocess.run([sys.executable,str(TASK/'builder/dtbuild.py')],check=True,stdout=subprocess.DEVNULL)
 subprocess.run([sys.executable,str(TASK/'builder/selfcheck.py')],check=True,stdout=subprocess.DEVNULL)
 original,candidate=make_init()
 cmd=[str(CLANG),'--target=aarch64-linux-gnu','-fuse-ld=lld','-nostdlib','-static','-fno-pie','-fno-builtin','-Werror=implicit-function-declaration','-Wl,-e,_start','-Wl,--build-id=none','-O2','-o',str(OUT/'init_kexecfull'),str(OUT/'init_kexecfull.c')]
 env=os.environ.copy();env['TMPDIR']=str(OUT);subprocess.run(cmd,check=True,env=env)
 (OUT/'init-compile-command.txt').write_text(' '.join(cmd)+'\n')
 ref=(SRC/'tested-3ff6-baseline/initramfs-kcap.cpio').read_bytes();cpio,rows,changes=replace_init(ref,(OUT/'init_kexecfull').read_bytes())
 newrows=parse_newc(cpio)
 if len(rows)!=len(newrows) or [r['name'] for r in rows]!=[r['name'] for r in newrows]:raise RuntimeError('CPIO entry order/count changed')
 logical=[]
 for a,b in zip(rows,newrows):
  if (a['fields'][1:],a['payload'])!=(b['fields'][1:],b['payload']):logical.append(a['name'])
 if logical!=['init']:raise RuntimeError('tested-3ff6 CPIO logical diff is not init-only: '+repr(logical))
 mods={r['name']:r['payload'] for r in newrows if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
 if len(mods)!=32 or mods.get('modules/phy-msm-ssusb-qmp.ko')!=(SRC/'phy-msm-ssusb-qmp.ko').read_bytes():raise RuntimeError('32-module payload mismatch')
 if not any(r['name']=='modules.dep' for r in newrows):raise RuntimeError('modules.dep absent')
 gz=gzip.compress(cpio,compresslevel=9,mtime=0)
 for p,data in [(OUT/'initramfs-kcap.cpio',cpio),(OUT/'initramfs-kcap.cpio.gz',gz)]:p.write_bytes(data)
 dep=next(r['payload'] for r in newrows if r['name']=='modules.dep');(OUT/'modules.dep').write_bytes(dep)
 for name in ('kernel.Image','cmdline.txt','pack_boot.py'):shutil.copy2(BASE/name,OUT/name)
 shutil.copy2(OUT/'dtb-v3e.dtb',OUT/'dtb-v3e.dtb') if False else None
 cmdline=(OUT/'cmdline.txt').read_text().strip();pack=[sys.executable,str(OUT/'pack_boot.py'),str(OUT/'usb-cascade-repair.img'),str(OUT/'kernel.Image'),str(OUT/'initramfs-kcap.cpio.gz'),str(OUT/'dtb-v3e.dtb'),cmdline]
 subprocess.run(pack,check=True)
 image=(OUT/'usb-cascade-repair.img').read_bytes();boot=read_bootv2(image)
 if boot['kernel_sha256']!=EXPECTED_KERNEL or boot['dtb_sha256']!=shaf(OUT/'dtb-v3e.dtb') or boot['cmdline']!=cmdline:raise RuntimeError('bootv2 readback mismatch')
 (OUT/'bootv2-readback.json').write_text(json.dumps(boot,indent=2,sort_keys=True)+'\n')
 subprocess.run([sys.executable,str(TASK/'builder/audit_module_abi.py'),str(OUT/'initramfs-kcap.cpio.gz'),'--kernel-image',str(OUT/'kernel.Image'),'--kernel-symvers',str(SRC/'kernel/kernel-Module.symvers'),'--peer-symvers',str(SRC/'kernel/peer-Module.symvers'),'--report',str(OUT/'module-abi-audit.json')],check=True,stdout=subprocess.DEVNULL)
 abi=json.loads((OUT/'module-abi-audit.json').read_text())
 if not abi['all_import_crcs_match'] or abi['module_count']!=32:raise RuntimeError('strict ABI audit failed')
 subprocess.run([sys.executable,str(TASK/'builder/check_peer_closure.py')],check=True,stdout=subprocess.DEVNULL)
 closure=json.loads((OUT/'module-dependency-closure.json').read_text())
 if closure['module_count']!=32 or sorted(closure['modules'])!=sorted(mods) or any(d not in mods for ds in closure['modules'].values() for d in ds) or not closure.get('independently_recomputed'):raise RuntimeError('independent peer closure does not match module set')
 preservation={
  'iio_14_channel_gate_source_byte_identical':slice_between(original,'static int pdphy_live_iio_gate(void)','static void diag_pdphy_live(void)')==slice_between(candidate,'static int pdphy_live_iio_gate(void)','static void diag_pdphy_live(void)'),
  'pdphy_irq_observer_source_byte_identical':slice_between(original,'static void diag_pdphy_irq_actions(void)','static void diag_usbpd_and_extcon(void)')==slice_between(candidate,'static void diag_pdphy_irq_actions(void)','static void diag_usbpd_and_extcon(void)'),
  'tlmm_real_direction_observer_source_byte_identical':slice_between(original,'static void diag_tlmm_live(void)','static void diag_pmic_gpio(void)')==slice_between(candidate,'static void diag_tlmm_live(void)','static void diag_pmic_gpio(void)'),
  '173_gpio_direction_module_parameters_unchanged':'fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=1000000 fx3_diag_force_input_first=0 fx3_diag_force_input_last=-1 fx3_diag_skip_range_first=0 fx3_diag_skip_range_last=-1 fx3_diag_trace_direction=1' in candidate,
  'correct_ssphy_old_device_name_probe_removed':'88eb000.ssphy' not in candidate,
  'no_manual_clock_regulator_phy_init_in_loader':'clk_prepare_enable' not in candidate and 'reset_control_' not in candidate and 'usb_phy_init=0' in candidate}
 preservation['all_required']=all(preservation.values())
 (OUT/'baseline-preservation-audit.json').write_text(json.dumps(preservation,indent=2,sort_keys=True)+'\n')
 if not preservation['all_required']:raise RuntimeError('baseline preservation failed')
 dtval=json.loads((TASK/'evidence/dt-contract-validation.json').read_text())
 diff={'tested_3ff6_cpio_sha256':EXPECTED_3FF6_CPIO,'candidate_cpio_sha256':sha(cpio),'logical_changed_paths':logical,'modules_dep_byte_identical':next(r['payload'] for r in rows if r['name']=='modules.dep')==dep,'module_set_byte_identical':all(next(x['payload'] for x in newrows if x['name']==n)==b for n,b in {r['name']:r['payload'] for r in rows if r['name'].startswith('modules/') and r['name'].endswith('.ko')}.items()),'module_count':32,'note':'Compared with the tested 3ff6 clock-contract-repair CPIO; only init differs.'}
 (OUT/'cpio-entry-diff-summary.json').write_text(json.dumps(diff,indent=2,sort_keys=True)+'\n')
 prov={'image_sha256':sha(image),'kernel_sha256':EXPECTED_KERNEL,'dtb_sha256':boot['dtb_sha256'],'cmdline_sha256':boot['cmdline_sha256'],'tested_3ff6_cpio_sha256':EXPECTED_3FF6_CPIO,'candidate_cpio_sha256':sha(cpio),'module_count':32,'abi':{'all_import_crcs_match':abi['all_import_crcs_match'],'total_imports':abi['total_imports'],'mismatches':abi['mismatches'],'untracked_imports':abi['untracked_imports']},'dt_contract':dtval['result'],'host_fixture_count':json.loads((TASK/'fixtures/host-selfcheck.json').read_text())['fixture_count'],'rebuild_command':'python3 /home/bruce/kernel_build/fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/build_candidate.py','device_operations_performed':False,'runtime_module_load_performed':False}
 (OUT/'build-provenance.json').write_text(json.dumps(prov,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'image_sha256':sha(image),'dtb_sha256':boot['dtb_sha256'],'cpio_sha256':sha(cpio),'modules':32,'abi_imports':abi['total_imports']},indent=2))
if __name__=='__main__':main()
