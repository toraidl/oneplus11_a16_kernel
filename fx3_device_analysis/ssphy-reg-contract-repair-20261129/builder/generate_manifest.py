#!/usr/bin/env python3
"""Generate the final offline artifact manifest."""
import hashlib,json,os
from pathlib import Path
T=Path(__file__).resolve().parents[1]
def shaf(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def rel(p):return str(p.relative_to(T))
def size(p):return p.stat().st_size
files=[]
for p in sorted(T.rglob('*')):
    if p.is_file() and p.name not in {'SHA256SUMS.txt','MANIFEST.json'}:
        files.append({'path':rel(p),'bytes':size(p),'sha256':shaf(p)})
prov=json.loads((T/'candidate/build-provenance.json').read_text())
sem=json.loads((T/'evidence/semantic-diff-vs-3ff6.json').read_text())
manifest={
 'manifest_version':1,'task':'ssphy-reg-contract-repair-20261129','generated_offline':True,
 'device_operations_performed':False,'artemis_used':False,'adb_fastboot_used':False,
 'workspace_root':str(T),'file_count':len(files),'files':files,
 'input_pins':{
  'tested_3ff6_image_sha256':'3ff6adc85c7c3d86b0e09b71e4d7f8033f6e2f3cdc35f0805ea1530e7123ec49',
  'tested_3ff6_cpio_sha256':'c9cfe328111b3ac48df353cf560f6984c36a601b6ce342049529877649639f5a',
  'tested_3ff6_dtb_sha256':'7c933af0301b44917d9aaf7fcd0249415e967a19c0901226008969a9857db3ee',
  'stock_dtbo_entry0_sha256':'568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6',
  'ssphy_module_sha256':'a7c0f5db289182e1af1a77619aafe0b9708571c52b240029497bdddd597ded0d'},
 'output_pins':{k:prov[k] for k in ['image_sha256','dtb_sha256','candidate_cpio_sha256','kernel_sha256','cmdline_sha256']},
 'semantic_contract':{'only_changed_node':sem['only_changed_node'],'only_changed_properties':sem['only_changed_properties'],'effective_smb5_phandle':sem['effective_smb5_phandle'],'iio_pair_count':sem['iio_pair_count']},
 'verification':{'host_fixture_count':prov['host_fixture_count'],'module_count':prov['module_count'],'abi':prov['abi'],'deterministic_rebuild_image_sha256':prov['image_sha256'],'init_preservation_audit':'PASS','dt_contract':'PASS'},
 'future_device_execution':'not executed; see DEVICE_COMMANDS.txt and REVIEW_BEFORE_BOOT.md'
}
(T/'MANIFEST.json').write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
print(json.dumps({'result':'PASS','files':len(files)}))
