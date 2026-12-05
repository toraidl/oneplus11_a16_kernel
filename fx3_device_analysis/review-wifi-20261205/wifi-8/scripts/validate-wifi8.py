#!/usr/bin/env python3
"""Validate the packed host candidate and module imports in actual load order."""
import gzip,hashlib,json,runpy,subprocess,tempfile
from pathlib import Path
OUT=Path('/home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261205/wifi-8')
W=OUT.parent
ROUTEB=Path('/home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261205/wifi-2-routeB')
R=Path('/home/bruce/kernel_build/fx3_device_analysis')
B=runpy.run_path(str(R/'review-battery-20261204/slice-battery-stage2/pack-battery-stage2.py'))
EXPECTED_VM='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
IMAGE_CAP=100663296
IMAGE_KERNEL_SHA='6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
KGSL_SHA='a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b'
EXPECTED_SOURCE_SHA='e5f32f4ce9012fdfc4932b64781cc9bd9adca3df75a15d573e7c955adc0fc846'
BASELINE_FILES={
 'boot_image':(R/'review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img','31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2'),
 'kernel_Image':(R/'review-ksu-20261205/impl/Image-ksu-v3.2.2',IMAGE_KERNEL_SHA),
 'msm_kgsl':(W/'wifi-5/work/msm_kgsl.ko',KGSL_SHA),
 'Module.symvers':(W/'wifi-5/work/kernel-out/Module.symvers','b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f'),
 'vmlinux.symvers':(Path('/home/bruce/kernel_build/.kernel-sources/e5-src/vmlinux.symvers'),'88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3'),
}
PROVIDERS={'pinctrl-msm.ko','qrtr.ko','qrtr-smd.ko','qmi_helpers.ko','mhi.ko'}
WIFI_ORDER=['00-pci-msm-drv.ko','05-cfg80211.ko','10-qrtr-mhi.ko','20-cnss_prealloc.ko','30-cnss_utils.ko','40-cnss_plat_ipc_qmi_svc.ko','45-wlan_firmware_service.ko','50-cnss_nl.ko','60-cnss2.ko','90-qca_cld3_wlan.ko']
REBUILT_AUDIO={p.name for p in (ROUTEB/'audio-cohort').glob('*.ko')}
def sha(b): return hashlib.sha256(b).hexdigest()
def run_fields(opt,p):
 r=subprocess.run(['modprobe',opt,str(p)],text=True,capture_output=True)
 out=[]
 if r.returncode==0:
  for line in r.stdout.splitlines():
   a=line.split(None,1)
   if len(a)==2: out.append({'crc':a[0].lower(),'symbol':a[1]})
 return out
def modinfo(p,field):
 r=subprocess.run(['modinfo','-F',field,str(p)],text=True,capture_output=True)
 return r.stdout.strip() if r.returncode==0 else ''
# Load exact vmlinux export ABI (not the module-inclusive generated scratch file).
vmlinux={}
for line in Path('/home/bruce/kernel_build/.kernel-sources/e5-src/vmlinux.symvers').read_text().splitlines():
 a=line.split('\t')
 if len(a)>=4 and a[2]=='vmlinux': vmlinux[a[1]]={'crc':a[0].lower(),'owner':'vmlinux','kind':'builtin'}
# Read final image and extract final ramdisk modules.
img=OUT/'boot-stage13-wifi-8.img'; data=img.read_bytes(); parts=B['image_parts'](img,sha(data)); archive,footer=B['split_footer'](parts['ramdisk'])
entries=list(B['edit_entries'](gzip.decompress(archive)))
with tempfile.TemporaryDirectory() as td:
 root=Path(td); ram=[]; inactive=[]; ram_by_basename={}
 load_content=next((c for n,f,c,r in entries if n==b'lib/modules/5.15/modules.load'),b'').decode()
 load_lines=[Path(x.strip()).name for x in load_content.splitlines() if x.strip()]
 active_names=set(load_lines)
 for idx,(name,fields,content,rec) in enumerate(entries):
  if name.endswith(b'.ko'):
   basename=Path(name.decode()).name
   p=root/f'{idx:04d}-{basename}'; p.write_bytes(content)
   if basename in active_names:
    if basename in ram_by_basename: raise SystemExit(f'duplicate active ramdisk module basename: {basename}')
    ram_by_basename[basename]=p
   else: inactive.append(p)
 if set(load_lines)!=set(ram_by_basename):
  raise SystemExit(f'modules.load files missing from ramdisk: {sorted(set(load_lines)-set(ram_by_basename))}')
 ram=[ram_by_basename[n] for n in load_lines]
 wifi=[]
 for n in WIFI_ORDER:
  p=root/('wifi-'+n); p.write_bytes((OUT/'wifi-modules'/n).read_bytes()); wifi.append(p)
 allmods=ram+wifi
 minfo={}; exports={}
 for p in allmods:
  cohort_name=(p.name[len('wifi-'):] if p.name.startswith('wifi-') else p.name.split('-',1)[1] if p.name[:4].isdigit() and '-' in p.name else p.name)
  internal=modinfo(p,'name') or p.stem
  rec={'file':cohort_name,'internal_name':internal,'vermagic':modinfo(p,'vermagic'),'sha256':sha(p.read_bytes()),'size':p.stat().st_size,'imports':run_fields('--show-modversions',p),'exports':run_fields('--show-exports',p),'depends':modinfo(p,'depends')}
  minfo[cohort_name]=rec
  for e in rec['exports']:
   exports.setdefault(e['symbol'],[]).append({'owner':cohort_name,'crc':e['crc'],'kind':'module'})
 # collision and duplicate-name checks
 export_collisions={s:v for s,v in exports.items() if len({(x['owner'],x['crc']) for x in v})>1}
 builtin_module_collisions={s:{'builtin':vmlinux[s],'modules':exports[s]} for s in sorted(set(vmlinux)&set(exports))}
 internal_names={}
 for f,r in minfo.items(): internal_names.setdefault(r['internal_name'],[]).append(f)
 duplicate_internal={k:v for k,v in internal_names.items() if len(v)>1}
 # Validate imports using only built-ins and modules that load earlier.
 unresolved=[]; mismatches=[]; ambiguous=[]; order_violations=[]; per={}
 load_order=load_lines+WIFI_ORDER
 load_index={name:i for i,name in enumerate(load_order)}
 for f,r in sorted(minfo.items(), key=lambda item: load_index[item[0]]):
  badu=[]; badc=[]; ambs=[]; ok=0
  for im in r['imports']:
   sym=im['symbol']; crc=im['crc']
   candidates=[]
   if sym in vmlinux: candidates.append(vmlinux[sym])
   candidates += [owner for owner in exports.get(sym,[])
                  if load_index.get(owner['owner'], -1) < load_index[f]]
   exact=[c for c in candidates if c['crc']==crc]
   if exact:
    ok+=1
    if len({(c['owner'],c['kind']) for c in exact})>1: ambs.append({'symbol':sym,'crc':crc,'owners':exact})
   elif candidates:
    badc.append({'symbol':sym,'import_crc':crc,'candidates':candidates})
   else:
    badu.append({'symbol':sym,'import_crc':crc})
    later=[owner for owner in exports.get(sym,[])
           if load_index.get(owner['owner'], -1) > load_index[f]]
    if later:
     order_violations.append({'module':f,'symbol':sym,'import_crc':crc,
                              'later_only_providers':later})
  if badu: unresolved.append({'module':f,'imports':badu})
  if badc: mismatches.append({'module':f,'imports':badc})
  if ambs: ambiguous.append({'module':f,'imports':ambs})
  per[f]={'internal_name':r['internal_name'],'vermagic':r['vermagic'],'sha256':r['sha256'],'size':r['size'],'imports':len(r['imports']),'exports':len(r['exports']),'resolved_imports':ok,'unresolved_count':len(badu),'crc_mismatch_count':len(badc),'depends':r['depends']}
 # exact vermagic requirement only for modules Route B rebuilt/shipped as new cohort.
 rebuilt=PROVIDERS|REBUILT_AUDIO|set(WIFI_ORDER)
 vm_bad={f:per[f]['vermagic'] for f in sorted(rebuilt&set(per)) if per[f]['vermagic']!=EXPECTED_VM}
 missing_rebuilt=sorted(f for f in rebuilt if f not in per)
 # Base image metadata and load-order checks.
 names=[x[0] for x in entries]
 ml=next((c for n,f,c,r in entries if n==b'lib/modules/5.15/modules.load'),b'').decode()
 order_positions={x:(ml.splitlines().index(x)+1 if x in ml.splitlines() else None) for x in ['qrtr.ko','qrtr-smd.ko','qmi_helpers.ko','mhi.ko','pinctrl-msm.ko','q6_dlkm.ko']}
 result={
  'image':{'path':str(img),'size':len(data),'within_size_cap':len(data)<=IMAGE_CAP,'sha256':sha(data),'kernel_sha256':sha(parts['kernel']),'kernel_matches_pinned_image':sha(parts['kernel'])==IMAGE_KERNEL_SHA,'dtb_sha256':sha(parts['dtb']),'footer_sha256':sha(footer),'kgsl_sha256':sha(next(c for n,f,c,r in entries if n==b'lib/modules/5.15/msm_kgsl.ko'))},
  'cohort':{'ramdisk_module_count':len(ram),'ramdisk_load_order':load_lines,'inactive_unloaded_ramdisk_module_count':len(inactive),'inactive_unloaded_ramdisk_modules':sorted(p.name for p in inactive),'late_load_module_count':len(wifi),'wifi_module_count':len(wifi),'pci_host_module':'00-pci-msm-drv.ko','total_module_files_audited':len(allmods),'rebuilt_module_count':len(rebuilt),'missing_rebuilt':missing_rebuilt,'scope_note':'imports resolve only against built-ins and modules earlier in modules.load followed by the WiFi late-load order'},
  'vermagic':{'expected':EXPECTED_VM,'rebuilt_mismatches':vm_bad,'legacy_unreplaced_note':'unmodified legacy modules retain their touch-neon4 vermagic and are audited for ABI only'},
  'abi':{'unresolved_count':sum(len(x['imports']) for x in unresolved),'crc_mismatch_count':sum(len(x['imports']) for x in mismatches),'ambiguous_resolution_count':sum(len(x['imports']) for x in ambiguous),'unresolved':unresolved,'crc_mismatches':mismatches,'ambiguous':ambiguous,'provider_order_violation_count':len(order_violations),'provider_order_violations':order_violations,'export_name_collisions':export_collisions,'builtin_module_export_collisions':builtin_module_collisions,'duplicate_internal_module_names':duplicate_internal},
  'provider_load_order_positions':order_positions,'late_load_order':[p.name.removeprefix('wifi-') for p in wifi],
  'modules':per,
 }
 unchanged={n:sha((OUT/'wifi-modules'/n).read_bytes())==sha((OUT.parent/'wifi-7/wifi-modules'/n).read_bytes()) for n in WIFI_ORDER if n!='00-pci-msm-drv.ko'}
 result['preserved_wifi_module_hashes']={n:{'sha256':sha((OUT/'wifi-modules'/n).read_bytes()),'byte_identical_to_wifi7':unchanged[n]} for n in unchanged}
 result['enumeration_gate']={'cnss2_sha256':sha((OUT/'wifi-modules/60-cnss2.ko').read_bytes()),'cnss2_byte_identical_to_wifi7':unchanged.get('60-cnss2.ko'),'status':'OPEN: Route B CNSS source baseline was unavailable; shipping CNSS2 does not import msm_pcie_enumerate'}
 dt_validation=json.loads((OUT/'dt/validation.json').read_text())
 pack_result=json.loads((OUT/'work/pack-result.json').read_text())
 host_source=OUT/'work/pci-msm/drivers/pci/controller/pci-msm.c'
 baseline_verification={name:{'path':str(path),'expected_sha256':expected,'actual_sha256':sha(path.read_bytes()),'matches':sha(path.read_bytes())==expected} for name,(path,expected) in BASELINE_FILES.items()}
 load_order_file=[line.strip().split()[0] for line in (OUT/'wifi-modules/LOAD-ORDER.txt').read_text().splitlines() if line.strip().split() and line.strip().split()[0].endswith('.ko')]
 load_order_matches=load_order_file==WIFI_ORDER
 expected_integrated_delta={
  '/soc/qcom,pcie@1c00000:clocks',
  '/soc/qcom,pcie@1c10000:clocks',
  '/soc/qcom,cnss-qca6390@b0000000:qcom,wlan',
 }
 integrated_delta=set(dt_validation.get('integrated',{}).get('changed_properties',[]))
 result['baseline_verification']=baseline_verification
 result['host_build']={'source_path':str(host_source),'source_sha256':sha(host_source.read_bytes()),'expected_source_sha256':EXPECTED_SOURCE_SHA,'source_matches_build_pin':sha(host_source.read_bytes())==EXPECTED_SOURCE_SHA,'module_sha256':sha((OUT/'wifi-modules/00-pci-msm-drv.ko').read_bytes()),'vermagic':modinfo(OUT/'wifi-modules/00-pci-msm-drv.ko','vermagic'),'module_layout_crc':'0x0222dd63','msm_pcie_enumerate_export_crc':'0x83a5a53a'}
 result['dt_validation']={'result':dt_validation.get('result'),'standalone_changed_properties':dt_validation.get('standalone',{}).get('changed_properties'),'integrated_base_sha256':dt_validation.get('integrated',{}).get('base_raw_sha256'),'integrated_expected_base_sha256':dt_validation.get('integrated',{}).get('base_raw_expected_sha256'),'integrated_changed_properties':sorted(integrated_delta),'integrated_expected_changed_properties':sorted(expected_integrated_delta),'integrated_delta_matches':integrated_delta==expected_integrated_delta,'qcom_wlan_boolean_preserved_in_effective_tree':dt_validation.get('integrated',{}).get('qcom_wlan_boolean_preserved_in_effective_tree')}
 result['package_validation']={'pack_result':pack_result.get('result'),'pack_image_sha256':pack_result.get('sha256'),'pack_image_size':pack_result.get('size'),'pack_image_matches_readback':pack_result.get('sha256')==result['image']['sha256'] and pack_result.get('size')==result['image']['size'],'load_order_file_matches_audited_order':load_order_matches,'load_order_file':load_order_file}
 result['pass']=not (unresolved or mismatches or ambiguous or order_violations or export_collisions or builtin_module_collisions or duplicate_internal or vm_bad or missing_rebuilt or len(data)>IMAGE_CAP or result['image']['kernel_matches_pinned_image'] is False or result['image']['kgsl_sha256']!=KGSL_SHA or not all(unchanged.values()) or not all(x['matches'] for x in baseline_verification.values()) or result['host_build']['source_matches_build_pin'] is False or dt_validation.get('result')!='PASS' or result['dt_validation']['integrated_base_sha256']!=result['dt_validation']['integrated_expected_base_sha256'] or not result['dt_validation']['integrated_delta_matches'] or not result['dt_validation']['qcom_wlan_boolean_preserved_in_effective_tree'] or result['package_validation']['pack_result']!='PASS' or not result['package_validation']['pack_image_matches_readback'] or not load_order_matches)
 (OUT/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({'pass':result['pass'],'unresolved':result['abi']['unresolved_count'],'crc_mismatch':result['abi']['crc_mismatch_count'],'ambiguous':result['abi']['ambiguous_resolution_count'],'provider_order_violations':len(order_violations),'export_collisions':len(export_collisions),'builtin_module_collisions':len(builtin_module_collisions),'duplicate_internal':len(duplicate_internal),'vm_bad':len(vm_bad),'missing_rebuilt':missing_rebuilt,'baseline_pins_match':all(x['matches'] for x in baseline_verification.values()),'host_source_pin_matches':result['host_build']['source_matches_build_pin'],'dt_validation':dt_validation.get('result'),'integrated_delta_matches':result['dt_validation']['integrated_delta_matches'],'pack_readback_matches':result['package_validation']['pack_image_matches_readback'],'load_order_matches':load_order_matches,'within_size_cap':result['image']['within_size_cap'],'preserved_modules_identical':all(unchanged.values())},indent=2))
 raise SystemExit(0 if result['pass'] else 1)
