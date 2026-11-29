#!/usr/bin/env python3
"""Compare same-path baseline/patched input and output manifests by content hash."""
import json, re, sys
from pathlib import Path
TASK=Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129')
EV=TASK/'evidence'

def load(path):
 d={}
 for line in open(path):
  if line.strip():
   r=json.loads(line); d[r['path']]=r
 return d

def category(p):
 if p=='drivers/usb/phy/phy.o': return 'intended-patched-compilation-unit'
 if p in {'drivers/usb/phy/built-in.a','drivers/usb/built-in.a','drivers/built-in.a'}: return 'expected-aggregate-archive'
 if p in {'vmlinux','vmlinux.o','System.map','.tmp_System.map','arch/arm64/boot/Image','.btf.vmlinux.bin.o','modules.builtin','modules.builtin.modinfo'}: return 'expected-final-link-output'
 if p.startswith('.tmp_vmlinux') or p in {'.tmp_initcalls.lds','.tmp_symversions.lds','.vmlinux.d'}: return 'expected-generated-link-intermediate'
 if p in {'.version','include/generated/compile.h','init/version.o','init/built-in.a'}: return 'controlled-version-metadata'
 if p in {'Module.symvers','modules-only.symvers'} or p.endswith('.symversions'): return 'symvers-or-export-metadata'
 if p.endswith('.cmd') or p.endswith('.d'): return 'kbuild-command-or-dependency-record'
 if p.endswith('.o'): return 'object-code-or-ir'
 return 'other'

def main():
 base=load(EV/'baseline-output-manifest.jsonl'); pat=load(EV/'patched-output-manifest.jsonl')
 added=sorted(set(pat)-set(base)); missing=sorted(set(base)-set(pat)); changed=[]; unchanged=0
 for p in sorted(set(base)&set(pat)):
  a,b=base[p],pat[p]
  if a.get('type')!=b.get('type') or a.get('sha256')!=b.get('sha256'):
   changed.append({'path':p,'category':category(p),'baseline_sha256':a.get('sha256'),'patched_sha256':b.get('sha256'),'baseline_size':a.get('size'),'patched_size':b.get('size')})
  else: unchanged+=1
 bindiff=json.loads((EV/'baseline-input-diff.json').read_text()); patdiff=json.loads((EV/'patched-input-diff.json').read_text())
 object_changes=[r for r in changed if r['path'].endswith('.o')]
 nonphy_object_changes=[r for r in object_changes if r['path']!='drivers/usb/phy/phy.o']
 critical={}
 for rel in ['drivers_of_kexec.o','kernel_module.o','mm_cont_pte_hugepage.o','init_version.o','drivers_usb_phy_phy.o','Module.symvers','include_generated_compile.h','include_config_kernel.release']:
  bp=TASK/'builds/baseline-artifacts'/rel; pp=TASK/'builds/patched-artifacts'/rel
  import hashlib
  def sh(p): return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
  critical[rel]={'baseline_sha256':sh(bp),'patched_sha256':sh(pp),'identical':bp.exists() and pp.exists() and bp.read_bytes()==pp.read_bytes()}
 summary={
  'comparison_scope':'content hashes of files added by builds relative to original input tree; timestamps are recorded in manifests but not treated as semantic drift',
  'output_counts':{'baseline':len(base),'patched':len(pat),'unchanged':unchanged,'changed':len(changed),'added_in_patched':len(added),'missing_in_patched':len(missing)},
  'added_in_patched':added,'missing_in_patched':missing,'changed_outputs':changed,
  'modified_inputs':{'baseline':bindiff['modified_input_paths'],'patched':patdiff['modified_input_paths']},
  'patched_input_logic_delta_is_only_phy_c':len(patdiff['modified_input_paths'])==1 and patdiff['modified_input_paths'][0]['path']=='drivers/usb/phy/phy.c',
  'object_changes':object_changes,'nonphy_object_changes':nonphy_object_changes,
  'critical_artifacts':critical,
  'nonphy_object_drift_count':len(nonphy_object_changes),
 }
 (EV/'baseline-vs-patched-controlled-diff.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'changed_outputs':len(changed),'added':len(added),'missing':len(missing),'nonphy_object_drift_count':len(nonphy_object_changes),'input_only_phy':summary['patched_input_logic_delta_is_only_phy_c']},indent=2))
 return 0
if __name__=='__main__': sys.exit(main())
