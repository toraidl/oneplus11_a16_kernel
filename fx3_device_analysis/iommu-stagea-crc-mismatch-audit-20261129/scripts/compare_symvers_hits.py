#!/usr/bin/env python3
"""Compare target-CRC-containing symvers files against frozen b728 symvers."""
from __future__ import annotations
import json
from pathlib import Path

AUD=Path('/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129')
FROZ=Path('/home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129/source/kernel/kernel-Module.symvers')
INV=AUD/'raw/kernel-build-symvers-dist-inventory.json'


def parse(path):
    rows=[]; by_key={}; by_sym={}
    for n,line in enumerate(path.read_text(errors='replace').splitlines(),1):
        f=line.split('\t')
        if len(f)<3 or not f[0].startswith('0x'): continue
        row={'line':n,'crc':f[0].lower(),'symbol':f[1],'owner':f[2],'export':f[3] if len(f)>3 else ''}
        rows.append(row); by_key[(row['symbol'],row['owner'])]=row; by_sym.setdefault(row['symbol'],[]).append(row)
    return rows,by_key,by_sym


def compare(a_rows,a_key,b_rows,b_key):
    # a frozen reference, b candidate. Compare owner-sensitive keys.
    ak=set(a_key); bk=set(b_key)
    common=ak&bk
    crcdiff=[]
    for k in sorted(common):
        if a_key[k]['crc'] != b_key[k]['crc']:
            crcdiff.append({'symbol':k[0],'owner':k[1],'frozen_crc':a_key[k]['crc'],'candidate_crc':b_key[k]['crc'],
                            'frozen_line':a_key[k]['line'],'candidate_line':b_key[k]['line']})
    missing=[{'symbol':k[0],'owner':k[1],'frozen_crc':a_key[k]['crc']} for k in sorted(ak-bk)]
    added=[{'symbol':k[0],'owner':k[1],'candidate_crc':b_key[k]['crc']} for k in sorted(bk-ak)]
    a_v={k:v for k,v in a_key.items() if k[1]=='vmlinux'}
    b_v={k:v for k,v in b_key.items() if k[1]=='vmlinux'}
    av=set(a_v); bv=set(b_v)
    vdiff=[]
    for k in sorted(av&bv):
        if a_v[k]['crc'] != b_v[k]['crc']:
            vdiff.append({'symbol':k[0],'frozen_crc':a_v[k]['crc'],'candidate_crc':b_v[k]['crc'],
                          'frozen_line':a_v[k]['line'],'candidate_line':b_v[k]['line']})
    return {
      'all_rows': {'candidate_rows':len(b_rows),'frozen_rows':len(a_rows),'common':len(common),'crcdiff_count':len(crcdiff),
                   'missing_count':len(missing),'added_count':len(added),'crcdiff':crcdiff,
                   'missing_first100':missing[:100],'added_first100':added[:100]},
      'vmlinux_rows': {'candidate_rows':len(b_v),'frozen_rows':len(a_v),'common':len(av&bv),'crcdiff_count':len(vdiff),
                       'missing_count':len(av-bv),'added_count':len(bv-av),'crcdiff':vdiff,
                       'missing_first100':[{'symbol':k[0],'frozen_crc':a_v[k]['crc']} for k in sorted(av-bv)][:100],
                       'added_first100':[{'symbol':k[0],'candidate_crc':b_v[k]['crc']} for k in sorted(bv-av)][:100]}
    }


def main():
    inv=json.loads(INV.read_text())
    hit_paths=[]
    for h in inv['crc_hits']:
        if h['path'] not in hit_paths: hit_paths.append(h['path'])
    frozen_rows,frozen_key,frozen_sym=parse(FROZ)
    groups={}
    for r in inv['symvers']:
        if r['path'] not in hit_paths: continue
        sha=r.get('sha256','')
        groups.setdefault(sha,[]).append(r['path'])
    result={'frozen':str(FROZ),'groups':[]}
    for sha,paths in sorted(groups.items(), key=lambda kv: kv[1][0]):
        canonical=paths[0]
        rows,key,sym=parse(Path(canonical))
        cmpres=compare(frozen_rows,frozen_key,rows,key)
        targets={}
        for symname in ['iommu_get_msi_cookie','iommu_put_dma_cookie','module_layout']:
            row=key.get((symname,'vmlinux'))
            targets[symname]=row
        result['groups'].append({'sha256':sha,'canonical_path':canonical,'paths':paths,'target_rows':targets,
                                 'comparison_to_frozen':cmpres})
    (AUD/'raw/target-hit-symvers-comparisons.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    for g in result['groups']:
        print(g['sha256'],len(g['paths']),'paths')
        print(' canonical',g['canonical_path'])
        print(' vmlinux crcdiff/missing/added',g['comparison_to_frozen']['vmlinux_rows']['crcdiff_count'],
              g['comparison_to_frozen']['vmlinux_rows']['missing_count'],g['comparison_to_frozen']['vmlinux_rows']['added_count'],
              'all',g['comparison_to_frozen']['all_rows']['crcdiff_count'],
              g['comparison_to_frozen']['all_rows']['missing_count'],g['comparison_to_frozen']['all_rows']['added_count'])
        print(' first vmlinux crcdiff',g['comparison_to_frozen']['vmlinux_rows']['crcdiff'][:8])

if __name__=='__main__': main()
