#!/usr/bin/env python3
import sys,json
from pathlib import Path

def parse(p):
 d={}
 for line in Path(p).read_text(errors='replace').splitlines():
  f=line.split('\t')
  if len(f)>=2 and f[0].startswith('0x'): d[f[1]]=f[0]
 return d
a=parse(sys.argv[1]); b=parse(sys.argv[2])
out={
 'left':sys.argv[1], 'right':sys.argv[2],
 'left_symbols':len(a),'right_symbols':len(b),
 'added_in_right':sorted(set(b)-set(a)), 'removed_in_right':sorted(set(a)-set(b)),
 'crc_drift':sorted(({'symbol':k,'left':a[k],'right':b[k]} for k in set(a)&set(b) if a[k]!=b[k]), key=lambda r:r['symbol']),
}
out['identical_symbol_crc_map']=not out['added_in_right'] and not out['removed_in_right'] and not out['crc_drift']
print(json.dumps(out,indent=2,sort_keys=True))
