#!/usr/bin/env python3
"""Offline reproducible build of the SCM-readiness S0 boot-v2 candidate."""
from __future__ import annotations
import difflib,gzip,hashlib,json,os,shutil,struct,subprocess,sys
from pathlib import Path
TASK=Path(__file__).resolve().parents[1];OUT=TASK/'candidate';SRC=TASK/'source';BASE=SRC/'tested-7216-baseline';EV=TASK/'evidence'
CLANG=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang')
PINS={
 'kernel.Image':'0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d',
 'dtb-v3e.dtb':'2800295f7065db99cca0e1f5daa044bdaab60b0fc126105b3987c6040111381f',
 'cmdline.txt':'91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
 'initramfs-kcap.cpio':'3276fd813f7f994b142b7d4142555b5cab6153483c4ef4afcc0bf0f5399b2c4e',
 'usb-cascade-repair.img':'7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9',
 'init_kexecfull.c':'b9ebb4eedaceab9a4f609d462602849f4a50478852f7cc1124982fc3d257ab7d',
}
SCM_SHA='8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445'
ORIGINAL_SCM_SHA='7a6588626482ed11dd8475074febecec3fe304437d3cd26d0bc83f04494d34b1'
SCM_PARAMS='download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1'

def sha(b):return hashlib.sha256(b).hexdigest()
def shaf(p):return sha(Path(p).read_bytes())
def parse_newc(data):
 rows=[];off=0
 while off+110<=len(data):
  h=data[off:off+110]
  if h[:6]!=b'070701':raise ValueError(f'bad newc magic at {off}')
  f=[int(h[6+i*8:14+i*8],16) for i in range(13)];ns,sz=f[11],f[6];no=off+110
  name=data[no:no+ns-1].decode();po=(no+ns+3)&~3;end=po+sz;nxt=(end+3)&~3
  rows.append({'name':name,'fields':f,'payload':data[po:end],'raw':data[off:nxt]});off=nxt
  if name=='TRAILER!!!':
   if any(data[off:]):raise ValueError('nonzero bytes after trailer')
   return rows
 raise ValueError('missing trailer')
def newc_entry(name,payload,mode,ino):
 enc=name.encode()+b'\0';f=[ino,mode,0,1,1,0,len(payload),0,0,0,0,len(enc),0]
 h=b'070701'+b''.join(f'{x:08x}'.encode() for x in f);rec=h+enc;rec+=b'\0'*((-len(rec))&3);rec+=payload;rec+=b'\0'*((-len(rec))&3);return rec
def replace_entries(cpio,repl):
 rows=parse_newc(cpio);out=[]
 for r in rows:
  if r['name'] in repl:out.append(newc_entry(r['name'],repl[r['name']],int(r['fields'][1]),int(r['fields'][0])))
  else:out.append(r['raw'])
 return b''.join(out),rows,parse_newc(b''.join(out))
def read_bootv2(image):
 if image[:8]!=b'ANDROID!':raise ValueError('bad boot magic')
 ks,rs=struct.unpack_from('<I',image,8)[0],struct.unpack_from('<I',image,16)[0];ds=struct.unpack_from('<I',image,1648)[0];page=struct.unpack_from('<I',image,36)[0];ver=struct.unpack_from('<I',image,40)[0]
 if (ver,page)!=(2,4096):raise ValueError('not boot-v2/4096')
 k0=page;r0=k0+((ks+page-1)//page)*page;d0=r0+((rs+page-1)//page)*page
 cmd=image[64:576].split(b'\0',1)[0]+image[608:1632].split(b'\0',1)[0]
 return {'header_version':ver,'page_size':page,'kernel_size':ks,'ramdisk_size':rs,'dtb_size':ds,'kernel_offset':k0,'ramdisk_offset':r0,'dtb_offset':d0,'kernel_sha256':sha(image[k0:k0+ks]),'ramdisk_gzip_sha256':sha(image[r0:r0+rs]),'dtb_sha256':sha(image[d0:d0+ds]),'cmdline':cmd.decode(),'cmdline_sha256':sha(cmd),'kernel_padding_valid':not any(image[k0+ks:r0]),'ramdisk_padding_valid':not any(image[r0+rs:d0])}
def make_init():
 original=(BASE/'init_kexecfull.c').read_text();text=original
 inc=(SRC/'scm_runtime.c.inc').read_text()
 anchor='static int str_eq(const char *a,const char *b){int i=0;while(a[i]&&b[i]&&a[i]==b[i])i++;return !a[i]&&!b[i];}\n'
 if text.count(anchor)!=1:raise RuntimeError('str_eq insertion anchor missing')
 text=text.replace(anchor,anchor+inc+'\n',1)
 qline='\tloadrep("/modules/qcom-scm.ko");'
 qrepl='''\tif(!scm_runtime_dt_gate()){
\t\tklog("FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=runtime_dt_gate_failed capture_preserved=1\\n");
\t\tscm_failure_prepare_capture();
\t\tgoto scm_capture_and_handoff;
\t}
\t{
\t\tlong scm_rc=loadrep_scm_once("/modules/qcom-scm.ko","download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1");
\t\tif(scm_rc<0){
\t\t\tklog("FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=module_load_negative capture_preserved=1\\n");
\t\t\tscm_failure_prepare_capture();
\t\t\tgoto scm_capture_and_handoff;
\t\t}
\t\tif(!scm_postload_gate()){
\t\t\tklog("FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=postload_binding_or_params_failed capture_preserved=1\\n");
\t\t\tscm_failure_prepare_capture();
\t\t\tgoto scm_capture_and_handoff;
\t\t}
\t\tdiag_scm_live("postload");
\t}'''
 if text.count(qline)!=1:raise RuntimeError('qcom-scm load anchor count != 1')
 text=text.replace(qline,qrepl,1)
 start='\t/* Observe the PDPHY binding and all seven original IRQ rows before SSPHY. */'
 end='\tklog("FX3ISO: phase=ssphy-reg-contract-repaired-after-pdphy-irq-observation; pdphy_iio_gate_preserved=1 eud_dwc3_redriver_generic_phy_iommu_ufs_loads=0 usb_phy_init=0\\n");'
 if text.count(start)!=1 or text.count(end)!=1:raise RuntimeError('SSPHY block anchors invalid')
 a=text.index(start);b=text.index(end,a)
 replacement='''\t/* SCM S0 keeps the packaged SSPHY payload but never loads it.  Preserve
\t * read-only PDPHY observation; no PHY init, controller, role switch or EUD. */
\tdiag_pdphy_live();
\tdiag_pdphy_irq_actions();
\tklog("FX3DIAG: SSPHY-LOAD skipped=1 reason=scm_s0_provider_only_excluded packaged_not_loaded=1\\n");
'''
 text=text[:a]+replacement+text[b:]
 oldphase=end
 newphase='\tklog("FX3ISO: phase=scm-readiness-s0-generic-provider; ssphy_load_removed=1 pdphy_baseline_retained=1 eud_dwc3_redriver_generic_phy_iommu_ufs_loads=0 usb_phy_init=0\\n");'
 if text.count(oldphase)!=1:raise RuntimeError('phase anchor missing')
 text=text.replace(oldphase,newphase,1)
 wait='\t/* wait for deferred probe retries + all error output to hit console */'
 label='scm_capture_and_handoff:\n\tklog("FX3SCM: phase=capture_and_handoff reader_handoff_not_smc_health_proof=1\\n");\n'
 if text.count(wait)!=1:raise RuntimeError('capture label anchor missing')
 text=text.replace(wait,label+wait,1)
 diagbegin='\tklog("FX3DIAG: begin\\n");'
 if text.count(diagbegin)!=1:raise RuntimeError('diag begin anchor missing')
 text=text.replace(diagbegin,diagbegin+'\n\tdiag_scm_live("final_diag");',1)
 kexecrc='\t\tlog_iso_num("FX3ISO: kexec_file_load_rc=",r);'
 if text.count(kexecrc)!=1:raise RuntimeError('kexec rc anchor missing')
 text=text.replace(kexecrc,kexecrc+'\n\t\tdiag_scm_live("pre_kexec");',1)
 if text.count('loadrep_scm_once("/modules/qcom-scm.ko"')!=1:raise RuntimeError('qcom-scm load is not exactly once')
 if 'loadrep("/modules/phy-msm-ssusb-qmp.ko")' in text:raise RuntimeError('SSPHY load still present')
 (OUT/'init_kexecfull.c').write_text(text)
 (OUT/'init_kexecfull.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),text.splitlines(True),fromfile='tested-7216-init.c',tofile='scm-readiness-s0-init.c')))
 return original,text
def compare_cpio(rows,newrows):
 if len(rows)!=len(newrows) or [r['name'] for r in rows]!=[r['name'] for r in newrows]:raise RuntimeError('CPIO entry order/count changed')
 logical=[]
 for a,b in zip(rows,newrows):
  if (a['fields'][1:],a['payload'])!=(b['fields'][1:],b['payload']):logical.append(a['name'])
 return logical
def main():
 OUT.mkdir(exist_ok=True);EV.mkdir(exist_ok=True)
 for f,h in PINS.items():
  if shaf(BASE/f)!=h:raise RuntimeError(f'7216 input pin mismatch: {f}')
 if shaf(SRC/'scm-v2/qcom-scm-diag.ko')!=SCM_SHA:raise RuntimeError('v2 SCM module pin mismatch')
 subprocess.run([sys.executable,str(TASK/'builder/dtbuild.py')],check=True)
 original,text=make_init()
 cmd=[str(CLANG),'--target=aarch64-linux-gnu','-fuse-ld=lld','-nostdlib','-static','-fno-pie','-fno-builtin','-Werror=implicit-function-declaration','-Wl,-e,_start','-Wl,--build-id=none','-O2','-o',str(OUT/'init_kexecfull'),str(OUT/'init_kexecfull.c')]
 env=os.environ.copy();env['TMPDIR']=str(OUT);subprocess.run(cmd,check=True,env=env)
 (OUT/'init-compile-command.txt').write_text(' '.join(cmd)+'\n')
 basecpio=(BASE/'initramfs-kcap.cpio').read_bytes();scm=(SRC/'scm-v2/qcom-scm-diag.ko').read_bytes()
 cpio,rows,newrows=replace_entries(basecpio,{'init':(OUT/'init_kexecfull').read_bytes(),'modules/qcom-scm.ko':scm})
 logical=compare_cpio(rows,newrows)
 if logical!=['init','modules/qcom-scm.ko'] and logical!=['modules/qcom-scm.ko','init']:
  raise RuntimeError('CPIO logical diff mismatch: '+repr(logical))
 mods={r['name']:r['payload'] for r in newrows if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
 if len(mods)!=32:raise RuntimeError('module count != 32')
 if sha(mods['modules/qcom-scm.ko'])!=SCM_SHA:raise RuntimeError('packaged SCM payload mismatch')
 if sha((dict((r['name'],r['payload']) for r in rows))['modules/qcom-scm.ko'])!=ORIGINAL_SCM_SHA:raise RuntimeError('original SCM baseline pin mismatch')
 gz=gzip.compress(cpio,compresslevel=9,mtime=0)
 (OUT/'initramfs-kcap.cpio').write_bytes(cpio);(OUT/'initramfs-kcap.cpio.gz').write_bytes(gz)
 dep=next(r['payload'] for r in newrows if r['name']=='modules.dep');(OUT/'modules.dep').write_bytes(dep)
 for name in ('kernel.Image','cmdline.txt','pack_boot.py'):shutil.copy2(BASE/name,OUT/name)
 cmdline=(OUT/'cmdline.txt').read_text().strip();pack=[sys.executable,str(OUT/'pack_boot.py'),str(OUT/'usb-cascade-repair.img'),str(OUT/'kernel.Image'),str(OUT/'initramfs-kcap.cpio.gz'),str(OUT/'dtb-v3e.dtb'),cmdline]
 subprocess.run(pack,check=True)
 image=(OUT/'usb-cascade-repair.img').read_bytes();boot=read_bootv2(image)
 if boot['kernel_sha256']!=PINS['kernel.Image'] or boot['dtb_sha256']!=shaf(OUT/'dtb-v3e.dtb') or boot['cmdline']!=cmdline:raise RuntimeError('bootv2 readback mismatch')
 (OUT/'bootv2-readback.json').write_text(json.dumps(boot,indent=2,sort_keys=True)+'\n')
 diff={'tested_7216_cpio_sha256':PINS['initramfs-kcap.cpio'],'candidate_cpio_sha256':sha(cpio),'candidate_cpio_gzip_sha256':sha(gz),'logical_changed_paths':sorted(logical),'module_count':32,'ssphy_payload_retained_but_not_loaded':sha(mods['modules/phy-msm-ssusb-qmp.ko']),'scm_payload_replaced':{'old_sha256':ORIGINAL_SCM_SHA,'new_sha256':SCM_SHA,'cpio_path':'modules/qcom-scm.ko'},'reader_rkernel_sha256':sha(next(r['payload'] for r in newrows if r['name']=='rkernel')),'reader_rinitrd_sha256':sha(next(r['payload'] for r in newrows if r['name']=='rinitrd')),'modules_dep_byte_identical':dep==next(r['payload'] for r in rows if r['name']=='modules.dep')}
 (OUT/'cpio-entry-diff-summary.json').write_text(json.dumps(diff,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'image_sha256':sha(image),'dtb_sha256':boot['dtb_sha256'],'cpio_sha256':sha(cpio),'logical_changed_paths':sorted(logical)},indent=2))
if __name__=='__main__':main()
