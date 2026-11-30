#!/usr/bin/env python3
import hashlib, json, re, subprocess
from pathlib import Path
OUT=Path('/home/bruce/kernel_build/fx3_device_analysis/smmu-handoff-20261130')
K=OUT/'build/kernel'
MOD=OUT/'module/arm_smmu.handoff.ko'
S2=Path('/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm_smmu.ko')
PATCH=OUT/'patch/arm-smmu-handoff-scan.patch'
LOG=OUT/'logs/build-arm-smmu.log'

def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()

def run(cmd):
    r=subprocess.run(cmd,text=True,capture_output=True)
    return {'argv':cmd,'rc':r.returncode,'stdout':r.stdout,'stderr':r.stderr}

def symvers(p):
    d={}
    for line in Path(p).read_text(errors='replace').splitlines():
        f=line.split('\t')
        if len(f)>=4 and f[0].startswith('0x'):
            d[f[1]]={'crc':int(f[0],16),'owner':f[2],'export':f[3]}
    return d

def modvers(p):
    r=run(['modprobe','--show-modversions',str(p)])
    rows=[]
    for line in r['stdout'].splitlines():
        f=line.split()
        if len(f)>=2 and f[0].startswith('0x'): rows.append({'symbol':f[1],'crc':int(f[0],16)})
    return rows,r

def modinfo(p):
    r=run(['modinfo',str(p)])
    out={}
    for line in r['stdout'].splitlines():
        if ':' in line:
            k,v=line.split(':',1); out[k.strip()]=v.strip()
    return out

def audit(p):
    kernel=symvers(K/'Module.symvers')
    peer=symvers(OUT/'evidence/peer-Module.symvers')
    rows,rr=modvers(p)
    mism=[]; unt=[]; counts={'kernel':0,'peer':0,'untracked':0}; out=[]
    for x in rows:
        sym=x['symbol']; crc=x['crc']
        if sym in kernel: src='kernel'; tgt=kernel[sym]
        elif sym in peer: src='peer'; tgt=peer[sym]
        else: src='untracked'; tgt=None
        counts[src]+=1
        row={'symbol':sym,'module_crc':f'0x{crc:08x}','source':src}
        if tgt is None:
            row['status']='untracked'; unt.append(row.copy())
        else:
            row['target_crc']=f"0x{tgt['crc']:08x}"; row['owner']=tgt['owner']
            row['status']='match' if crc==tgt['crc'] else 'mismatch'
            if row['status']=='mismatch': mism.append(row.copy())
        out.append(row)
    layout=[r for r in out if r['symbol']=='module_layout']
    return {'modprobe_rc':rr['rc'],'total_imports':len(rows),'kernel_imports':counts['kernel'],'peer_imports':counts['peer'],'untracked_count':counts['untracked'],'mismatch_count':len(mism),'mismatches':mism,'untracked':unt,'module_layout_crc':layout[0]['module_crc'] if layout else None,'module_layout_expected':'0x0222dd63','module_layout_match':bool(layout and layout[0]['module_crc']=='0x0222dd63'),'rows':out}

src=(K/'drivers/iommu/arm/arm-smmu/arm-smmu.c').read_text()
patch_text=PATCH.read_text()
log=LOG.read_text(errors='replace')
newi=modinfo(MOD); s2i=modinfo(S2)
a=audit(MOD); s2a=audit(S2)
# Keep full rows in a separate TSV and compact evidence JSON.
with (OUT/'evidence/import-audit.tsv').open('w') as f:
    f.write('symbol\tmodule_crc\tsource\ttarget_crc\towner\tstatus\n')
    for r in a['rows']:
        f.write('\t'.join(str(r.get(x,'')) for x in ['symbol','module_crc','source','target_crc','owner','status'])+'\n')
a_compact={k:v for k,v in a.items() if k!='rows'}
s2a_compact={k:v for k,v in s2a.items() if k!='rows'}
strings=(subprocess.run(['strings',str(MOD)],text=True,capture_output=True).stdout)
linekeys={}
lines=src.splitlines()
for key in ['if (!smmu->s2crs[idx].pinned)','static int arm_smmu_scan_handoff_hw','use_cb = s2cr.type','bitmap_set(smmu->context_map','handoff-scan summary','cell = of_get_property','return arm_smmu_scan_handoff_hw','err = arm_smmu_handoff_cbs','arm_smmu_device_reset(smmu);','arm_smmu_test_smr_masks(smmu);']:
    for i,l in enumerate(lines,1):
        if key in l:
            linekeys[key]=i; break
checks={
 'patch_contains_scan_function':'arm_smmu_scan_handoff_hw' in patch_text,
 'patch_contains_skip_pinned_write':'if (!smmu->s2crs[idx].pinned)' in patch_text,
 'scan_gated_by_skip_init':'if (smmu->options & ARM_SMMU_OPT_SKIP_INIT)' in src,
 'dt_allowlist_preserved':'qcom,handoff-smrs' in src,
 'exids_decode_present':'ARM_SMMU_S2CR_EXIDVALID' in src,
 'cb_bounds_check_present':'s2cr.cbndx < smmu->num_context_banks' in src,
 'handoff_strings_embedded':'handoff-scan summary' in strings,
 'build_log_has_no_error':not re.search(r'\b(Error|error):',log),
 's2_module_hash_unchanged':sha(S2)=='926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86',
 'new_module_differs_from_s2':sha(MOD)!=sha(S2),
 'module_layout_0222dd63':a_compact['module_layout_match'],
 'zero_crc_mismatch':a_compact['mismatch_count']==0,
 'zero_untracked_imports':a_compact['untracked_count']==0,
}
ev={
 'task':'arm_smmu skip-init hardware handoff scan offline implementation',
 'date':'2026-11-30','device_operations_performed':False,'git_commits_created':False,
 'workspace':str(OUT),
 'design':{
   'trigger':'qcom,skip-init present and qcom,handoff-smrs absent',
   'read_only_probe_time_scan':'SMR/S2CR hardware state imported before arm_smmu_device_reset() and arm_smmu_test_smr_masks()',
   'pin_rule':'only valid SMRs with S2CR TYPE=TRANS and cbndx < num_context_banks become pinned context handoffs',
   'valid_nonhandoff_rule':'other valid SMRs remain marked valid so smr_mask probing cannot clobber them, but count remains zero',
   'write_avoidance':'pinned handoff SMRs are not rewritten by arm_smmu_master_alloc_smes(); later S2CR writes occur only if domain type/cbndx actually changes'
 },
 'source_lines':linekeys,
 'config':{x:((re.search(rf'^CONFIG_{x}=(.*)$',(K/'.config').read_text(),re.M) or [None,'absent'])[1] if re.search(rf'^CONFIG_{x}=(.*)$',(K/'.config').read_text(),re.M) else 'absent') for x in ['MSM_TZ_SMMU','ARM_SMMU_SELFTEST','ARM_SMMU','ARM_SMMU_QCOM','ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT','QTI_QUIN_GVM']},
 'artifacts':{
   'patch':{'path':str(PATCH),'sha256':sha(PATCH),'lines':len(patch_text.splitlines())},
   'module':{'path':str(MOD),'sha256':sha(MOD),'size':MOD.stat().st_size,'vermagic':newi.get('vermagic'),'depends':newi.get('depends'),'import_audit':a_compact},
   's2_reference_module':{'path':str(S2),'sha256':sha(S2),'size':S2.stat().st_size,'vermagic':s2i.get('vermagic'),'import_audit':s2a_compact},
   'build_log':{'path':str(LOG),'sha256':sha(LOG)},
   'build_script':{'path':str(OUT/'build-arm-smmu.sh'),'sha256':sha(OUT/'build-arm-smmu.sh')},
   'kernel_module_symvers':{'path':str(K/'Module.symvers'),'sha256':sha(K/'Module.symvers')},
   'peer_module_symvers':{'path':str(OUT/'evidence/peer-Module.symvers'),'sha256':sha(OUT/'evidence/peer-Module.symvers')},
 },
 'checks':checks,'checks_pass':all(checks.values()),
}
(OUT/'evidence.json').write_text(json.dumps(ev,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'checks_pass':ev['checks_pass'],'failed':[k for k,v in checks.items() if not v],'module_sha256':sha(MOD),'module_layout':a_compact['module_layout_crc'],'imports':a_compact['total_imports'],'mismatches':a_compact['mismatch_count'],'untracked':a_compact['untracked_count']},indent=2))
