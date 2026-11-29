#!/usr/bin/env python3
"""Validate DT clock numeric specifiers against the actual gcc-sm8250.ko ELF relocation table.

This deliberately does not trust dt-bindings headers.  It decodes the local symbol
extent of gcc_sm8250_clocks and the R_AARCH64_ABS64 relocations that populate its
slots, then requires the PCIe TBU DT clock to resolve to slot/object index 4.
"""
from __future__ import annotations
import argparse,json,re,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fdtlib import FDT,sha256_file

APPS='/soc/apps-smmu@15000000'
PCIE=APPS+'/anoc_1_pcie_tbu@151a1000'
GCC='/soc/qcom,gcc@100000'

def readelf(args,path):
    r=subprocess.run(['readelf']+args+[str(path)],text=True,capture_output=True)
    if r.returncode: raise RuntimeError('readelf failed: '+r.stderr)
    return r.stdout

def parse_symbols(text):
    syms=[]
    rx=re.compile(r'^\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+OBJECT\s+\S+\s+DEFAULT\s+(\d+)\s+(\S+)')
    for line in text.splitlines():
        m=rx.match(line)
        if m:
            syms.append({'value':int(m.group(1),16),'size':int(m.group(2)),'shndx':int(m.group(3)),'name':m.group(4)})
    return syms

def parse_data_relocations(text):
    insec=False; out=[]
    rx=re.compile(r'^([0-9a-f]{16})\s+\S+\s+(R_AARCH64_ABS64)\s+[0-9a-f]{16}\s+\.data\s+\+\s+([0-9a-f]+)')
    for line in text.splitlines():
        if line.startswith("Relocation section '.rela.data.gcc_sm8250_driver'"):
            insec=True; continue
        if insec and line.startswith('Relocation section '):
            break
        if insec:
            m=rx.match(line.strip())
            if m: out.append({'offset':int(m.group(1),16),'type':m.group(2),'target':int(m.group(3),16)})
    return out

def container(symbols,target):
    candidates=[]
    for s in symbols:
        if s['size'] and s['value'] <= target < s['value'] + s['size']:
            candidates.append(s)
    if not candidates: return None
    # Nested/local data can overlap in LTO output; choose the innermost object.
    candidates.sort(key=lambda s:(s['size'],-s['value']))
    s=candidates[0]
    return {'name':s['name'],'object_offset':hex(target-s['value']),'object_value':hex(s['value']),'object_size':s['size']}

def decode_clock_table(elf):
    symtext=readelf(['-sW'],elf); reltext=readelf(['-rW'],elf)
    syms=parse_symbols(symtext)
    tabs=[s for s in syms if s['name']=='gcc_sm8250_clocks']
    if len(tabs)!=1: raise RuntimeError('gcc_sm8250_clocks symbol count '+str(len(tabs)))
    tab=tabs[0]
    slots={}
    for r in parse_data_relocations(reltext):
        if tab['value'] <= r['offset'] < tab['value']+tab['size']:
            if (r['offset']-tab['value'])%8: raise RuntimeError('unaligned clock-table relocation')
            idx=(r['offset']-tab['value'])//8
            tgt=container(syms,r['target'])
            slots[idx]={**r,'slot_offset':hex(r['offset']),'resolved':tgt}
    return {'elf_sha256':sha256_file(elf),'table':{'symbol_value':hex(tab['value']),'size':tab['size'],'slot_count':tab['size']//8},'slots':slots,'symbol_count':len(syms)}

def validate(elf,dtb):
    decoded=decode_clock_table(elf)
    errors=[]
    for idx,want in [(3,'gpll9'),(4,'gcc_aggre_noc_pcie_tbu_clk')]:
        r=decoded['slots'].get(idx)
        nm=(r or {}).get('resolved',{}).get('name') if r else None
        if nm != want: errors.append(f'ELF slot {idx} resolves to {nm}, expected {want}')
    tr=FDT(dtb)
    spec=tr.parse_specifiers(PCIE,'clocks','#clock-cells')
    actual={'dtb_sha256':sha256_file(dtb),'pcie_clock_spec':spec}
    if len(spec)!=1 or spec[0]['provider']!=GCC:
        errors.append('PCIe TBU clock is not a single GCC reference: '+repr(spec))
    elif spec[0]['args']==[3]:
        errors.append('PCIe TBU uses stale specifier 3; actual ELF slot 3 is gpll9, not gcc_aggre_noc_pcie_tbu_clk')
    elif spec[0]['args']!=[4]:
        errors.append('PCIe TBU specifier is not 4: '+repr(spec[0]['args']))
    result={'result':'FAIL' if errors else 'PASS','errors':errors,'actual':actual,'elf_evidence':{
      'elf_sha256':decoded['elf_sha256'],'table':decoded['table'],
      'slot3':decoded['slots'].get(3),'slot4':decoded['slots'].get(4)},
      'not_header_only':True}
    return result

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('gcc_elf'); ap.add_argument('dtb'); ap.add_argument('--json-out')
    a=ap.parse_args()
    res=validate(Path(a.gcc_elf),Path(a.dtb))
    text=json.dumps(res,indent=2,sort_keys=True)+'\n'
    if a.json_out: Path(a.json_out).write_text(text)
    print(text,end='')
    return 0 if res['result']=='PASS' else 2
if __name__=='__main__': sys.exit(main())
