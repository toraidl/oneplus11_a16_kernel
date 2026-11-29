#!/usr/bin/env python3
"""Audit rebuilt dwc3-msm.ko import CRCs, vermagic and dist differences."""
from pathlib import Path
import hashlib, json, subprocess

TASK=Path('/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129')
NEW=TASK/'out/dwc3-msm.ko'
DIST=Path('/home/bruce/kernel_build/fx3_device_analysis/msm-dwc3-consumer-stage-d0-20261129/dist-modules/dwc3-msm.ko')
KS=Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/builds/src-baseline/Module.symvers')
PS=Path('/home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-r1-20261129/source/kernel/peer-Module.symvers')
EXPECTED_VERMAGIC='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def run(cmd):
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode: raise RuntimeError((cmd,r.stderr))
    return r.stdout

def parse_symvers(p):
    out={}
    for line in p.read_text(errors='replace').splitlines():
        f=line.split('\t')
        if len(f)>=3 and f[0].startswith('0x'):
            out[f[1]]={'crc':int(f[0],16),'owner':f[2],'export':f[3] if len(f)>3 else ''}
    return out

def imports(p):
    out={}
    for line in run(['modprobe','--show-modversions',str(p)]).splitlines():
        f=line.split()
        if len(f)>=2 and f[0].startswith('0x'): out[f[1]]=int(f[0],16)
    return out

def modinfo(p):
    d={}
    for line in run(['modinfo',str(p)]).splitlines():
        if ':' not in line: continue
        k,v=line.split(':',1); d.setdefault(k.strip(),[]).append(v.strip())
    return d

def one(d,k): return d.get(k,[''])[0]

kernel=parse_symvers(KS); peers=parse_symvers(PS)
result={
 'device_operations_performed': False,
 'new_module': str(New := NEW),
 'dist_module': str(DIST),
 'target_vermagic': EXPECTED_VERMAGIC,
 'kernel_symvers_sha256': sha(KS),
 'peer_symvers_sha256': sha(PS),
 'kernel_module_layout_crc': f"0x{kernel['module_layout']['crc']:08x}",
}
rows={}
for label,path in [('new',NEW),('dist',DIST)]:
    imp=imports(path); mi=modinfo(path)
    klass=[]; mism=[]; unknown=[]; peer=[]
    for sym,crc in sorted(imp.items()):
        if sym in kernel:
            klass.append(sym); actual=kernel[sym]['crc']; src='kernel'
        elif sym in peers:
            peer.append(sym); actual=peers[sym]['crc']; src='peer'
        else:
            unknown.append({'symbol':sym,'module_crc':f'0x{crc:08x}'}); continue
        if crc!=actual:
            mism.append({'symbol':sym,'source':src,'module_crc':f'0x{crc:08x}','target_crc':f'0x{actual:08x}'})
    rows[label]={
      'path':str(path),'sha256':sha(path),'size':path.stat().st_size,
      'vermagic':one(mi,'vermagic'),'name':one(mi,'name'),'depends':one(mi,'depends'),
      'softdep':one(mi,'softdep'),'scmversion':one(mi,'scmversion'),
      'intree':one(mi,'intree'),'license':one(mi,'license'),
      'parameters':sorted(x.split(':',1)[0] for x in mi.get('parm',[])),
      'imports':len(imp),'kernel_imports':len(klass),'peer_imports':len(peer),
      'untracked_imports':unknown,'crc_mismatches':mism,
      'module_layout_crc':(f"0x{imp['module_layout']:08x}" if 'module_layout' in imp else None),
      'import_map':{sym:f'0x{crc:08x}' for sym,crc in sorted(imp.items())},
    }
newimp=imports(NEW); distimp=imports(DIST)
common=set(newimp)&set(distimp)
result['modules']=rows
result['comparison']={
 'same_sha256': rows['new']['sha256']==rows['dist']['sha256'],
 'new_imports':len(newimp),'dist_imports':len(distimp),'common_imports':len(common),
 'only_in_new':sorted(set(newimp)-set(distimp)),
 'only_in_dist':sorted(set(distimp)-set(newimp)),
 'crc_changed_common':[{ 'symbol':s,'new_crc':f'0x{newimp[s]:08x}','dist_crc':f'0x{distimp[s]:08x}'} for s in sorted(common) if newimp[s]!=distimp[s]],
 'vermagic_changed': rows['new']['vermagic']!=rows['dist']['vermagic'],
 'depends_same': rows['new']['depends']==rows['dist']['depends'],
 'softdep_same': rows['new']['softdep']==rows['dist']['softdep'],
}
n=rows['new']
result['pass']={
 'built': NEW.exists() and NEW.stat().st_size>0,
 'imports_at_least_132': n['imports']>=132,
 'imports_exact_182': n['imports']==182,
 'module_layout_exact': n['module_layout_crc']=='0x0222dd63',
 'vermagic_exact': n['vermagic']==EXPECTED_VERMAGIC,
 'all_import_crcs_match': not n['crc_mismatches'] and not n['untracked_imports'],
 'gdsc_only_parameter_present': 'gdsc_only' in n['parameters'],
 'skip_phy_runtime_parameter_present': 'skip_phy_runtime' in n['parameters'],
 'depends_preserved': n['depends']==rows['dist']['depends'],
 'softdep_preserved': n['softdep']==rows['dist']['softdep'],
}
result['pass']['overall']=all(result['pass'].values())
out=TASK/'evidence/audit-module-abi.json'
out.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
print(json.dumps({k:result[k] for k in ['pass','comparison']},indent=2,sort_keys=True))
print('new module:', rows['new'])
