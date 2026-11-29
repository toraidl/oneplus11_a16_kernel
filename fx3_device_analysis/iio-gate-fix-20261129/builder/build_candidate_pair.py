#!/usr/bin/env python3
"""Build paired read-only provider/SMB5 diagnostic arms on the tested TLMM-mask baseline."""
from __future__ import annotations
import argparse, difflib, gzip, hashlib, importlib.util, json, os, shutil, struct, subprocess, sys
from pathlib import Path
sys.dont_write_bytecode = True
TASK=Path(__file__).resolve().parents[1]
ROOT=TASK.parents[1]
INPUT=TASK/'source/input'
BASE=INPUT/'mask-baseline'
ADD=INPUT/'additional-modules'
ABI=INPUT/'abi'
BUILD=TASK/'builder'
CLANG=ROOT/'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang'
BASE_EXPECTED={
 'usb-cascade-repair.img':'1252592f80763139669056d49983f2a8fd28df03b27fcd96743b5baeac76af74',
 'kernel.Image':'0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d',
 'dtb-v3e.dtb':'0839955a245bb45e3210814833c818c230b1c372bea2daf37c0fccdd075b40db',
 'cmdline.txt':'91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
 'initramfs-kcap.cpio':'408ba6dd863303be0d91d0f70b139ff1717c463faf0fbf16e3764229072ed31c',
 'kernel-Module.symvers':'b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f',
 'peer-Module.symvers':'925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae',
}
ADDED=('rtc-pm8xxx.ko','qcom-vadc-common.ko','qcom-spmi-adc5.ko','qpnp-smb5-main.ko')
FORBIDDEN=('ufs','writer','usb-pd','pdphy','phy','redriver','eud','dwc3')

def sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def shafile(p:Path)->str:return sha(p.read_bytes())
def parse_newc(data:bytes):
 recs=[]; off=0
 while off+110<=len(data):
  h=data[off:off+110]
  if h[:6]!=b'070701':raise ValueError(f'bad newc magic at {off}')
  f=[int(h[6+i*8:14+i*8],16) for i in range(13)]; size,namesz=f[6],f[11]
  no=off+110; name=data[no:no+namesz-1].decode(); po=(no+namesz+3)&~3; end=po+size; nxt=(end+3)&~3
  if namesz<1 or nxt>len(data):raise ValueError('truncated CPIO record')
  recs.append({'name':name,'fields':f,'payload':data[po:end],'raw':data[off:nxt]}); off=nxt
  if name=='TRAILER!!!':
   if any(data[off:]):raise ValueError('nonzero bytes after CPIO trailer')
   return recs
 raise ValueError('missing CPIO trailer')
def p4(b):return b+b'\0'*((-len(b))%4)
def newc(name,payload,mode=0o100644):
 f=[0,mode,0,0,1,0,len(payload),0,0,0,0,len(name.encode())+1,0]
 return p4(('070701'+''.join(f'{x:08x}' for x in f)).encode()+name.encode()+b'\0')+p4(payload)
def replace(rec,payload):
 f=list(rec['fields']);f[6]=len(payload);h=('070701'+''.join(f'{x:08x}' for x in f)).encode()
 return p4(h+rec['name'].encode()+b'\0')+p4(payload)
def verify_boot(image,kernel,ramdisk_gz,dtb,cmdline):
 if image[:8]!=b'ANDROID!':raise ValueError('invalid boot image magic')
 ksize=struct.unpack_from('<I',image,8)[0];rsize=struct.unpack_from('<I',image,16)[0];page=struct.unpack_from('<I',image,36)[0];ver=struct.unpack_from('<I',image,40)[0];hsize=struct.unpack_from('<I',image,1644)[0];dsize=struct.unpack_from('<I',image,1648)[0]
 if (page,ver,hsize,dsize,ksize,rsize)!=(4096,2,1660,len(dtb),len(kernel),len(ramdisk_gz)):raise ValueError('boot-v2 header/input geometry mismatch')
 ks=page;rs=ks+((ksize+page-1)//page)*page;ds=rs+((rsize+page-1)//page)*page
 if image[ks:ks+ksize]!=kernel or image[rs:rs+rsize]!=ramdisk_gz or image[ds:ds+dsize]!=dtb:raise ValueError('boot-v2 component readback mismatch')
 if image[64:576].split(b'\0',1)[0]+image[608:1632].split(b'\0',1)[0]!=cmdline:raise ValueError('boot-v2 cmdline readback mismatch')
 return {'header_version':ver,'page_size':page,'kernel_bytes':ksize,'ramdisk_bytes':rsize,'dtb_bytes':dsize,'cmdline_bytes':len(cmdline),'component_readback':'PASS'}
def get_helper_block():
 ref=(INPUT/'reference/v3-init-provider-diagnostics.c').read_text()
 start=ref.index('static int byte_contains(');end=ref.index('static void diag(void){',start)
 block=ref[start:end]
 # The historical helper source logged its hard-coded channel reference as if it were a metadata result.
 block=block.replace('FX3DIAG: ADC5-CHANNEL-META name=', 'FX3DIAG: ADC5-CHANNEL-REFERENCE-STATIC name=')
 block=block.replace('required_channels=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp', 'required_channels_reference=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp')
 old='''\tadc=adc5_find(adcdev,sizeof(adcdev));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: ADC5-LIVE provider_iio_bound=");p=addstr(line,p,sizeof(line),adc?"1":"0");
\tif(adc){'''
 new='''\tadc=adc5_find(adcdev,sizeof(adcdev));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: ADC5-LIVE provider_iio_bound=");p=addstr(line,p,sizeof(line),adc?"1":"0");
\tp=addfile(line,p,sizeof(line)," smb5_io_channel_names=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5/io-channel-names",1);
\tp=addstr(line,p,sizeof(line)," required_channels_reference=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp");
\tif(adc){'''
 if block.count(old)!=1:raise ValueError('ADC live logging insertion anchor is not unique')
 block=block.replace(old,new,1)
 for duplicate in (
  '\n\t\tp=addfile(line,p,sizeof(line)," smb5_io_channel_names=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5/io-channel-names",1);',
  '\n\t\tp=addstr(line,p,sizeof(line)," required_channels_reference=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp");',
 ):
  if block.count(duplicate)!=1:raise ValueError('duplicate provider-gated SMB5 channel metadata not found uniquely')
  block=block.replace(duplicate,'',1)
 return block

def build_init(base_source:str, smb5:bool):
 src=base_source
 exact='loadrep_params("/modules/pinctrl-msm.ko", "fx3_diag_skip_direction=-1 fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=1000000 fx3_diag_force_input_first=0 fx3_diag_force_input_last=-1 fx3_diag_skip_range_first=0 fx3_diag_skip_range_last=-1 fx3_diag_trace_direction=1");'
 if src.count(exact)!=1:raise ValueError('tested mask baseline TLMM parameter invocation changed')
 if any(x in src for x in ('fx3_diag_real_direction_last=22','fx3_diag_force_input_first=23','fx3_diag_force_input_last=45')):raise ValueError('stale v30h directional coverage detected')
 if src.count('loadrep("/modules/qcom-spmi-pmic.ko");')!=1 or src.count('loadrep("/modules/pinctrl-kona.ko");')!=1:raise ValueError('baseline module-load anchors changed')
 if src.count('static void diag(void){')!=1 or src.count('\tdiag_spmi();')!=1:raise ValueError('baseline diagnostic anchors changed')
 if src.count('klog("FX3DIAG: init-alive\\n");')!=1:raise ValueError('baseline init marker changed')
 src=src.replace('static void diag(void){', get_helper_block()+r'''
static void diag_tlmm_reserved_ranges_live(void){
 char line[512];int p=0;line[0]=0;
 p=addstr(line,p,sizeof(line),"FX3DIAG: TLMM-RESERVED-RANGES-LIVE source=sysfs gpio-reserved-ranges_hex=");
 p=addfile(line,p,sizeof(line),"","/sys/firmware/devicetree/base/soc/pinctrl@f000000/gpio-reserved-ranges",2);
 if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
}
static void diag(void){''',1)
 src=src.replace('\tloadrep("/modules/qcom-spmi-pmic.ko");','\tloadrep("/modules/qcom-spmi-pmic.ko");\n\tloadrep("/modules/rtc-pm8xxx.ko");\n\tloadrep("/modules/qcom-vadc-common.ko");\n\tloadrep("/modules/qcom-spmi-adc5.ko");',1)
 src=src.replace('\tdiag_spmi();','\tdiag_spmi();\n\tdiag_tlmm_reserved_ranges_live();\n\tdiag_adc5_nodes();\n\tdiag_rtc_adc();',1)
 src=src.replace('klog("FX3DIAG: init-alive\\n");','klog("FX3DIAG: init-alive\\n");\n\tklog("FX3DIAG: DIAGNOSTIC_ONLY standard-mask baseline; read-only TLMM direction trace; no GPIO direction writes\\n");',1)
 anchor='\tloadrep("/modules/pinctrl-kona.ko");'
 tail='''\n\t/* Wait briefly for the RTC/alarmtimer and exact SID2 ADC5 provider before the SMB5 consumer gate. */
\t{int retry;char rp[512],ap[512];for(retry=0;retry<12;retry++){if(rtc_alarmtimer_selected(rp,sizeof(rp))&&adc5_find(ap,sizeof(ap)))break;nsleep(1);}}
'''
 if smb5: tail+='\tloadrep("/modules/qpnp-smb5-main.ko");'
 else: tail+='\tklog("FX3DIAG: PROVIDER_ONLY smb5_load=0\\n");'
 if src.count(anchor)!=1:raise ValueError('Kona load anchor changed')
 src=src.replace(anchor,anchor+tail,1)
 if not smb5 and 'loadrep("/modules/qpnp-smb5-main.ko");' in src:raise ValueError('provider-only arm unexpectedly loads SMB5')
 if smb5 and src.count('loadrep("/modules/qpnp-smb5-main.ko");')!=1:raise ValueError('SMB5 arm must have exactly one consumer module load')
 return src

def get_auditor():
 original=(TASK/'source/tools/audit_module_abi.original.py').read_text()
 old='with tempfile.TemporaryDirectory(prefix="fx3-module-abi-") as temp_dir:'
 new='with tempfile.TemporaryDirectory(prefix="fx3-module-abi-", dir=Path(__file__).resolve().parent / ".audit-tmp") as temp_dir:'
 if original.count(old)!=1:raise ValueError('ABI auditor scratch rule changed')
 (BUILD/'.audit-tmp').mkdir(parents=True,exist_ok=True)
 path=BUILD/'audit_module_abi.py';path.write_text(original.replace(old,new))
 spec=importlib.util.spec_from_file_location('audit_module_abi',path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

def modules_dep(modules):
 names={Path(n).name for n in modules};lines=[];report={};tmp=BUILD/'.modinfo'
 if tmp.exists():shutil.rmtree(tmp)
 tmp.mkdir(parents=True)
 for name,data in sorted(modules.items()):
  p=tmp/Path(name).name;p.write_bytes(data)
  r=subprocess.run(['modinfo','-F','depends',str(p)],capture_output=True,text=True)
  if r.returncode:raise RuntimeError(f'modinfo failed for {name}: {r.stderr.strip()}')
  deps=[x.strip()+'.ko' for x in r.stdout.strip().split(',') if x.strip()]
  missing=sorted(set(deps)-names)
  if missing:raise ValueError(f'{name} requires missing modules {missing}')
  paths=['modules/'+d for d in deps];lines.append(name+':'+((' '+' '.join(paths)) if paths else '')+'\n');report[name]={'modinfo_depends':deps,'resolved_paths':paths}
 shutil.rmtree(tmp)
 return ''.join(lines).encode(),report

def manifest(directory):
 rows=[]
 for p in sorted(x for x in directory.rglob('*') if x.is_file() and x.name!='SHA256SUMS.txt'):
  rows.append(f'{shafile(p)}  {p.relative_to(directory)}')
 (directory/'SHA256SUMS.txt').write_text('\n'.join(rows)+'\n')
 return rows

def build_arm(name,smb5,force=False):
 out=TASK/'candidates'/name
 if out.exists() and any(out.iterdir()):
  if not force:raise SystemExit(f'output exists; use --force: {out}')
  shutil.rmtree(out)
 out.mkdir(parents=True,exist_ok=True)
 base_cpio=(BASE/'initramfs-kcap.cpio').read_bytes();records=parse_newc(base_cpio);rmap={r['name']:r for r in records}
 if len(rmap)!=len(records):raise ValueError('duplicate CPIO names')
 base_source=(BASE/'init_kexecfull.c').read_text();updated=build_init(base_source,smb5)
 compiler=subprocess.run([str(CLANG),'--version'],capture_output=True,text=True,check=True).stdout.splitlines()[0]
 initc=out/'init_kexecfull.c';initc.write_text(updated);initbin=out/'init_kexecfull'
 cmd=[str(CLANG),'--target=aarch64-linux-gnu','-fuse-ld=lld','-nostdlib','-static','-fno-pie','-fno-builtin','-Wl,-e,_start','-Wl,--build-id=none','-O2','-o',str(initbin),str(initc)]
 tmp=BUILD/'.tmp';tmp.mkdir(exist_ok=True);env=os.environ.copy();env['TMPDIR']=str(tmp)
 subprocess.run(cmd,check=True,cwd=TASK,env=env)
 (out/'init-compile-command.txt').write_text(' '.join(cmd)+'\n')
 (out/'init_kexecfull.patch').write_text('\n'.join(difflib.unified_diff(base_source.splitlines(),updated.splitlines(),fromfile='mask-baseline/init_kexecfull.c',tofile=f'{name}/init_kexecfull.c',lineterm=''))+'\n')
 modules={r['name']:r['payload'] for r in records if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
 add_src={n:(ADD/'qpnp-smb5-main.original.ko' if n=='qpnp-smb5-main.ko' else ADD/n) for n in ADDED}
 # Patch only the reviewed fixed-width SMB5 compatible match field.
 patch_path=TASK/'source/tools/patch_qpnp_smb5_match.py';spec=importlib.util.spec_from_file_location('smb5match',patch_path);patcher=importlib.util.module_from_spec(spec);spec.loader.exec_module(patcher)
 original_smb5=add_src['qpnp-smb5-main.ko'].read_bytes();patched,offset=patcher.patch(original_smb5)
 (out/'qpnp-smb5-main.patched.ko').write_bytes(patched);add_src['qpnp-smb5-main.ko']=None
 for n,p in add_src.items():
  key='modules/'+n
  if key in rmap:raise ValueError(f'addition already in CPIO: {key}')
  modules['modules/'+n]=patched if n=='qpnp-smb5-main.ko' else p.read_bytes()
 dep,dep_report=modules_dep(modules);replacements={'init':initbin.read_bytes()};additions={}
 if 'modules/modules.dep' in rmap:replacements['modules/modules.dep']=dep
 else:additions['modules/modules.dep']=dep
 for n in ADDED:additions['modules/'+n]=modules['modules/'+n]
 parts=[]
 for r in records:
  if r['name']=='TRAILER!!!':
   for n,p in additions.items():parts.append(newc(n,p))
   parts.append(r['raw'])
  elif r['name'] in replacements:parts.append(replace(r,replacements[r['name']]))
  else:parts.append(r['raw'])
 raw=b''.join(parts);gz=gzip.compress(raw,compresslevel=9,mtime=0)
 (out/'initramfs-kcap.cpio').write_bytes(raw);(out/'initramfs-kcap.cpio.gz').write_bytes(gz)
 nr=parse_newc(raw);nmap={r['name']:r for r in nr}
 if len(nmap)-1!=len(rmap)-1+len(additions):raise ValueError('CPIO entry count mismatch')
 rows=[]
 for key in sorted(set(rmap)|set(nmap)):
  a=rmap.get(key);b=nmap.get(key);p0=a['payload'] if a else None;p1=b['payload'] if b else None
  status='ADDED' if a is None else 'REMOVED' if b is None else 'UNCHANGED' if p0==p1 and a['fields']==b['fields'] else 'CHANGED'
  rows.append({'path':key,'status':status,'baseline_payload_sha256':sha(p0) if p0 is not None else None,'candidate_payload_sha256':sha(p1) if p1 is not None else None,'baseline_size':len(p0) if p0 is not None else None,'candidate_size':len(p1) if p1 is not None else None,'baseline_newc_fields':a['fields'] if a else None,'candidate_newc_fields':b['fields'] if b else None,'metadata_changed':bool(a and b and a['fields']!=b['fields'])})
 actual_changed={x['path'] for x in rows if x['status']=='CHANGED'};actual_added={x['path'] for x in rows if x['status']=='ADDED'}
 expected_changed={'init'}|({'modules/modules.dep'} if 'modules/modules.dep' in rmap else set())
 expected_added=set(additions)
 if actual_changed!=expected_changed or actual_added!=expected_added or any(x['status']=='REMOVED' for x in rows):raise ValueError(f'unexpected baseline CPIO delta: changed={actual_changed} added={actual_added}')
 (out/'cpio-entry-diff.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
 (out/'cpio-entry-diff.txt').write_text('Provenance: tested standard-mask CPIO to candidate; includes payload SHA-256, size, all 13 newc fields and metadata-change flag.\n'+f'baseline_entries={len(rmap)-1} candidate_entries={len(nmap)-1}\nchanged={sorted(actual_changed)} added={sorted(actual_added)}\n'+'\n'.join(f"{x['status']:9} {x['path']} payload={x['baseline_payload_sha256']} -> {x['candidate_payload_sha256']} metadata_changed={x['metadata_changed']}" for x in rows)+'\n')
 count=sum(1 for n in nmap if n.startswith('modules/') and n.endswith('.ko'))
 if count!=28:raise ValueError(f'expected 28 packaged modules; found {count}')
 for modname in ('qcom-pdc.ko','pinctrl-msm.ko','pinctrl-kona.ko'):
  key='modules/'+modname
  if key not in nmap or nmap[key]['payload']!=rmap[key]['payload']:raise ValueError(f'{key} changed from mask baseline')
 for key in ('rkernel','rinitrd'):
  if nmap[key]['payload']!=rmap[key]['payload']:raise ValueError(f'{key} reader payload changed')
 lowered='\n'.join(updated.splitlines()).lower()
 for line in updated.splitlines():
  if 'loadrep(' in line or 'loadrep_params(' in line:
   if any(x in line.lower() for x in FORBIDDEN):raise ValueError('forbidden descendant module load reference: '+line.strip())
 if smb5 and updated.count('loadrep("/modules/qpnp-smb5-main.ko");')!=1:raise ValueError('SMB5 should be loaded once')
 if not smb5 and 'PROVIDER_ONLY smb5_load=0' not in updated:raise ValueError('missing provider-only explicit marker')
 auditmod=get_auditor();packmods={n:r['payload'] for n,r in nmap.items() if n.startswith('modules/') and n.endswith('.ko')}
 audit=auditmod.audit_module_versions(packmods,ABI/'kernel-Module.symvers',ABI/'peer-Module.symvers',BASE_EXPECTED['kernel.Image'])
 (out/'module-abi-audit.json').write_text(json.dumps(audit,indent=2,sort_keys=True)+'\n')
 if not audit.get('all_import_crcs_match') or audit.get('mismatches') or audit.get('untracked_imports'):raise ValueError('package-derived ABI audit failed')
 if audit.get('total_imports')!=1261:raise ValueError(f"expected 1261 imports; got {audit.get('total_imports')}")
 (out/'modules.dep').write_bytes(dep)
 (out/'module-dependencies.json').write_text(json.dumps({'source':'modinfo over every actual module payload in final CPIO','module_count':count,'entries':dep_report,'module_load_gates':{'provider_arm':['rtc-pm8xxx.ko','qcom-vadc-common.ko','qcom-spmi-adc5.ko','explicit PROVIDER_ONLY marker; no SMB5 load'],'SMB5_arm':['rtc-pm8xxx.ko','qcom-vadc-common.ko','qcom-spmi-adc5.ko','one qpnp-smb5-main.ko load']},'forbidden_module_families_absent':list(FORBIDDEN)},indent=2,sort_keys=True)+'\n')
 cmdline=(BASE/'cmdline.txt').read_bytes().rstrip(b'\n');kernel=(BASE/'kernel.Image').read_bytes();dtb=(BASE/'dtb-v3e.dtb').read_bytes()
 for component_name,data in [('kernel.Image',kernel),('dtb-v3e.dtb',dtb)]:shutil.copy2(BASE/component_name,out/component_name)
 shutil.copy2(BASE/'cmdline.txt',out/'cmdline.txt');shutil.copy2(TASK/'source/input/mask-baseline/pack_boot.py',out/'pack_boot.py')
 img=out/'usb-cascade-repair.img';subprocess.run([sys.executable,str(out/'pack_boot.py'),str(img),str(BASE/'kernel.Image'),str(out/'initramfs-kcap.cpio.gz'),str(BASE/'dtb-v3e.dtb'),cmdline.decode('ascii')],check=True,cwd=TASK)
 br=verify_boot(img.read_bytes(),kernel,gz,dtb,cmdline);(out/'bootv2-readback.json').write_text(json.dumps(br,indent=2,sort_keys=True)+'\n')
 (out/'smb5-match-patch.json').write_text(json.dumps({'original_sha256':sha(original_smb5),'patched_sha256':sha(patched),'patched_field_file_offset':f'0x{offset:x}','added_compatible':'qcom,qpnp-smb5','other_module_bytes_changed':'none outside reviewed fixed-width compatible field'},indent=2)+'\n')
 (out/'build-provenance.json').write_text(json.dumps({'candidate':'DIAGNOSTIC_ONLY; '+('SMB5 consumer arm' if smb5 else 'provider-only control arm'),'baseline':'the device-tested standard gpio-reserved-ranges candidate; exact CPIO and extracted boot-v2 components frozen under source/input/mask-baseline','baseline_image_sha256':BASE_EXPECTED['usb-cascade-repair.img'],'baseline_cpio_sha256':BASE_EXPECTED['initramfs-kcap.cpio'],'clang_version':compiler,'init_compile_command':cmd,'kernel_sha256':sha(kernel),'dtb_sha256':sha(dtb),'cmdline_sha256':sha(cmdline),'newc_count':count,'imports':audit['total_imports'],'tlmm_parameters_exact_from_tested_mask_init':'fx3_diag_skip_direction=-1 fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=1000000 fx3_diag_force_input_first=0 fx3_diag_force_input_last=-1 fx3_diag_skip_range_first=0 fx3_diag_skip_range_last=-1 fx3_diag_trace_direction=1','TLMM_actions':'read-only diagnostics; runtime gpio-reserved-ranges read through sysfs; no direction writes','added_payloads':list(ADDED),'not_loaded_or_included':['UFS','writer','USB-PD','PDPHY','PHY','redriver','EUD','DWC3 descendants'],'source_pair_reference_images':{'SMB5_v3':'42272cc9c6f24b1894229badf4992cc55cb7eec31dd9ca558e764bf8e0caa9a8','provider_only_v3':'cf2841e74cfd976c5295bd8d028e5da8e146145422edb9e6740522f66f2e8149'}},indent=2,sort_keys=True)+'\n')
 manifest(out)
 return {'name':name,'image_sha256':shafile(img),'cpio_sha256':shafile(out/'initramfs-kcap.cpio'),'gzip_sha256':shafile(out/'initramfs-kcap.cpio.gz'),'bootv2':br,'module_count':count,'imports':audit['total_imports'],'changed':[x['path'] for x in rows if x['status']=='CHANGED'],'added':[x['path'] for x in rows if x['status']=='ADDED']}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--force',action='store_true');args=ap.parse_args()
 for name,want in BASE_EXPECTED.items():
  p=(BASE/name) if name not in ('kernel-Module.symvers','peer-Module.symvers') else (ABI/name)
  if shafile(p)!=want:raise SystemExit(f'frozen input hash mismatch: {p}')
 if shafile(BASE/'usb-cascade-repair.img')!=BASE_EXPECTED['usb-cascade-repair.img']:raise SystemExit('mask baseline image hash mismatch')
 if not CLANG.is_file():raise SystemExit(f'missing pinned clang: {CLANG}')
 results=[build_arm('arm-a-smb5-consumer',True,args.force),build_arm('arm-b-provider-only',False,args.force)]
 report={'baselines':{'tested_standard_mask_image_sha256':BASE_EXPECTED['usb-cascade-repair.img'],'previous_v3_smb5_image_sha256':'42272cc9c6f24b1894229badf4992cc55cb7eec31dd9ca558e764bf8e0caa9a8','previous_v3_provider_only_image_sha256':'cf2841e74cfd976c5295bd8d028e5da8e146145422edb9e6740522f66f2e8149','kernel_sha256':BASE_EXPECTED['kernel.Image'],'mask_dtb_sha256':BASE_EXPECTED['dtb-v3e.dtb'],'cmdline_sha256':BASE_EXPECTED['cmdline.txt']},'arms':results,'stock_dtbo_merge_readback':json.loads((BASE/'dtbo-merge-evidence.json').read_text()),'notes':['The mask base DTB was re-read from the packed boot-v2 image and verified by SHA.','Stock DTBO entry 0 merge evidence is frozen and reports gpio-reserved-ranges cells [28,4,40,4] retained.','The live TLMM reserved-range log reads the property from sysfs; it does not print the static list as runtime evidence.','No device command was executed.']}
 (TASK/'report/candidate-pair-audit.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 # Paired CPIO audit: arms must differ only in init.
 a=parse_newc((TASK/'candidates/arm-a-smb5-consumer/initramfs-kcap.cpio').read_bytes());b=parse_newc((TASK/'candidates/arm-b-provider-only/initramfs-kcap.cpio').read_bytes());am={x['name']:x for x in a};bm={x['name']:x for x in b}
 if set(am)!=set(bm):raise ValueError('paired CPIO entry sets differ')
 pair=[n for n in sorted(am) if am[n]['payload']!=bm[n]['payload'] or am[n]['fields']!=bm[n]['fields']]
 if pair!=['init']:raise ValueError(f'paired CPIO must differ only in init; got {pair}')
 if shafile(TASK/'candidates/arm-a-smb5-consumer/kernel.Image')!=shafile(TASK/'candidates/arm-b-provider-only/kernel.Image') or shafile(TASK/'candidates/arm-a-smb5-consumer/dtb-v3e.dtb')!=shafile(TASK/'candidates/arm-b-provider-only/dtb-v3e.dtb') or shafile(TASK/'candidates/arm-a-smb5-consumer/cmdline.txt')!=shafile(TASK/'candidates/arm-b-provider-only/cmdline.txt'):raise ValueError('paired boot components diverged')
 pair_report={'paired_cpio_difference':'PASS: only init payload differs; newc metadata identical','paired_changed_entries':pair,'entry_count':len(am)-1,'arm_a_image_sha256':results[0]['image_sha256'],'arm_b_image_sha256':results[1]['image_sha256'],'kernel_dtb_cmdline':'byte-identical to tested mask baseline in both arms'}
 (TASK/'report/paired-diff.json').write_text(json.dumps(pair_report,indent=2,sort_keys=True)+'\n')
 for d in (TASK/'candidates/arm-a-smb5-consumer',TASK/'candidates/arm-b-provider-only'):manifest(d)
 print(json.dumps({'arms':results,'pair':pair_report},indent=2))
if __name__=='__main__':main()
