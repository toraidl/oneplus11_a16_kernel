#!/usr/bin/env python3
"""Audit packaged peer dependency closure and explicit init load order for Stage A."""
import json,re,subprocess,tempfile
from pathlib import Path
T=Path(__file__).resolve().parents[1];C=T/'candidate';EV=T/'evidence'
def parse_symvers(p):
 out={}
 for line in p.read_text(errors='replace').splitlines():
  f=line.split('\t')
  if len(f)>=3 and f[0].startswith('0x'):out[f[1]]={'crc':f[0],'owner':f[2]}
 return out
def parse_newc(data):
 rows=[];off=0
 while off+110<=len(data):
  h=data[off:off+110];f=[int(h[6+i*8:14+i*8],16) for i in range(13)];ns,sz=f[11],f[6];no=off+110
  name=data[no:no+ns-1].decode();po=(no+ns+3)&~3;end=po+sz;rows.append((name,data[po:end]));off=(end+3)&~3
  if name=='TRAILER!!!':return rows
 raise ValueError('bad cpio')
def imports(blob):
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'m.ko';p.write_bytes(blob)
  r=subprocess.run(['modprobe','--show-modversions',str(p)],text=True,capture_output=True,check=True)
 return [x.split()[1] for x in r.stdout.splitlines() if len(x.split())>=2 and x.split()[0].startswith('0x')]
def main():
 rows=parse_newc((C/'initramfs-kcap.cpio').read_bytes());mods={n:b for n,b in rows if n.startswith('modules/') and n.endswith('.ko')}
 kernel=parse_symvers(T/'source/kernel/kernel-Module.symvers');peer=parse_symvers(T/'source/kernel/peer-Module.symvers')
 packaged={Path(n).stem:n for n in mods};problems=[];graph={n:set() for n in mods}
 for n,b in sorted(mods.items()):
  for sym in imports(b):
   if sym in kernel:continue
   if sym not in peer:problems.append({'module':n,'symbol':sym,'problem':'untracked'});continue
   owner=Path(peer[sym]['owner']).name
   for suffix in ('.ko','.o'):
    if owner.endswith(suffix):owner=owner[:-len(suffix)]
   provider=packaged.get(owner)
   if provider is None:
    if owner not in ('vmlinux','built-in'):problems.append({'module':n,'symbol':sym,'owner':peer[sym]['owner'],'problem':'provider not packaged'})
   elif provider!=n:graph[n].add(provider)
 init=(C/'init_kexecfull.c').read_text()
 active=[]
 for m in re.finditer(r'\n\tloadrep(?:_params)?\("(/modules/[^"]+)"',init):active.append(m.group(1))
 order={x:i for i,x in enumerate(active)}
 required=['/modules/qcom-scm.ko','/modules/secure_buffer.ko','/modules/iommu-logger.ko','/modules/qcom_iommu_util.ko']
 order_errors=[]
 if any(x not in order for x in required):order_errors.append('missing required active load')
 if '/modules/arm_smmu.ko' in order:order_errors.append('arm_smmu active load present')
 if '/modules/phy-msm-ssusb-qmp.ko' in order:order_errors.append('SSPHY active load present')
 secseq='\tloadrep("/modules/secure_buffer.ko");\n\tstagea_iommu_load_sequence();'
 if secseq not in init:order_errors.append('secure_buffer is not immediately followed by stagea sequence call')
 fstart=init.index('static void stagea_iommu_load_sequence(void)')
 fend=init.index('\n}\n',fstart)
 body=init[fstart:fend]
 if body.find('loadrep("/modules/iommu-logger.ko")')<0 or body.find('loadrep("/modules/qcom_iommu_util.ko")')<0 or body.find('loadrep("/modules/iommu-logger.ko")')>body.find('loadrep("/modules/qcom_iommu_util.ko")'):order_errors.append('stagea internal order is not iommu-logger then qcom_iommu_util')
 if 'hyp_assign_phys' in [s for s in imports(mods['modules/qcom_iommu_util.ko'])] and 'modules/secure_buffer.ko' not in graph['modules/qcom_iommu_util.ko']:order_errors.append('qcom_iommu_util secure_buffer dependency not closed')
 report={'result':'PASS' if not problems and not order_errors else 'FAIL','module_count':len(mods),'peer_dependencies':{n:sorted(x) for n,x in sorted(graph.items()) if x},'problems':problems,'order_errors':order_errors,'active_load_order':active,'stagea_positions':{x:order.get(x) for x in required},'secure_buffer_then_stagea_call':secseq in init,'arm_smmu_active_load':False,'ssphy_active_load':False,'note':'CRC equality itself is reported separately in candidate/module-abi-audit.json; this closure is topology/order only.'}
 (EV/'module-load-order-closure.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'result':report['result'],'order_errors':order_errors,'problems':len(problems)}))
 return bool(problems or order_errors)
if __name__=='__main__':raise SystemExit(main())
