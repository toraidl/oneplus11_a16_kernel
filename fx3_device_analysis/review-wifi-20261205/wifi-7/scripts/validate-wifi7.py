#!/usr/bin/env python3
"""Offline cohort ABI validation for the packed Route B image and WiFi late-load bundle."""
import gzip,hashlib,json,runpy,subprocess,tempfile
from pathlib import Path
OUT=Path('/home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261205/wifi-7')
ROUTEB=Path('/home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261205/wifi-2-routeB')
R=Path('/home/bruce/kernel_build/fx3_device_analysis')
B=runpy.run_path(str(R/'review-battery-20261204/slice-battery-stage2/pack-battery-stage2.py'))
EXPECTED_VM='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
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
img=OUT/'boot-stage13-wifi-7.img'; data=img.read_bytes(); parts=B['image_parts'](img,sha(data)); archive,footer=B['split_footer'](parts['ramdisk'])
entries=list(B['edit_entries'](gzip.decompress(archive)))
with tempfile.TemporaryDirectory() as td:
 root=Path(td); ram=[]; inactive=[]
 load_content=next((c for n,f,c,r in entries if n==b'lib/modules/5.15/modules.load'),b'').decode()
 active_names=set(x.strip() for x in load_content.splitlines() if x.strip())
 for idx,(name,fields,content,rec) in enumerate(entries):
  if name.endswith(b'.ko'):
   basename=Path(name.decode()).name
   p=root/f'{idx:04d}-{basename}'; p.write_bytes(content)
   (ram if basename in active_names else inactive).append(p)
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
 # Validate every import against exact final shipped cohort plus fixed vmlinux ABI.
 unresolved=[]; mismatches=[]; ambiguous=[]; per={}
 for f,r in sorted(minfo.items()):
  badu=[]; badc=[]; ambs=[]; ok=0
  for im in r['imports']:
   sym=im['symbol']; crc=im['crc']
   candidates=[]
   if sym in vmlinux: candidates.append(vmlinux[sym])
   candidates += exports.get(sym,[])
   exact=[c for c in candidates if c['crc']==crc]
   if exact:
    ok+=1
    if len({(c['owner'],c['kind']) for c in exact})>1: ambs.append({'symbol':sym,'crc':crc,'owners':exact})
   elif candidates:
    badc.append({'symbol':sym,'import_crc':crc,'candidates':candidates})
   else:
    badu.append({'symbol':sym,'import_crc':crc})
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
  'image':{'path':str(img),'size':len(data),'sha256':sha(data),'kernel_sha256':sha(parts['kernel']),'dtb_sha256':sha(parts['dtb']),'footer_sha256':sha(footer)},
  'cohort':{'ramdisk_module_count':len(ram),'inactive_unloaded_ramdisk_module_count':len(inactive),'inactive_unloaded_ramdisk_modules':sorted(p.name for p in inactive),'late_load_module_count':len(wifi),'wifi_module_count':len(wifi)-1,'pci_host_module':'00-pci-msm-drv.ko','total_module_files_audited':len(allmods),'rebuilt_module_count':len(rebuilt),'missing_rebuilt':missing_rebuilt,'scope_note':'ramdisk audit scope is the modules.load boot cohort; numeric-prefixed files absent from modules.load are inactive seed artifacts and are not part of the runtime cohort'},
  'vermagic':{'expected':EXPECTED_VM,'rebuilt_mismatches':vm_bad,'legacy_unreplaced_note':'unmodified legacy modules retain their touch-neon4 vermagic and are audited for ABI only'},
  'abi':{'unresolved_count':sum(len(x['imports']) for x in unresolved),'crc_mismatch_count':sum(len(x['imports']) for x in mismatches),'ambiguous_resolution_count':sum(len(x['imports']) for x in ambiguous),'unresolved':unresolved,'crc_mismatches':mismatches,'ambiguous':ambiguous,'export_name_collisions':export_collisions,'builtin_module_export_collisions':builtin_module_collisions,'duplicate_internal_module_names':duplicate_internal},
  'provider_load_order_positions':order_positions,'late_load_order':[p.name.removeprefix('wifi-') for p in wifi],
  'modules':per,
 }
 result['pass']=not (unresolved or mismatches or ambiguous or export_collisions or builtin_module_collisions or duplicate_internal or vm_bad or missing_rebuilt)
 (OUT/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({'pass':result['pass'],'unresolved':result['abi']['unresolved_count'],'crc_mismatch':result['abi']['crc_mismatch_count'],'ambiguous':result['abi']['ambiguous_resolution_count'],'export_collisions':len(export_collisions),'builtin_module_collisions':len(builtin_module_collisions),'duplicate_internal':len(duplicate_internal),'vm_bad':len(vm_bad),'missing_rebuilt':missing_rebuilt},indent=2))
 raise SystemExit(0 if result['pass'] else 1)
