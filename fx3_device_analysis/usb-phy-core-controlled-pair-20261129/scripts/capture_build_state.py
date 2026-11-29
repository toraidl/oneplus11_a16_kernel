#!/usr/bin/env python3
"""Capture critical artifacts plus complete input/output hash state after one build phase."""
import hashlib, json, multiprocessing as mp, os, shutil, sys, time
from pathlib import Path

TASK=Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129')
SRC=TASK/'builds/src-controlled'
EV=TASK/'evidence'
BUILDS=TASK/'builds'
CRITICAL=[
 'arch/arm64/boot/Image','vmlinux','vmlinux.o','Module.symvers','System.map','.config','.version',
 'include/config/auto.conf','include/config/kernel.release','include/generated/autoconf.h',
 'include/generated/compile.h','include/generated/utsrelease.h','init/version.o','init/.version.o.cmd',
 'drivers/of/kexec.o','drivers/of/.kexec.o.cmd','drivers/usb/phy/phy.o','drivers/usb/phy/.phy.o.cmd',
 'drivers/usb/phy/phy.c','kernel/module.o','kernel/.module.o.cmd','mm/cont_pte_hugepage.o','mm/.cont_pte_hugepage.o.cmd',
 '.vmlinux.cmd','.vmlinux.d','arch/arm64/boot/.Image.cmd','.Module.symvers.cmd','modules.builtin','modules.builtin.modinfo','modules.order'
]

def sha256_file(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
 return h.hexdigest()

def hash_one(item):
 root_s,rel_s=item; root=Path(root_s); p=root/rel_s
 st=p.lstat(); row={'path':rel_s,'size':st.st_size,'mtime_ns':st.st_mtime_ns,'mode':oct(st.st_mode&0o777777),'nlink':st.st_nlink}
 if p.is_symlink():
  target=os.readlink(p); row.update(type='symlink',target=target,sha256=hashlib.sha256(target.encode()).hexdigest())
 elif p.is_file(): row.update(type='file',sha256=sha256_file(p))
 else: row.update(type='other')
 return row

def load_manifest(path):
 rows={}
 with open(path) as f:
  for line in f:
   if line.strip():
    r=json.loads(line); rows[r['path']]=r
 return rows

def scan_current():
 paths=[]
 for p in sorted(SRC.rglob('*')):
  if p.is_file() or p.is_symlink(): paths.append(str(p.relative_to(SRC)))
 with mp.Pool(processes=min(12,os.cpu_count() or 2)) as pool:
  rows=pool.map(hash_one,[(str(SRC),rel) for rel in paths],chunksize=256)
 return {r['path']:r for r in rows}

def copy_critical(out):
 copied=[]; missing=[]
 for rel in CRITICAL:
  p=SRC/rel
  if not p.exists() and not p.is_symlink(): missing.append(rel); continue
  name=rel.replace('/','_').replace('._','__')
  if rel=='drivers/usb/phy/phy.c': name='source_drivers_usb_phy_phy.c'
  dest=out/name
  dest.parent.mkdir(parents=True,exist_ok=True)
  if p.is_symlink():
   if dest.exists() or dest.is_symlink(): dest.unlink()
   os.symlink(os.readlink(p),dest)
  else: shutil.copy2(p,dest)
  copied.append({'source':rel,'artifact':name,'sha256':sha256_file(dest) if dest.is_file() and not dest.is_symlink() else None,'size':dest.lstat().st_size})
 return copied,missing

def main():
 phase=sys.argv[1]
 if phase not in ('baseline','patched'): raise SystemExit('phase must be baseline or patched')
 out=BUILDS/f'{phase}-artifacts'; out.mkdir(parents=True,exist_ok=True)
 copied,missing=copy_critical(out)
 original=load_manifest(EV/'input-tree-manifest.jsonl')
 current=scan_current()
 with open(EV/f'{phase}-current-tree-manifest.jsonl','w') as f:
  for rel in sorted(current): f.write(json.dumps(current[rel],sort_keys=True)+'\n')
 extra=sorted(set(current)-set(original))
 with open(EV/f'{phase}-output-manifest.jsonl','w') as f:
  for rel in extra: f.write(json.dumps(current[rel],sort_keys=True)+'\n')
 missing_inputs=[]; modified=[]; type_changed=[]
 for rel in sorted(set(original)&set(current)):
  a,b=original[rel],current[rel]
  if a.get('type')!=b.get('type'): type_changed.append({'path':rel,'pre_type':a.get('type'),'post_type':b.get('type')})
  elif a.get('sha256')!=b.get('sha256'):
   modified.append({'path':rel,'pre_sha256':a.get('sha256'),'post_sha256':b.get('sha256')})
 for rel in sorted(set(original)-set(current)): missing_inputs.append(rel)
 inputdiff={'phase':phase,'original_input_count':len(original),'current_count':len(current),'extra_output_count':len(extra),'missing_input_paths':missing_inputs,'modified_input_paths':modified,'type_changed_input_paths':type_changed}
 (EV/f'{phase}-input-diff.json').write_text(json.dumps(inputdiff,indent=2,sort_keys=True)+'\n')
 artifact_rows=[]
 for item in copied:
  p=out/item['artifact']
  if p.is_file() and not p.is_symlink(): artifact_rows.append((sha256_file(p),str(p)))
 with open(EV/f'{phase}-artifacts-sha256.txt','w') as f:
  for digest,path in sorted(artifact_rows,key=lambda x:x[1]): f.write(f'{digest}  {path}\n')
 summary={'phase':phase,'critical_copied':copied,'critical_missing':missing,'input_diff':inputdiff,
          'output_manifest':str(EV/f'{phase}-output-manifest.jsonl'),'artifact_dir':str(out),
          'captured_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
 (EV/f'{phase}-capture-summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'phase':phase,'critical_copied':len(copied),'critical_missing':missing,'extra_outputs':len(extra),'modified_inputs':len(modified),'missing_inputs':len(missing_inputs)},indent=2))
 return 0 if not missing and not missing_inputs else 2
if __name__=='__main__': sys.exit(main())
