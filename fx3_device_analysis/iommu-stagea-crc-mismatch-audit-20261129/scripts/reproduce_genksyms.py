#!/usr/bin/env python3
"""Privately reproduce dma-iommu genksyms expansions without compiling objects.

Runs clang only in preprocess-only mode (-E, stdout captured in this audit
directory) and genksyms with outputs confined to this audit directory.  No
object, module, kernel, dependency file, or build-tree output is produced.
"""
from __future__ import annotations

import hashlib
import json
import os
import shlex
import subprocess
from pathlib import Path

AUD=Path('/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129')
CTL=Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled')
CLANG=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang')
GENKSYMS=CTL/'scripts/genksyms/genksyms'
CMDFILE=CTL/'drivers/iommu/.dma-iommu.o.cmd'
SRC=CTL/'drivers/iommu/dma-iommu.c'
EXACT_AUTOCONF=CTL/'include/generated/autoconf.h'


def sha(p: Path):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()


def parse_cmd():
    line=CMDFILE.read_text(errors='replace').splitlines()[0]
    cmd=line.split(':=',1)[1].strip()
    args=shlex.split(cmd)
    if args[0] != 'clang':
        raise ValueError(args[0])
    out=[]
    skip_next=False
    source=None
    i=1
    while i < len(args):
        a=args[i]
        if skip_next:
            skip_next=False; i+=1; continue
        if a.startswith('-Wp,-MMD'):
            i+=1; continue
        if a == '-c':
            i+=1; continue
        if a == '-o':
            skip_next=True; i+=1; continue
        if a.endswith('.c') and (CTL/a).exists():
            source=a; i+=1; continue
        out.append(a); i+=1
    if source is None:
        # In this cmd the source is the final drivers/iommu/dma-iommu.c token;
        # if path resolution failed because it is absolute, still recognize it.
        for a in args:
            if a.endswith('drivers/iommu/dma-iommu.c'):
                source=a
    if source is None:
        raise ValueError('source not found')
    return out, source


def make_autoconf_variants():
    exact=(AUD/'genksyms/exact/include/generated/autoconf.h')
    dist=(AUD/'genksyms/dist-no-kexec/include/generated/autoconf.h')
    exact.parent.mkdir(parents=True,exist_ok=True)
    dist.parent.mkdir(parents=True,exist_ok=True)
    text=EXACT_AUTOCONF.read_text()
    exact.write_text(text)
    lines=[]
    insertions={
      '#define CONFIG_CC_CAN_LINK 1':False,
      '#define CONFIG_CC_CAN_LINK_STATIC 1':False,
      '#define CONFIG_UAPI_HEADER_TEST 1':False,
    }
    drop_prefixes=('CONFIG_KEXEC ','CONFIG_KEXEC_FILE ','CONFIG_KEXEC_CORE ','CONFIG_CRASH_CORE ')
    for line in text.splitlines():
        if any(line.startswith('#define '+p) for p in drop_prefixes):
            continue
        if line.startswith('#define CONFIG_PAHOLE_VERSION '):
            line='#define CONFIG_PAHOLE_VERSION 123'
        lines.append(line)
    # Append toolchain/UAPI-only differences so the synthesized header matches
    # all nine frozen-vs-dist config key differences at macro level.  These do
    # not alter C type layouts; the KEXEC/CRASH removals are the material type
    # conditional change.
    lines.extend(k for k in insertions)
    dist.write_text('\n'.join(lines)+'\n')
    return exact,dist


def run_case(name:str, autoconf:Path, args:list[str], source:str):
    case=AUD/'genksyms'/name
    case.mkdir(parents=True,exist_ok=True)
    pre=case/'dma-iommu.preprocessed.i'
    symvers=case/'dma-iommu.o.symversions'
    symtypes=case/'dma-iommu.symtypes'
    stderr=case/'command.stderr.txt'
    meta=case/'commands.json'
    cpp=[str(CLANG),'-E','-D__GENKSYMS__','-I'+str(autoconf.parent.parent)] + args + [source]
    # The overlay -I is first so <generated/autoconf.h> resolves inside AUD.
    gencmd=[str(GENKSYMS),'-T',str(symtypes)]
    meta.write_text(json.dumps({'cwd':str(CTL),'cpp':cpp,'genksyms':gencmd,'note':'clang is -E preprocess-only; no object output'},indent=2)+'\n')
    with pre.open('wb') as out, stderr.open('wb') as err:
        p=subprocess.run(cpp,cwd=CTL,stdout=out,stderr=err)
    if p.returncode:
        raise RuntimeError(f'preprocess failed rc={p.returncode}; see {stderr}')
    with pre.open('rb') as inp, symvers.open('wb') as out, stderr.open('ab') as err:
        g=subprocess.run(gencmd,cwd=CTL,stdin=inp,stdout=out,stderr=err)
    if g.returncode:
        raise RuntimeError(f'genksyms failed rc={g.returncode}; see {stderr}')
    return {'name':name,'preprocessed':pre,'symvers':symvers,'symtypes':symtypes,'stderr':stderr,
            'sha256':{x: sha(y) for x,y in [('preprocessed',pre),('symversions',symvers),('symtypes',symtypes)]}}


def main():
    args,source=parse_cmd()
    exact,dist=make_autoconf_variants()
    results=[]
    results.append(run_case('exact-controlled',exact,args,source))
    results.append(run_case('dist-no-kexec',dist,args,source))
    summary={'results':[],'exact_autoconf_sha256':sha(EXACT_AUTOCONF),'synthesized_dist_autoconf_sha256':sha(dist)}
    for r in results:
        rows={}
        for line in r['symvers'].read_text().splitlines():
            if '=' in line:
                k,v=line.split('=',1); rows[k.strip()]=v.strip().rstrip(';')
        r['target_crcs']=rows
        summary['results'].append({'name':r['name'],'sha256':r['sha256'],'target_crcs':rows,
                                   'paths':{k:str(v) for k,v in r.items() if isinstance(v,Path)}})
    (AUD/'raw/genksyms-private-reproduction-summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
    print(json.dumps(summary,indent=2,sort_keys=True))

if __name__=='__main__': main()
