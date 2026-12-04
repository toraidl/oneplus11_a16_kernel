#!/usr/bin/env python3
"""Check that every undefined module symbol is supplied by the kernel or packaged peer modules."""
import subprocess, sys
from pathlib import Path

STAGE=Path(__file__).resolve().parent
LLVM=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-nm')
symfiles=[Path('/tmp/e5-wifi-out/Module.symvers'),STAGE/'work/wlan-src/platform/Module.symvers',STAGE/'work/wlan-src/qcacld-3.0/Module.symvers',STAGE/'work/stage6-extra.symvers']
exports=set()
for sf in symfiles:
    if sf.exists():
        for line in sf.read_text(errors='replace').splitlines():
            parts=line.split('\t')
            if len(parts)>=2: exports.add(parts[1])
fail=False; out=[]
for ko in sorted((STAGE/'ko').glob('*.ko')):
    r=subprocess.run([str(LLVM),'-u',str(ko)],text=True,capture_output=True)
    if r.returncode: raise SystemExit(f'llvm-nm failed on {ko}: {r.stderr}')
    undef=sorted({line.split()[-1] for line in r.stdout.splitlines() if line.strip()})
    missing=[s for s in undef if s not in exports]
    out.append(f'== {ko.name}: undefined={len(undef)} resolved={len(undef)-len(missing)} unresolved={len(missing)}')
    out.extend('  '+s for s in missing)
    if missing: fail=True
text='\n'.join(out)+'\n'
(STAGE/'ko'/'unresolved-symbols.txt').write_text(text)
print(text,end='')
sys.exit(1 if fail else 0)
