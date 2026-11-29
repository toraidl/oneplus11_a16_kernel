#!/usr/bin/env python3
"""Independent boot-v2/newc readback comparison for r1, old S0, and tested 7216."""
from __future__ import annotations
import gzip,hashlib,json,struct
from pathlib import Path

TASK=Path(__file__).resolve().parents[1]
OLD=Path('/home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129')
R1IMG=TASK/'candidate/usb-cascade-repair.img'
OLDIMG=OLD/'candidate/usb-cascade-repair.img'
BASEIMG=TASK/'source/tested-7216-baseline/usb-cascade-repair.img'
EXPECTED_DTB='2544c3edd70d34b3e461eea624eddddf3cf5fcb37e5055b4d588a10099cc9611'
EXPECTED_SCM='8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445'

def sha(b):return hashlib.sha256(b).hexdigest()
def unpack_bootv2(path):
    b=path.read_bytes()
    if b[:8]!=b'ANDROID!':raise ValueError(f'{path}: bad boot magic')
    ks,ka,rs,ra,ss,sa,ta,pg,ver=struct.unpack_from('<9I',b,8)
    if (ver,pg,ss)!=(2,4096,0):raise ValueError(f'{path}: not boot-v2/4096/no-second')
    cmd=b[64:576].split(b'\0',1)[0]+b[608:1632].split(b'\0',1)[0]
    ds,=struct.unpack_from('<I',b,1648)
    align=lambda n:(n+pg-1)//pg*pg
    ko=pg;ro=ko+align(ks);do=ro+align(rs)
    if len(b)!=do+align(ds):raise ValueError(f'{path}: length mismatch {len(b)} != {do+align(ds)}')
    pads={
      'kernel_padding_zero':not any(b[ko+ks:ro]),
      'ramdisk_padding_zero':not any(b[ro+rs:do]),
      'dtb_padding_zero':not any(b[do+ds:do+align(ds)]),
    }
    return {'path':str(path),'bytes':b,'sha256':sha(b),'header':b[:1660],'kernel':b[ko:ko+ks],'ramdisk_gzip':b[ro:ro+rs],'dtb':b[do:do+ds],'cmdline':cmd,'sizes':{'kernel':ks,'ramdisk':rs,'dtb':ds},'offsets':{'kernel':ko,'ramdisk':ro,'dtb':do},'padding':pads}

def parse_newc(raw):
    entries={};order=[];off=0
    while off+110<=len(raw):
        h=raw[off:off+110]
        if h[:6]!=b'070701':raise ValueError(f'bad newc magic at {off}')
        fields=[int(h[6+i*8:14+i*8],16) for i in range(13)]
        mode,size,nsize=fields[1],fields[6],fields[11]
        no=off+110
        name=raw[no:no+nsize-1].decode()
        po=(no+nsize+3)&~3;end=po+size;nxt=(end+3)&~3
        if name in entries:raise ValueError('duplicate newc entry '+name)
        entries[name]={'fields':fields,'mode':mode,'payload':raw[po:end],'sha256':sha(raw[po:end])}
        order.append(name);off=nxt
        if name=='TRAILER!!!':
            if any(raw[off:]):raise ValueError('nonzero bytes after newc trailer')
            return entries,order
    raise ValueError('missing newc trailer')

def cpio_from_boot(x):
    return parse_newc(gzip.decompress(x['ramdisk_gzip']))

def compare_pair(r1,other):
    rc,ro=cpio_from_boot(r1);oc,oo=cpio_from_boot(other)
    common=sorted(set(rc)&set(oc))
    payload_changed=[n for n in common if rc[n]['payload']!=oc[n]['payload']]
    nonino_meta_changed=[n for n in common if rc[n]['fields'][1:]!=oc[n]['fields'][1:]]
    modules=sorted(n for n in rc if n.startswith('modules/') and n.endswith('.ko'))
    module_payloads_equal=all(rc[n]['payload']==oc[n]['payload'] for n in modules if n in oc) and len(modules)==len([n for n in oc if n.startswith('modules/') and n.endswith('.ko')])
    hdrdiff=[i for i in range(1660) if r1['header'][i]!=other['header'][i]]
    return {
      'other_image':other['path'],'other_image_sha256':other['sha256'],
      'kernel_byte_identical':r1['kernel']==other['kernel'],'kernel_sha256':sha(r1['kernel']),
      'cmdline_byte_identical':r1['cmdline']==other['cmdline'],'cmdline_sha256':sha(r1['cmdline']),
      'dtb_byte_identical':r1['dtb']==other['dtb'],'r1_dtb_sha256':sha(r1['dtb']),'other_dtb_sha256':sha(other['dtb']),
      'ramdisk_gzip_sha256':{'r1':sha(r1['ramdisk_gzip']),'other':sha(other['ramdisk_gzip'])},
      'header_differing_byte_offsets':hdrdiff,
      'padding':r1['padding'],
      'cpio_entry_count_including_trailer':{'r1':len(rc),'other':len(oc)},'cpio_entry_count_excluding_trailer':{'r1':len(rc)-1,'other':len(oc)-1},'trailer_entry_counted_in_parser':True,'cpio_entry_names_equal':set(rc)==set(oc),'cpio_entry_order_equal':ro==oo,
      'only_in_r1':sorted(set(rc)-set(oc)),'only_in_other':sorted(set(oc)-set(rc)),
      'payload_changed_paths':payload_changed,'metadata_changed_paths_excluding_ino':nonino_meta_changed,
      'module_count':len(modules),'all_32_module_payloads_byte_identical':len(modules)==32 and module_payloads_equal,
      'qcom_scm_sha256':rc['modules/qcom-scm.ko']['sha256'],'qcom_scm_byte_identical':rc['modules/qcom-scm.ko']['payload']==oc['modules/qcom-scm.ko']['payload'],
      'modules_dep_byte_identical':rc['modules.dep']['payload']==oc['modules.dep']['payload'],
      'rkernel_byte_identical':rc['rkernel']['payload']==oc['rkernel']['payload'],
      'rinitrd_byte_identical':rc['rinitrd']['payload']==oc['rinitrd']['payload'],
      'rkernel_sha256':rc['rkernel']['sha256'],'rinitrd_sha256':rc['rinitrd']['sha256'],
    }

def main():
    r1=unpack_bootv2(R1IMG);old=unpack_bootv2(OLDIMG);base=unpack_bootv2(BASEIMG)
    oldcmp=compare_pair(r1,old);basecmp=compare_pair(r1,base)
    checks={
      'r1_vs_old_only_init_payload_changed':oldcmp['payload_changed_paths']==['init'],
      'r1_vs_old_all_32_modules_identical':oldcmp['all_32_module_payloads_byte_identical'],
      'r1_vs_old_qcom_scm_expected_and_identical':oldcmp['qcom_scm_sha256']==EXPECTED_SCM and oldcmp['qcom_scm_byte_identical'],
      'r1_vs_old_kernel_cmdline_dtb_identical':oldcmp['kernel_byte_identical'] and oldcmp['cmdline_byte_identical'] and oldcmp['dtb_byte_identical'],
      'r1_dtb_expected':sha(r1['dtb'])==EXPECTED_DTB,
      'r1_vs_old_dep_rkernel_rinitrd_identical':oldcmp['modules_dep_byte_identical'] and oldcmp['rkernel_byte_identical'] and oldcmp['rinitrd_byte_identical'],
      'r1_vs_7216_only_init_and_qcom_scm_payload_changed':sorted(basecmp['payload_changed_paths'])==['init','modules/qcom-scm.ko'],
      'r1_vs_7216_kernel_cmdline_identical':basecmp['kernel_byte_identical'] and basecmp['cmdline_byte_identical'],
      'r1_vs_7216_dep_rkernel_rinitrd_identical':basecmp['modules_dep_byte_identical'] and basecmp['rkernel_byte_identical'] and basecmp['rinitrd_byte_identical'],
      'entry_order_and_names_equal_both':oldcmp['cpio_entry_order_equal'] and basecmp['cpio_entry_order_equal'] and oldcmp['cpio_entry_names_equal'] and basecmp['cpio_entry_names_equal'],
      'padding_zero':all(r1['padding'].values()),
    }
    report={'result':'PASS' if all(checks.values()) else 'FAIL','r1_image_sha256':r1['sha256'],'r1_init_payload_sha256':cpio_from_boot(r1)[0]['init']['sha256'],'r1_cpio_sha256':sha(gzip.decompress(r1['ramdisk_gzip'])),'checks':checks,'r1_vs_old_s0':oldcmp,'r1_vs_tested_7216':basecmp}
    (TASK/'evidence/readback-compare.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    lines=[
      'INDEPENDENT BOOT-V2/NEWC READBACK COMPARISON',
      'r1_image_sha256 '+r1['sha256'],
      'r1_cpio_sha256 '+report['r1_cpio_sha256'],
      'r1_init_payload_sha256 '+report['r1_init_payload_sha256'],
      'result '+report['result'],
      '',
      '[r1 vs old S0]',
      'payload_changed_paths '+repr(oldcmp['payload_changed_paths']),
      'kernel_byte_identical '+str(oldcmp['kernel_byte_identical']),
      'cmdline_byte_identical '+str(oldcmp['cmdline_byte_identical']),
      'dtb_byte_identical '+str(oldcmp['dtb_byte_identical'])+' sha256 '+oldcmp['r1_dtb_sha256'],
      'all_32_module_payloads_byte_identical '+str(oldcmp['all_32_module_payloads_byte_identical']),
      'qcom_scm_sha256 '+oldcmp['qcom_scm_sha256']+' identical '+str(oldcmp['qcom_scm_byte_identical']),
      'modules.dep rkernel rinitrd identical '+str((oldcmp['modules_dep_byte_identical'],oldcmp['rkernel_byte_identical'],oldcmp['rinitrd_byte_identical'])),
      'cpio entries including/excluding TRAILER '+str((oldcmp['cpio_entry_count_including_trailer'],oldcmp['cpio_entry_count_excluding_trailer']))+' order_equal '+str(oldcmp['cpio_entry_order_equal']),
      'header_differing_byte_offsets '+repr(oldcmp['header_differing_byte_offsets']),
      '',
      '[r1 vs tested 7216 baseline]',
      'payload_changed_paths '+repr(basecmp['payload_changed_paths']),
      'kernel_byte_identical '+str(basecmp['kernel_byte_identical']),
      'cmdline_byte_identical '+str(basecmp['cmdline_byte_identical']),
      'dtb r1 '+basecmp['r1_dtb_sha256']+' baseline '+basecmp['other_dtb_sha256'],
      'all_32_module_payloads_byte_identical '+str(basecmp['all_32_module_payloads_byte_identical']),
      'qcom_scm_sha256 '+basecmp['qcom_scm_sha256'],
      'modules.dep rkernel rinitrd identical '+str((basecmp['modules_dep_byte_identical'],basecmp['rkernel_byte_identical'],basecmp['rinitrd_byte_identical'])),
      'cpio entries including/excluding TRAILER '+str((basecmp['cpio_entry_count_including_trailer'],basecmp['cpio_entry_count_excluding_trailer']))+' order_equal '+str(basecmp['cpio_entry_order_equal']),
      'header_differing_byte_offsets '+repr(basecmp['header_differing_byte_offsets']),
      '',
      '[checks]',
    ]
    lines += [k+' '+str(v) for k,v in sorted(checks.items())]
    text='\n'.join(lines)+'\n'
    (TASK/'logs/readback-compare.txt').write_text(text)
    print(text,end='')
    if report['result']!='PASS':raise SystemExit(1)
if __name__=='__main__':main()
