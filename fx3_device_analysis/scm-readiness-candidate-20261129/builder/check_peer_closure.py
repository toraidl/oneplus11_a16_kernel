#!/usr/bin/env python3
"""Recompute packaged peer dependencies and review the exact S0 load order."""
import json,subprocess,tempfile
from pathlib import Path
TASK=Path(__file__).resolve().parents[1];OUT=TASK/'candidate';SRC=TASK/'source'
LOAD_ORDER=['qcom_ipc_logging','regmap-spmi','spmi-pmic-arb','qti-regmap-debugfs','qcom-spmi-pmic','rtc-pm8xxx','qcom-vadc-common','qcom-spmi-adc5','pinctrl-spmi-gpio','qcom_hwspinlock','smem','cmd-db','qcom_rpmh','clk-rpmh','gdsc-regulator','rpmh-regulator','clk-qcom','gcc-sm8250','qcom-scm','qcom-pdc','secure_buffer','socinfo','icc-debug','icc-bcm-voter','icc-rpmh','pinctrl-msm','pinctrl-kona','phy-msm-snps-hs','qpnp-smb5-main','usbpd','qpnp-pdphy']
def parse_symvers(path):
 out={}
 for line in path.read_text(errors='replace').splitlines():
  f=line.split('\t')
  if len(f)>=3 and f[0].startswith('0x'):out[f[1]]=f[2]
 return out
def parse_newc(data):
 rows=[];off=0
 while off+110<=len(data):
  h=data[off:off+110];f=[int(h[6+i*8:14+i*8],16) for i in range(13)];ns,sz=f[11],f[6];no=off+110
  name=data[no:no+ns-1].decode();po=(no+ns+3)&~3;end=po+sz;rows.append((name,data[po:end]));off=(end+3)&~3
  if name=='TRAILER!!!':return rows
 raise ValueError('bad cpio')
def imports(blob):
 with tempfile.TemporaryDirectory(prefix='scm-closure-') as td:
  p=Path(td)/'m.ko';p.write_bytes(blob)
  r=subprocess.run(['modprobe','--show-modversions',str(p)],capture_output=True,text=True,check=True)
 return [x.split()[1] for x in r.stdout.splitlines() if len(x.split())>=2 and x.split()[0].startswith('0x')]
def main():
 rows=parse_newc((OUT/'initramfs-kcap.cpio').read_bytes());modules={n:b for n,b in rows if n.startswith('modules/') and n.endswith('.ko')}
 packaged={Path(n).stem:n for n in modules};kernel=parse_symvers(SRC/'kernel/kernel-Module.symvers');peer=parse_symvers(OUT/'actual-peer.Module.symvers')
 graph={n:set() for n in modules};problems=[]
 for n,b in sorted(modules.items()):
  for sym in imports(b):
   if sym in kernel:continue
   if sym not in peer:problems.append({'module':n,'symbol':sym,'problem':'untracked'});continue
   owner=Path(peer[sym]).name
   for suffix in ('.ko','.o'):
    if owner.endswith(suffix):owner=owner[:-len(suffix)]
   provider=packaged.get(owner)
   if provider is None:
    if owner not in ('vmlinux','built-in'):problems.append({'module':n,'symbol':sym,'owner':peer[sym],'problem':'provider not packaged'})
   elif provider!=n:graph[n].add(provider)
 order_problems=[];position={x:i for i,x in enumerate(LOAD_ORDER)}
 if len(LOAD_ORDER)!=31 or len(set(LOAD_ORDER))!=31:order_problems.append('load order is not 31 unique modules')
 for stem in LOAD_ORDER:
  n='modules/'+stem+'.ko'
  if n not in modules:order_problems.append(f'{n} missing from package');continue
  for dep in graph[n]:
   dstem=Path(dep).stem
   if dstem not in position:order_problems.append(f'{n} depends on unpacked/ unordered {dep}')
   elif position[dstem]>=position[stem]:order_problems.append(f'{n} loads before dependency {dep}')
 if 'modules/phy-msm-ssusb-qmp.ko' not in modules:order_problems.append('SSPHY payload missing')
 if 'phy-msm-ssusb-qmp' in LOAD_ORDER:order_problems.append('SSPHY unexpectedly in load order')
 result={'result':'PASS' if not problems and not order_problems else 'FAIL','module_count':len(modules),'load_order_count':len(LOAD_ORDER),'packaged_not_loaded':['modules/phy-msm-ssusb-qmp.ko'],'modules':{n:sorted(x) for n,x in sorted(graph.items())},'load_order':['modules/'+x+'.ko' for x in LOAD_ORDER],'peer_dependencies_are_packaged':not problems,'load_order_closure_valid':not order_problems,'problems':problems,'order_problems':order_problems,'kernel_first':True,'independently_recomputed':True,'actual_peer_symvers':'candidate/actual-peer.Module.symvers'}
 (OUT/'module-dependency-closure.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'result':result['result'],'modules':len(modules),'load_order':len(LOAD_ORDER),'edges':sum(len(x) for x in graph.values()),'problems':len(problems),'order_problems':len(order_problems)}))
 if problems or order_problems:raise SystemExit(1)
if __name__=='__main__':main()
