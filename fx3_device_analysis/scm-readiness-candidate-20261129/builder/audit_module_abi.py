#!/usr/bin/env python3
"""Strict kernel-first modversion audit using the actual replacement SCM exports."""
from __future__ import annotations
import hashlib,json,subprocess,tempfile
from pathlib import Path
TASK=Path(__file__).resolve().parents[1];OUT=TASK/'candidate';SRC=TASK/'source';EV=TASK/'evidence'
EXPECTED_KERNEL_IMAGE='0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d'
EXPECTED_KERNEL_SYMVERS='b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f'
EXPECTED_ORIGINAL_PEER='925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae'
SCM_SHA='8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445'
def sha(b):return hashlib.sha256(b).hexdigest()
def shaf(p):return sha(Path(p).read_bytes())
def parse_newc(data):
 rows=[];off=0
 while off+110<=len(data):
  h=data[off:off+110];f=[int(h[6+i*8:14+i*8],16) for i in range(13)];ns,sz=f[11],f[6];no=off+110
  name=data[no:no+ns-1].decode();po=(no+ns+3)&~3;end=po+sz;rows.append((name,data[po:end]));off=(end+3)&~3
  if name=='TRAILER!!!':return rows
 raise ValueError('bad cpio')
def parse_symvers_text(text):
 out={};rows={}
 for ln,line in enumerate(text.splitlines(),1):
  f=line.split('\t')
  if len(f)>=4 and f[0].startswith('0x'):
   if f[1] in out and out[f[1]]!=int(f[0],16):raise ValueError('conflicting symbol CRC '+f[1])
   out[f[1]]=int(f[0],16);rows.setdefault(f[1],[]).append({'crc':f[0],'provider':f[2],'export':f[3],'line':ln})
 return out,rows
def qcom_rows(path):
 _,rows=parse_symvers_text(Path(path).read_text(errors='replace'))
 return {s:r for s,r in rows.items() if any('qcom-scm' in x['provider'] for x in r)}
def make_actual_peer():
 orig=(SRC/'kernel/original-peer-Module.symvers').read_text().splitlines()
 new=(SRC/'scm-v2/qcom-scm.Module.symvers').read_text().splitlines()
 kept=[]
 for line in orig:
  f=line.split('\t')
  if len(f)>=3 and 'drivers/firmware/qcom-scm' in f[2]:continue
  kept.append(line)
 normalized=[]
 for line in new:
  f=line.split('\t')
  if len(f)>=4:
   f[2]='drivers/firmware/qcom-scm'
   normalized.append('\t'.join(f[:4]))
 text='\n'.join(kept+normalized)+'\n'
 (OUT/'actual-peer.Module.symvers').write_text(text)
 return text
def export_compare():
 old=qcom_rows(SRC/'kernel/original-peer-Module.symvers');new=qcom_rows(SRC/'scm-v2/qcom-scm.Module.symvers')
 ocrc={s:r[0]['crc'] for s,r in old.items()};ncrc={s:r[0]['crc'] for s,r in new.items()}
 missing=sorted(set(ocrc)-set(ncrc));added=sorted(set(ncrc)-set(ocrc));mismatch=sorted(s for s in set(ocrc)&set(ncrc) if ocrc[s]!=ncrc[s])
 report={'original_provider_symbol_count':len(ocrc),'replacement_provider_symbol_count':len(ncrc),'missing_in_replacement':missing,'added_in_replacement':added,'crc_mismatches':mismatch,'exact_symbol_set_and_crc_match':not missing and not added and not mismatch,'replacement_module_sha256':SCM_SHA,'source':'v2 private Module.symvers compared with exact original provider rows'}
 (EV/'scm-provider-export-audit.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 if not report['exact_symbol_set_and_crc_match']:raise RuntimeError('replacement SCM provider export CRC drift; stopping per review gate')
 return report
def modversions(blob):
 with tempfile.TemporaryDirectory(prefix='scm-abi-') as td:
  p=Path(td)/'m.ko';p.write_bytes(blob)
  r=subprocess.run(['modprobe','--show-modversions',str(p)],capture_output=True,text=True)
  if r.returncode:raise RuntimeError('modprobe failed: '+r.stderr)
  return [(x.split()[1],int(x.split()[0],16)) for x in r.stdout.splitlines() if len(x.split())>=2 and x.split()[0].startswith('0x')]
def main():
 for p,h in [(SRC/'kernel/kernel-Module.symvers',EXPECTED_KERNEL_SYMVERS),(SRC/'kernel/original-peer-Module.symvers',EXPECTED_ORIGINAL_PEER),(SRC/'scm-v2/qcom-scm-diag.ko',SCM_SHA)]:
  if shaf(p)!=h:raise RuntimeError(f'pin mismatch {p}')
 exp=export_compare();actual_text=make_actual_peer()
 kernel,_=parse_symvers_text((SRC/'kernel/kernel-Module.symvers').read_text(errors='replace'))
 peers,peer_rows=parse_symvers_text(actual_text)
 rows=parse_newc((OUT/'initramfs-kcap.cpio').read_bytes());mods={n:b for n,b in rows if n.startswith('modules/') and n.endswith('.ko')}
 if len(mods)!=32:raise RuntimeError('module count != 32')
 if sha(mods['modules/qcom-scm.ko'])!=SCM_SHA:raise RuntimeError('packaged scm bytes are not the reviewed v2 payload')
 mismatches=[];untracked=[];mrows=[];total=ki=pi=0
 for name,blob in sorted(mods.items()):
  imports=modversions(blob);total+=len(imports);mm=mu=mk=mp=0
  for sym,crc in imports:
   if sym in kernel:src='kernel';actual=kernel[sym];ki+=1;mk+=1
   elif sym in peers:src='peer';actual=peers[sym];pi+=1;mp+=1
   else:untracked.append({'module':name,'symbol':sym,'module_crc':f'0x{crc:08x}'});mu+=1;continue
   if crc!=actual:
    mm+=1;mismatches.append({'module':name,'symbol':sym,'source':src,'module_crc':f'0x{crc:08x}','target_crc':f'0x{actual:08x}'})
  mrows.append({'module':name,'imports':len(imports),'kernel_imports':mk,'peer_imports':mp,'mismatches':mm,'untracked':mu})
 ok=not mismatches and not untracked
 report={'result':'PASS' if ok else 'FAIL','kernel_image_sha256':EXPECTED_KERNEL_IMAGE,'kernel_symvers_sha256':EXPECTED_KERNEL_SYMVERS,'original_peer_symvers_sha256':EXPECTED_ORIGINAL_PEER,'actual_peer_symvers_sha256':sha(actual_text.encode()),'actual_peer_symvers_source':'original peer rows minus qcom-scm plus exact v2 qcom-scm.Module.symvers rows normalized to drivers/firmware/qcom-scm','scm_provider_export_audit':exp,'module_count':len(mods),'total_imports':total,'kernel_imports_checked':ki,'peer_imports_checked':pi,'all_import_crcs_match':ok,'mismatches':mismatches,'untracked_imports':untracked,'modules':mrows,'kernel_first':True,'crc_rewriting':'none'}
 (OUT/'module-abi-audit.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'result':report['result'],'modules':len(mods),'imports':total,'mismatches':len(mismatches),'untracked':len(untracked),'peer_imports':pi}))
 if not ok:raise SystemExit(1)
if __name__=='__main__':main()
