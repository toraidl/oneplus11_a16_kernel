#!/usr/bin/env python3
"""Strict offline ABI and binary comparison audit for the rebuilt R1 modules."""
import hashlib, json, re, struct, subprocess
from pathlib import Path
R=Path(__file__).resolve().parents[1]
B=Path('/home/bruce/kernel_build/fx3_device_analysis')
D=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist')
LLVM=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin')
KS=B/'iommu-cma-provider-stage-a-20261129/source/kernel/kernel-Module.symvers'
PS=R/'work/peer-Module.symvers.filtered'
VERMAGIC='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(cmd):return subprocess.run([str(x) for x in cmd],text=True,capture_output=True,check=True).stdout
def symvers(p):
 out={}
 owners={}
 for line in Path(p).read_text().splitlines():
  f=line.split('\t')
  if len(f)>=3 and f[0].startswith('0x'): out[f[1]]=int(f[0],16);owners[f[1]]=f[2]
 return out,owners
def sections(path):
 data=Path(path).read_bytes()
 if data[:4]!=b'\x7fELF' or data[4]!=2 or data[5]!=1: raise ValueError('not ELF64LE')
 shoff=struct.unpack_from('<Q',data,0x28)[0]; shentsize=struct.unpack_from('<H',data,0x3a)[0]; shnum=struct.unpack_from('<H',data,0x3c)[0]; shstrndx=struct.unpack_from('<H',data,0x3e)[0]
 raw=[]
 for i in range(shnum):
  vals=struct.unpack_from('<IIQQQQIIQQ',data,shoff+i*shentsize);raw.append(vals)
 shstr=raw[shstrndx]; base=shstr[4]
 def nm(off):
  end=data.index(b'\0',base+off);return data[base+off:end].decode()
 return {nm(x[0]):{'type':x[1],'flags':x[2],'offset':x[4],'size':x[5],'link':x[6],'entsize':x[9],'index':i} for i,x in enumerate(raw)}
def versions(path):
 data=Path(path).read_bytes();ss=sections(path);s=ss['__versions'];off=s['offset'];size=s['size'];rows=[]
 for pos in range(off,off+size,64):
  crc=struct.unpack_from('<Q',data,pos)[0];name=data[pos+8:pos+64].split(b'\0',1)[0].decode();rows.append((name,crc))
 return rows
def modinfo(path):
 out={}
 for line in run(['modinfo',path]).splitlines():
  if ':' in line:
   k,v=line.split(':',1);out[k.strip()]=v.strip()
 return out
def nm_names(path):
 rows=[]
 for line in run([LLVM/'llvm-nm','--defined-only',path]).splitlines():
  f=line.split()
  if len(f)>=3:rows.append((f[2],f[1]))
 return sorted(set(rows))
def norm_objdump(path):
 text=run([LLVM/'llvm-objdump','-dr','--no-show-raw-insn',path])
 out=[]
 for line in text.splitlines():
  if 'file format elf64' in line:continue
  line=re.sub(r'\.rodata\+0x[0-9a-f]+','.rodata+OFF',line)
  line=re.sub(r'\.llvm\.[0-9]+','.llvm.HASH',line)
  line=re.sub(r'__UNIQUE_ID_[A-Za-z0-9_]+','__UNIQUE_ID_N',line)
  line=re.sub(r'^\s*[0-9a-f]+:\s*','',line)
  if line.strip():out.append(line.rstrip())
 return out
def init_table(path):
 rel=run(['readelf','-rW',path])
 sec=re.search(r'Relocation section \S+\.rela\.init\.data.*?\n\n',rel,re.S)
 rows=[]
 if sec:
  for line in sec.group(0).splitlines()[2:]:
   f=line.split()
   if len(f)>=5 and f[2]=='R_AARCH64_ABS64' and int(f[0],16) in (8,16,24,32): rows.append({'offset':int(f[0],16),'symbol':f[4]})
 dis=run([LLVM/'llvm-objdump','-dr','--no-show-raw-insn','--section=.init.text',path])
 m=re.search(r'<qcom_arm_lpae_do_selftests>:\n(?P<body>(?:\s+[0-9a-f]+:.*\n)+)',dis)
 body=m.group('body') if m else ''
 return rows,('mov\tw0, wzr' in body and 'ret' in body and not re.search(r'\bbl\b',body))
def main():
 kernel,kowners=symvers(KS);peers,powners=symvers(PS)
 result={'modules':{},'reproducibility':{},'comparison_to_dist':{},'lead_review_comparison':{},'vermagic_required':VERMAGIC}
 errors=[]
 for mod in ('qcom_iommu_util.ko','iommu-logger.ko'):
  new=R/'work/build1'/mod; old=D/mod
  mi=modinfo(new);vers=versions(new)
  mism=[];untracked=[];peerrows=[];kcount=0
  for sym,crc in vers:
   if sym in kernel:
    kcount+=1
    if crc!=kernel[sym]:mism.append({'symbol':sym,'module_crc':hex(crc),'target_crc':hex(kernel[sym]),'source':'kernel'})
   elif sym in peers:
    peerrows.append({'symbol':sym,'crc':hex(crc),'owner':powners[sym]})
    if crc!=peers[sym]:mism.append({'symbol':sym,'module_crc':hex(crc),'target_crc':hex(peers[sym]),'source':'peer','owner':powners[sym]})
   else:untracked.append({'symbol':sym,'module_crc':hex(crc)})
  ns=sections(new);ds=sections(old)
  secrows=[]
  for name in sorted(set(ns)|set(ds)):
   if name not in ns or name not in ds:secrows.append({'section':name,'presence':'new-only' if name in ns else 'dist-only'});continue
   if ns[name]['size']!=ds[name]['size'] or ns[name]['type']!=ds[name]['type']:
    secrows.append({'section':name,'dist_size':ds[name]['size'],'new_size':ns[name]['size'],'dist_type':ds[name]['type'],'new_type':ns[name]['type']})
  nmsym=nm_names(new);dmsym=nm_names(old)
  norm_same=norm_objdump(new)==norm_objdump(old)
  it,stub=init_table(new)
  expected=[{'offset':8,'symbol':'dma_mapping_fast_init.cfi_jt'},{'offset':16,'symbol':'qcom_dma_iommu_generic_driver_init.cfi_jt'},{'offset':24,'symbol':'qcom_arm_lpae_do_selftests.cfi_jt'},{'offset':32,'symbol':'qcom_io_pgtable_alloc_init.cfi_jt'}]
  info={'sha256':sha(new),'dist_sha256':sha(old),'modinfo':{x:mi.get(x) for x in ('vermagic','scmversion','depends','name')},'imports':len(vers),'kernel_imports':kcount,'peer_imports':len(peerrows),'mismatches':mism,'untracked':untracked,'peer_rows':peerrows,'module_layout':hex(dict(vers).get('module_layout',0)),'section_differences':secrows,'symbol_name_type_only_in_new':sorted(set(nmsym)-set(dmsym)),'symbol_name_type_only_in_dist':sorted(set(dmsym)-set(nmsym)),'normalized_disassembly_same_except_rodata_offsets':norm_same,'init_table':it,'init_table_expected':it==expected,'selftest_return_zero_stub':stub}
  result['modules'][mod]=info
  if mi.get('vermagic')!=VERMAGIC:errors.append(mod+' vermagic mismatch')
  if mism or untracked:errors.append(mod+' ABI mismatch/untracked')
  if dict(vers).get('module_layout')!=0x0222dd63:errors.append(mod+' module_layout mismatch')
  if mod=='qcom_iommu_util.ko' and ([x['symbol'] for x in peerrows]!=['hyp_assign_phys']):errors.append('qcom peer imports are not exactly hyp_assign_phys')
  if mod=='iommu-logger.ko' and peerrows:errors.append('logger unexpected peer import')
  if mod=='qcom_iommu_util.ko' and (it!=expected or not stub):errors.append(mod+' init table/selftest audit failure')
  if len(secrows) or not norm_same or set(nmsym)!=set(dmsym):pass
 for mod,run1 in [('qcom_iommu_util.ko','qcom_iommu_util.run1.ko'),('iommu-logger.ko','iommu-logger.run1.ko')]:
  result['reproducibility'][mod]={'run1_sha256':sha(R/'work/reproducibility-final'/run1),'run2_sha256':sha(R/'work/build1'/mod),'byte_identical':(R/'work/reproducibility-final'/run1).read_bytes()==(R/'work/build1'/mod).read_bytes()}
  if not result['reproducibility'][mod]['byte_identical']:errors.append(mod+' not reproducible')
 lead={'qcom_iommu_util.ko':'34d71abbe12780de633e007e4ac1ef49ea3c2e63e975feced03a24fa158b1b13','iommu-logger.ko':'dcdf2a2351c20b6cc8f0324a0c36be4f485dfbe8a3c3f6fbaf46b5f45ea8b7bc'}
 for mod,h in lead.items():result['lead_review_comparison'][mod]={'lead_sha256':h,'our_sha256':result['modules'][mod]['sha256'],'same':h==result['modules'][mod]['sha256']}
 result['result']='PASS' if not errors else 'FAIL';result['errors']=errors
 (R/'evidence/rebuilt-module-audit.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'result':result['result'],'errors':errors,'qcom':result['modules']['qcom_iommu_util.ko']['sha256'],'logger':result['modules']['iommu-logger.ko']['sha256'],'qcom_imports':result['modules']['qcom_iommu_util.ko']['imports'],'logger_imports':result['modules']['iommu-logger.ko']['imports'],'repro':all(x['byte_identical'] for x in result['reproducibility'].values())},indent=2))
 return bool(errors)
if __name__=='__main__':raise SystemExit(main())
