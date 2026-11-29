#!/usr/bin/env python3
"""Independently compute peer-module dependency closure for the packed 32 modules."""
import json,subprocess,tempfile
from pathlib import Path
TASK=Path(__file__).resolve().parents[1]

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
def imports(blob,path):
 with tempfile.TemporaryDirectory(prefix='fx3-closure-') as td:
  p=Path(td)/'m.ko';p.write_bytes(blob)
  r=subprocess.run(['modprobe','--show-modversions',str(p)],capture_output=True,text=True,check=True)
 return [x.split()[1] for x in r.stdout.splitlines() if len(x.split())>=2 and x.split()[0].startswith('0x')]
def main():
 rows=parse_newc((TASK/'candidate/initramfs-kcap.cpio').read_bytes())
 modules={n:b for n,b in rows if n.startswith('modules/') and n.endswith('.ko')}
 packaged={Path(n).stem:n for n in modules}
 kernel=parse_symvers(TASK/'source/kernel/kernel-Module.symvers')
 peer=parse_symvers(TASK/'source/kernel/peer-Module.symvers')
 graph={n:set() for n in modules};problems=[]
 for n,b in sorted(modules.items()):
  for sym in imports(b,n):
   if sym in kernel:continue
   if sym not in peer:problems.append({'module':n,'symbol':sym,'problem':'untracked'});continue
   owner=Path(peer[sym]).name
   for suffix in ('.ko','.o'):
    if owner.endswith(suffix):owner=owner[:-len(suffix)]
   provider=packaged.get(owner)
   if provider is None:
    if owner not in ('vmlinux','built-in'):problems.append({'module':n,'symbol':sym,'owner':peer[sym],'problem':'provider not packaged'})
   elif provider!=n:graph[n].add(provider)
 if problems:raise RuntimeError(json.dumps(problems[:16]))
 result={'module_count':len(modules),'modules':{n:sorted(x) for n,x in sorted(graph.items())},'peer_dependencies_are_packaged':True,'kernel_first':True,'independently_recomputed':True}
 old=json.loads((TASK/'candidate/module-dependency-closure.json').read_text()) if (TASK/'candidate/module-dependency-closure.json').exists() else None
 (TASK/'candidate/module-dependency-closure.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'result':'PASS','modules':len(modules),'edges':sum(len(x) for x in graph.values())}))
if __name__=='__main__':main()
