#!/usr/bin/env python3
"""Bounded llvm-dis comparison of frozen vs controlled-baseline critical objects.

Normalization is deliberately narrow: replace only the two known compile-directory
strings, disassembler ModuleID lines, and module-summary path/hash records. No
functions, metadata kinds, strings, or unknown content are removed.
"""
import difflib, hashlib, json, re, subprocess, sys
from pathlib import Path
TASK=Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129')
EV=TASK/'evidence'
OUT=EV/'ir'
PRIOR=Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129')
LLVM_DIS=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-dis')
FROZEN_DIR='/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common'
NEW_DIR='/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled'
OBJECTS={
 'drivers_of_kexec.o': {'source':'drivers/of/kexec.c','source_sha256':'4a593c79f563de4f0d2e64d0362b5c05485834673ad64beaf98e7277348b01d1'},
 'kernel_module.o': {'source':'kernel/module.c','source_sha256':'f3062cd8f9843c139e0bd6cd64f632a5b1ca693d5cad0736855399037b65cd32'},
 'mm_cont_pte_hugepage.o': {'source':'mm/cont_pte_hugepage.c','source_sha256':'e8f28a75e4b7674480cb6a0fdd6dfd05db36d3063dc636ed4ef05906a337f0ea'},
}
def sha_bytes(b): return hashlib.sha256(b).hexdigest()
def sha_file(p): return sha_bytes(p.read_bytes())
def disassemble(obj, prefix):
 cmd=[str(LLVM_DIS),str(obj),'-o',str(prefix)]
 r=subprocess.run(cmd,capture_output=True)
 if r.returncode: raise RuntimeError(f'llvm-dis failed {obj}: {r.stderr.decode(errors="replace")[:1000]}')
 parts=[]
 for i in range(8):
  p=Path(str(prefix)+f'.{i}')
  if p.exists(): parts.append(p)
 if not parts and prefix.exists(): parts=[prefix]
 return parts,r.stderr

def norm_text(text):
 lines=[]
 for line in text.splitlines():
  if line.startswith('; ModuleID = '):
   lines.append('; ModuleID = <DISASSEMBLER_INPUT_MODULE_ID>')
   continue
  if re.match(r'^\^\d+ = module: \(path: ',line):
   n=re.match(r'^\^(\d+)',line).group(1)
   lines.append(f'^{n} = module: <MODULE_SUMMARY_PATH_AND_HASH>')
   continue
  line=line.replace(FROZEN_DIR,'<COMPILE_DIRECTORY>').replace(NEW_DIR,'<COMPILE_DIRECTORY>')
  lines.append(line)
 return '\n'.join(lines)+'\n'

def compare_one(name,meta):
 frozen=PRIOR/'frozen/critical-artifacts'/name
 new=TASK/'builds/baseline-artifacts'/name
 if not frozen.exists() or not new.exists(): raise RuntimeError(f'missing object for {name}')
 odir=OUT/name; odir.mkdir(parents=True,exist_ok=True)
 allres={'object':name,'frozen_object_sha256':sha_file(frozen),'controlled_baseline_object_sha256':sha_file(new),'source':meta['source'],'source_sha256_recorded':meta['source_sha256'],'parts':[],'normalization':'only compile-directory strings, ModuleID lines, and module-summary path/hash records replaced'}
 for label,obj in [('frozen',frozen),('controlled',new)]:
  prefix=odir/f'{label}.ll'
  for old in odir.glob(f'{label}.ll*'): old.unlink()
  parts,err=disassemble(obj,prefix)
  (odir/f'{label}.llvm-dis.stderr').write_bytes(err)
  allres.setdefault('part_counts',{})[label]=len(parts)
 for i in range(max(allres['part_counts'].get('frozen',0),allres['part_counts'].get('controlled',0))):
  fp=odir/f'frozen.ll.{i}'; np=odir/f'controlled.ll.{i}'
  row={'part':i,'frozen_exists':fp.exists(),'controlled_exists':np.exists()}
  if fp.exists() and np.exists():
   fraw=fp.read_text(errors='replace'); nraw=np.read_text(errors='replace')
   fnorm=norm_text(fraw); nnorm=norm_text(nraw)
   (odir/f'frozen.normalized.ll.{i}').write_text(fnorm)
   (odir/f'controlled.normalized.ll.{i}').write_text(nnorm)
   row.update(raw_frozen_sha256=sha_bytes(fraw.encode()),raw_controlled_sha256=sha_bytes(nraw.encode()),normalized_frozen_sha256=sha_bytes(fnorm.encode()),normalized_controlled_sha256=sha_bytes(nnorm.encode()),normalized_identical=fnorm==nnorm)
   if fnorm!=nnorm:
    diff=list(difflib.unified_diff(fnorm.splitlines(),nnorm.splitlines(),n=2,lineterm=''))
    row['first_normalized_diff_lines']=diff[:80]
    (odir/f'normalized.diff.{i}').write_text('\n'.join(diff)+'\n')
   else:
    row['first_normalized_diff_lines']=[]
  allres['parts'].append(row)
 allres['all_normalized_parts_identical']=bool(allres['parts']) and all(p.get('normalized_identical') for p in allres['parts'])
 return allres

def main():
 OUT.mkdir(parents=True,exist_ok=True)
 rows=[compare_one(n,m) for n,m in OBJECTS.items()]
 result={'scope':'bounded llvm-dis IR comparison for the three named critical experimental objects only; not a whole-vmlinux/DWARF proof','objects':rows,'all_three_objects_normalized_identical':all(r['all_normalized_parts_identical'] for r in rows)}
 (EV/'critical-ir-comparison.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'all_three_objects_normalized_identical':result['all_three_objects_normalized_identical'],'objects':{r['object']:r['all_normalized_parts_identical'] for r in rows}},indent=2))
 return 0 if result['all_three_objects_normalized_identical'] else 2
if __name__=='__main__': sys.exit(main())
