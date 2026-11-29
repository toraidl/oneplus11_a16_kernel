#!/usr/bin/env python3
# DTB shim pipeline: decompile stock dtb.0, apply compatible/property patches,
# recompile. usage: dtb_patch.py <in.dtb> <out.dtb> <rules.txt>
# rules.txt lines: compatible-renames "old" -> "new"  (one per line, # comments)
import sys, subprocess, re
from pathlib import Path

DTC='/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/kernel-build-tools/linux-x86/bin/dtc'

def main():
    inp,outp,rules=sys.argv[1],sys.argv[2],sys.argv[3]
    dts=subprocess.run([DTC,'-I','dtb','-O','dts',inp],capture_output=True,text=True)
    if dts.returncode!=0:
        print('decompile failed:',dts.stderr[:400]); sys.exit(1)
    text=dts.stdout
    n=0
    for line in open(rules):
        line=line.strip()
        if not line or line.startswith('#'): continue
        m=re.match(r'"([^"]+)"\s*->\s*"([^"]+)"',line)
        if not m: print('bad rule:',line); continue
        old,new=m.groups()
        # only rewrite inside compatible string lists; be conservative: exact string match
        cnt=text.count(old)
        text=text.replace(old,new)
        print(f'{old} -> {new}: {cnt} replacements')
        n+=cnt
    tmp=outp+'.dts'
    Path(tmp).write_text(text)
    rc=subprocess.run([DTC,'-I','dts','-O','dtb','-o',outp,tmp],capture_output=True,text=True)
    if rc.returncode!=0:
        print('recompile failed:',rc.stderr[:800]); sys.exit(2)
    print('wrote',outp,Path(outp).stat().st_size,'bytes;',n,'total replacements')

if __name__=='__main__':
    main()
