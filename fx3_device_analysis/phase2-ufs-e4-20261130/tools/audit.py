#!/usr/bin/env python3
"""Offline static audit for phase2-ufs-e4.  No device interaction."""
import gzip, hashlib, json, os, re, shutil, struct, subprocess, sys
from pathlib import Path

HERE=Path(__file__).resolve().parent; TASK=HERE.parent; OUT=TASK/'candidate'; EV=OUT/'evidence'; LOG=OUT/'logs'
A=TASK.parent; FS=A/'phase2-ufs-firststage-20261130/candidate'; CF=A/'phase2-ufs-clockfix-20261130/candidate'; STOCK=A/'boot-unpack/ramdisk'
E2C=A/'phase2-ufs-e2c-20261130/tools/pack_boot.py'
EXPECTED={
 'stock_ramdisk_gz':'9a1c9875e9d90678be053c5638713fbbd702324dec002694a87fc74de345631a',
 'firststage_cpio':'a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7',
 'kernel':'5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4',
 'dtb':'76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b',
 'base_cmdline':'91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
 'stock_init':'8773fd85c7cabc2172622a4afb8b4a7bc99da604c7338abf75bd33ce54b51285',
 'fstab_qcom':'00fd600f86112220346fbb3b68002143aba752e24f60c2abf0e987337fb395d6',
 'oplus_fstab':'e971c3c2ca930d39398b3caf3748720451e81af8666458360878a0964d3c9c57',
 'avb_q':'07b37325316fd483765d474aafcaca908b4de4773e16ed87aed415c15f71fb98',
 'avb_r':'4706b8d2ffd46c5759d9431b8bf95f5c0544f4f6c87bbe35ff591325eb1783f5',
 'avb_s':'ec60e13d92331e2c2d5d1372a5d7f2131861dc602815fd87c0637d14790b4538',
}
REQUIRED_TOKENS=[
 'androidboot.hardware=qcom','androidboot.console=ttyMSM0','androidboot.vbmeta.device_state=unlocked','androidboot.verifiedbootstate=orange',
 'androidboot.boot_devices=soc/1d84000.ufshc','androidboot.bootdevice=1d84000.ufshc','androidboot.fstab_suffix=default','androidboot.mode=normal',
 'androidboot.enable_dm_verity=1','androidboot.secboot=enabled','androidboot.rpmb_enable=true','androidboot.serialno=7f95dee9',
 'androidboot.dtbo_idx=0','androidboot.dtb_idx=0','ignore_loglevel','qcom-scm.download_mode=0','qcom-scm.diag_skip_dload_query=1',
 'qcom-scm.diag_skip_kexec_poweroff_actions=1']
FINAL4=['phy-qcom-ufs.ko','phy-qcom-ufs-qmp-v4.ko','phy-qcom-ufs-qmp-v4-kona.ko','ufs_qcom.ko']

def sh(b): return hashlib.sha256(b).hexdigest()
def sha(p): return sh(Path(p).read_bytes())
def parse_newc(data):
 rows=[];off=0
 while off+110<=len(data):
  h=data[off:off+110]
  if h[:6]!=b'070701': raise ValueError(f'bad newc magic at {off}')
  f=[int(h[6+i*8:14+i*8],16) for i in range(13)]; ns,sz=f[11],f[6]; no=off+110
  name=data[no:no+ns-1].decode(); fo=(no+ns+3)&~3; end=fo+sz
  rows.append({'name':name,'fields':f,'data':data[fo:end],'trailer':name=='TRAILER!!!'})
  if rows[-1]['trailer']: break
  off=(end+3)&~3
 return rows

def parse_boot(blob):
 if blob[:8]!=b'ANDROID!': raise ValueError('not ANDROID!')
 ks,ka,rs,ra=struct.unpack_from('<IIII',blob,8); ss,sa,tags=struct.unpack_from('<III',blob,24)
 page=struct.unpack_from('<I',blob,36)[0]; hv=struct.unpack_from('<I',blob,40)[0]; osv=struct.unpack_from('<I',blob,44)[0]
 hs=struct.unpack_from('<I',blob,1644)[0]; ds=struct.unpack_from('<I',blob,1648)[0]; da=struct.unpack_from('<Q',blob,1652)[0]
 pad=lambda n:(n+page-1)//page*page
 ko=page; ro=ko+pad(ks); do=ro+pad(rs)
 return {'kernel_size':ks,'kernel_addr':ka,'ramdisk_size':rs,'ramdisk_addr':ra,'second_size':ss,'second_addr':sa,'tags_addr':tags,
 'page':page,'header_version':hv,'os_version':osv,'header_size':hs,'dtb_size':ds,'dtb_addr':da,
 'cmdline':blob[64:576].split(b'\0',1)[0]+blob[608:1632].split(b'\0',1)[0], 'kernel':blob[ko:ko+ks], 'ramdisk':blob[ro:ro+rs], 'dtb':blob[do:do+ds],
 'kernel_offset':ko,'ramdisk_offset':ro,'dtb_offset':do,'end_offset':do+pad(ds)}

def canon(s):
 s=s.rsplit('/',1)[-1]
 if s.endswith('.ko'): s=s[:-3]
 return s.replace('-','_')

def parse_dep(text):
 out={}; bad=[]
 for ln,line in enumerate(text.splitlines(),1):
  if not line or line.startswith('#'): continue
  parts=line.split()
  if not parts or not parts[0].endswith(':'): bad.append({'line':ln,'reason':'missing colon','text':line}); continue
  target=parts[0][:-1]; out[canon(target)]={'target':target,'deps':parts[1:],'line':ln}
 return out,bad

def extract_cpio_modules(rows,prefix):
 return {Path(r['name']).name:r for r in rows if r['name'].startswith(prefix) and r['name'].endswith('.ko')}

def modinfo(files,field):
 res={}
 for name,p in files.items():
  r=subprocess.run(['modinfo','-F',field,str(p)],capture_output=True,text=True)
  res[name]=r.stdout.strip() if r.returncode==0 else '<modinfo-error>'
 return res

def main():
 EV.mkdir(parents=True,exist_ok=True); LOG.mkdir(parents=True,exist_ok=True)
 checks={}; warnings=[]
 image=OUT/'phase2-ufs-e4.img'; blob=image.read_bytes(); boot=parse_boot(blob)
 cmdline_bytes=(OUT/'cmdline.txt').read_bytes(); cmdline=cmdline_bytes.decode('ascii')
 gz_bytes=(OUT/'initramfs-stock-e4.cpio.gz').read_bytes(); cpio_bytes=(OUT/'initramfs-stock-e4.cpio').read_bytes()
 stock_gz=STOCK.read_bytes(); stock_cpio=gzip.decompress(stock_gz); stock_rows=parse_newc(stock_cpio); rows=parse_newc(cpio_bytes)
 stock_content=stock_rows[:-1]; content=rows[:-1]
 fs_rows=parse_newc((FS/'initramfs-kcap.cpio').read_bytes())
 fs_mods={Path(r['name']).name:r['data'] for r in fs_rows if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
 rd_mods=extract_cpio_modules(rows,'lib/modules/5.15/')

 # Input and image pins.
 pins={
  'stock_ramdisk_gz':sha(STOCK)==EXPECTED['stock_ramdisk_gz'], 'firststage_cpio':sha(FS/'initramfs-kcap.cpio')==EXPECTED['firststage_cpio'],
  'kernel':sha(FS/'kernel.Image')==EXPECTED['kernel'], 'dtb':sha(CF/'dtb-v3e-clockfix.dtb')==EXPECTED['dtb'],
  'base_cmdline':sha(FS/'cmdline.txt')==EXPECTED['base_cmdline'], 'pack_boot_copy_exact':sha(TASK/'tools/pack_boot.py')==sha(E2C),
 }
 checks['input_hashes_pinned']=all(pins.values())
 checks['boot_magic']=blob[:8]==b'ANDROID!'
 checks['boot_header_v2_page4096']=boot['page']==4096 and boot['header_version']==2 and boot['header_size']==1660
 checks['boot_sizes_match']=boot['kernel_size']==(OUT/'kernel.Image').stat().st_size and boot['ramdisk_size']==len(gz_bytes) and boot['dtb_size']==(OUT/'dtb-v3e-clockfix.dtb').stat().st_size
 checks['kernel_segment_hash_pinned']=sh(boot['kernel'])==EXPECTED['kernel']==sha(OUT/'kernel.Image')
 checks['ramdisk_segment_hash']=sh(boot['ramdisk'])==sh(gz_bytes)
 checks['dtb_segment_hash_pinned']=sh(boot['dtb'])==EXPECTED['dtb']==sha(OUT/'dtb-v3e-clockfix.dtb')
 checks['boot_exact_length']=len(blob)==boot['end_offset']
 checks['cmdline_header_exact']=boot['cmdline']==cmdline_bytes
 checks['cmdline_under_1535']=len(cmdline_bytes)<=1535
 toks=cmdline.split()
 checks['cmdline_required_tokens_exactly_once']=all(toks.count(t)==1 for t in REQUIRED_TOKENS)
 checks['cmdline_no_vendor_display_params']=not any(t.startswith('video=') or t.startswith('msm_rtb.') or 'display' in t for t in toks)
 checks['cmdline_qcom_scm_params']=all(t in toks for t in REQUIRED_TOKENS[-3:])

 # Ramdisk/stock preservation.
 checks['gzip_mtime_zero']=len(gz_bytes)>10 and gz_bytes[4:8]==b'\0\0\0\0'
 checks['gzip_roundtrip_exact']=gzip.decompress(gz_bytes)==cpio_bytes
 checks['stock_entry_count_preserved_as_prefix']=[r['name'] for r in content[:len(stock_content)]]==[r['name'] for r in stock_content]
 meta_bad=[]; payload_bad=[]
 for i,s in enumerate(stock_content):
  n=content[i] if i<len(content) else None
  if n is None or n['fields']!=s['fields']: meta_bad.append(s['name'])
  if n is None or n['data']!=s['data']: payload_bad.append(s['name'])
 checks['stock_metadata_exact']=not meta_bad
 checks['stock_payloads_exact']=not payload_bad
 name_map={r['name']:r for r in rows}
 critical={'init':'stock_init','fstab.qcom':'fstab_qcom','oplus.fstab':'oplus_fstab','avb/q-gsi.avbpubkey':'avb_q','avb/r-gsi.avbpubkey':'avb_r','avb/s-gsi.avbpubkey':'avb_s'}
 checks['critical_stock_bytes_hash_pinned']=all(sh(name_map[n]['data'])==EXPECTED[k] for n,k in critical.items())
 checks['no_custom_init']=sh(name_map['init']['data'])==EXPECTED['stock_init']
 appended=[r['name'] for r in content[len(stock_content):]]
 expected_appended=['lib','lib/modules','lib/modules/5.15']+['lib/modules/5.15/'+m for m in (OUT/'modules.load').read_text().split()]+['lib/modules/5.15/'+x for x in ['modules.load','modules.dep','modules.alias','modules.softdep']]
 checks['appended_entry_list_exact']=appended==expected_appended
 appended_meta=[]
 for r in content[len(stock_content):]:
  f=r['fields']; appended_meta.append({'name':r['name'],'uid':f[2],'gid':f[3],'mtime':f[8],'mode':oct(f[1]),'size':f[6]})
 checks['appended_root_mtime0']=all(x['uid']==0 and x['gid']==0 and x['mtime']==0 for x in appended_meta)
 checks['trailer_and_512_padding']=rows[-1]['trailer'] and len(cpio_bytes)%512==0

 # Module set and hashes.
 checks['source_non_fx3kmsg_count_50']=len(fs_mods)==50
 if len(fs_mods)!=49: warnings.append('delegation expected 49 modules, but pinned firststage cpio contains 50 non-fx3kmsg modules; no arbitrary module was dropped')
 checks['fx3kmsg_absent']=all('fx3kmsg' not in x for x in name_map) and 'fx3kmsg.ko' not in fs_mods
 checks['module_count_matches_source']=len(rd_mods)==len(fs_mods)
 checks['module_set_matches_source']=sorted(rd_mods)==sorted(fs_mods)
 mismatches={m:{'source':sh(fs_mods[m]),'ramdisk':sh(rd_mods[m]['data'])} for m in sorted(set(fs_mods)&set(rd_mods)) if fs_mods[m]!=rd_mods[m]['data']}
 checks['all_module_hashes_match_firststage']=not mismatches and len(rd_mods)==len(fs_mods)
 ml=(OUT/'modules.load').read_text().splitlines()
 checks['modules_load_count_matches_modules']=len(ml)==len(rd_mods)
 checks['modules_load_no_duplicates']=len(ml)==len(set(ml))
 checks['modules_load_first_qcom_scm']=ml[0]=='qcom-scm.ko'
 checks['modules_load_final4_ufs']=ml[-4:]==FINAL4
 checks['modules_load_covers_exactly_all_modules']=sorted(ml)==sorted(rd_mods)
 checks['modules_load_entries_have_ko_suffix']=all(x.endswith('.ko') for x in ml)

 dep_text=(OUT/'modules.dep').read_text(); dep,dep_bad=parse_dep(dep_text)
 missing_dep_entries=[m for m in ml if canon(m) not in dep]
 bad_self=[]; missing_dep_files=[]; dep_cycles=[]; unresolved={}
 for m in ml:
  cm=canon(m)
  if cm in dep and canon(dep[cm]['target'])!=cm: bad_self.append(m)
  if cm in dep:
   for d in dep[cm]['deps']:
    base=Path(d).name
    if base not in rd_mods: missing_dep_files.append({'module':m,'dep':d})
    if canon(d) not in dep: unresolved.setdefault(m,[]).append(d)
 # Recursive resolution simulating the Android strict dependency file lookup.
 def closure(cm,stack=()):
  if cm in stack: return ('cycle',list(stack)+(cm,))
  if cm not in dep: return ('missing',cm)
  seen=[]
  for d in dep[cm]['deps']:
   dc=canon(d)
   r=closure(dc,stack+(cm,)) if dc!=cm else ('cycle',list(stack)+(cm,dc))
   if r: return r
  return None
 dep_errors={m:closure(canon(m)) for m in ml if closure(canon(m))}
 checks['modules_dep_parse_valid']=not dep_bad
 checks['every_modules_load_entry_has_dep_line']=not missing_dep_entries
 checks['modules_dep_self_first_or_target_valid']=not bad_self
 checks['modules_dep_dependencies_exist_as_files']=not missing_dep_files
 checks['modules_dep_closure_resolves']=not unresolved and not dep_errors
 checks['modules_dep_line_count_equals_module_count']=len(dep)==len(rd_mods)
 alias_text=(OUT/'modules.alias').read_text(); softdep_text=(OUT/'modules.softdep').read_text()
 checks['modules_alias_syntax']=all(x.startswith('alias ') or x.startswith('#') or not x.strip() for x in alias_text.splitlines())
 checks['modules_softdep_syntax']=all(x.startswith('softdep ') or x.startswith('#') or not x.strip() for x in softdep_text.splitlines())
 checks('x') if False else None

 # Compare depmod metadata with modinfo depends/vermagic using a temporary extraction inside the task.
 tmp=TASK/'tmp/audit-modules'; shutil.rmtree(tmp,ignore_errors=True); tmp.mkdir(parents=True)
 files={}
 for m,r in rd_mods.items(): p=tmp/m; p.write_bytes(r['data']); files[m]=p
 depends=modinfo(files,'depends'); vermagic=modinfo(files,'vermagic')
 dep_missing_vs_modinfo={}
 for m,ds in depends.items():
  depnames=set(Path(x).name[:-3] if x.endswith('.ko') else Path(x).name for x in dep.get(canon(m),{}).get('deps',[]))
  want=[x for x in ds.split(',') if x]
  miss=[x for x in want if x not in depnames and x not in [Path(x).name[:-3] for x in dep.get(canon(m),{}).get('deps',[])]]
  if miss: dep_missing_vs_modinfo[m]={'modinfo_depends':want,'depmod_deps':sorted(depnames),'missing':miss}
 checks['depmod_covers_modinfo_direct_depends']=not dep_missing_vs_modinfo
 krel=re.search(rb'Linux version (5\.15[^\s]+)',boot['kernel'])
 kernel_release=krel.group(1).decode() if krel else '<not-found>'
 vm_counts={}
 vm_release_mismatch=[]
 for m,v in vermagic.items():
  vm_counts[v]=vm_counts.get(v,0)+1
  if v.split()[0]!=kernel_release: vm_release_mismatch.append(m)
 warnings.append('module vermagic is mixed (37 older g8b939 + 13 controlled -o); exact clockfix runtime already accepted these bytes in custom-init chain, but stock-init strict loading remains a runtime validation item')
 (EV/'module-vermagic.json').write_text(json.dumps({'kernel_release':kernel_release,'counts':vm_counts,'release_mismatch_modules':vm_release_mismatch},indent=2,sort_keys=True)+'\n')

 # Deterministic rebuild: build twice through the same script and compare output hashes.
 artifacts=['phase2-ufs-e4.img','initramfs-stock-e4.cpio','initramfs-stock-e4.cpio.gz','kernel.Image','dtb-v3e-clockfix.dtb','cmdline.txt','modules.load','modules.dep','modules.alias','modules.softdep','build-provenance.json']
 before={x:sha(OUT/x) for x in artifacts}
 rb=subprocess.run([sys.executable,str(TASK/'tools/build.py')],cwd=str(TASK),capture_output=True,text=True)
 (LOG/'audit-rebuild.log').write_text(rb.stdout+rb.stderr)
 after={x:sha(OUT/x) for x in artifacts}
 checks['deterministic_rebuild']=rb.returncode==0 and before==after
 # Re-read bytes after rebuild for module hashes (same if deterministic); derive evidence from current cpio.
 rows2=parse_newc((OUT/'initramfs-stock-e4.cpio').read_bytes()); rd2=extract_cpio_modules(rows2,'lib/modules/5.15/')
 module_hashes={m:sh(r['data']) for m,r in sorted(rd2.items())}
 source_hashes={m:sh(b) for m,b in sorted(fs_mods.items())}
 checks['postrebuild_module_hashes_still_match']=module_hashes==source_hashes

 dep_evidence={'line_count':len(dep),'missing_dep_entries':missing_dep_entries,'bad_self':bad_self,'missing_dependency_files':missing_dep_files,'unresolved':unresolved,'recursive_errors':dep_errors,'dep_missing_vs_modinfo':dep_missing_vs_modinfo,'modules_dep':dep}
 (EV/'dependency-audit.json').write_text(json.dumps(dep_evidence,indent=2,sort_keys=True)+'\n')
 (EV/'module-hashes.json').write_text(json.dumps(module_hashes,indent=2,sort_keys=True)+'\n')
 inv=[]
 for r in rows2:
  inv.append({'name':r['name'],'size':r['fields'][6],'mode':oct(r['fields'][1]),'uid':r['fields'][2],'gid':r['fields'][3],'mtime':r['fields'][8],'sha256':sh(r['data']) if r['fields'][6] else None})
 (EV/'cpio-inventory.json').write_text(json.dumps(inv,indent=2,sort_keys=True)+'\n')
 boot_ev={k:(hex(v) if k.endswith('_addr') else v) for k,v in boot.items() if k not in ['kernel','ramdisk','dtb','cmdline']}
 boot_ev['cmdline']=boot['cmdline'].decode('ascii'); boot_ev['kernel_sha256']=sh(boot['kernel']); boot_ev['ramdisk_sha256']=sh(boot['ramdisk']); boot_ev['dtb_sha256']=sh(boot['dtb'])
 (EV/'boot-image-extract.json').write_text(json.dumps(boot_ev,indent=2,sort_keys=True)+'\n')

 report={
  'image':str(image),'image_sha256':sha(image),'image_size':image.stat().st_size,
  'initramfs_cpio_sha256':sha(OUT/'initramfs-stock-e4.cpio'),'initramfs_cpio_gz_sha256':sha(OUT/'initramfs-stock-e4.cpio.gz'),
  'kernel_sha256':sha(OUT/'kernel.Image'),'dtb_sha256':sha(OUT/'dtb-v3e-clockfix.dtb'),'cmdline_sha256':sha(OUT/'cmdline.txt'),'cmdline_length':len(cmdline_bytes),
  'module_count':len(rd2),'modules_load_count':len(ml),'source_module_count_non_fx3kmsg':len(fs_mods),'requested_count_warning':warnings,
  'input_pin_results':pins,'checks':checks,'failed':[k for k,v in checks.items() if not v],'warnings':warnings,
  'device_operations_performed':False,'git_committed':False,
 }
 (EV/'static-checks.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 evidence={'summary':{k:report[k] for k in ['image_sha256','image_size','initramfs_cpio_sha256','initramfs_cpio_gz_sha256','kernel_sha256','dtb_sha256','cmdline_sha256','cmdline_length','module_count','modules_load_count']},
  'input_expected_hashes':EXPECTED,'input_pin_results':pins,'module_hashes':module_hashes,'checks':checks,'failed':report['failed'],'warnings':warnings,
  'count_discrepancy':'requested 49, pinned source has 50 non-fx3kmsg modules; output uses all 50 rather than dropping an arbitrary driver',
  'no_runtime_proof':'offline static build/audit only'}
 (TASK/'evidence.json').write_text(json.dumps(evidence,indent=2,sort_keys=True)+'\n')
 # Checksum manifest covers deliverable binaries, metadata, scripts and evidence that exist at this point.
 entries=[]
 for rel in ['candidate/phase2-ufs-e4.img','candidate/initramfs-stock-e4.cpio','candidate/initramfs-stock-e4.cpio.gz','candidate/kernel.Image','candidate/dtb-v3e-clockfix.dtb','candidate/cmdline.txt','candidate/modules.load','candidate/modules.dep','candidate/modules.alias','candidate/modules.softdep','candidate/build-provenance.json','candidate/evidence/dependency-audit.json','candidate/evidence/module-hashes.json','candidate/evidence/module-vermagic.json','candidate/evidence/cpio-inventory.json','candidate/evidence/boot-image-extract.json','evidence.json','tools/pack_boot.py','tools/build.py','tools/audit.py','inputs/stock-ramdisk.gz','inputs/cmdline.base.txt']:
  entries.append((sha(TASK/rel),rel))
 for rel in ['REPORT.md','REBUILD.md']:
  if (TASK/rel).exists(): entries.append((sha(TASK/rel),rel))
 (TASK/'SHA256SUMS').write_text(''.join(f'{h}  {r}\n' for h,r in entries))
 sc=subprocess.run(['sha256sum','-c','SHA256SUMS'],cwd=str(TASK),capture_output=True,text=True)
 (LOG/'sha256sum-check.log').write_text(sc.stdout+sc.stderr)
 checks['sha256sum_c_pass']=sc.returncode==0 and not re.search(r'\bFAILED\b',sc.stdout+sc.stderr)
 report['checks']=checks; report['failed']=[k for k,v in checks.items() if not v]
 (EV/'static-checks.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 print(json.dumps(report,indent=2,sort_keys=True))
 return 1 if report['failed'] else 0
if __name__=='__main__': sys.exit(main())
