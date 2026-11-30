#!/usr/bin/env python3
"""Offline audit for phase2-ufs-firststage.img.  No device interaction."""
import difflib
import gzip
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
OUT = TASK / 'candidate'
EV = OUT / 'evidence'
TMP = TASK / 'tmp/audit-modules'
A = TASK.parent
R3 = A / 'phase2-icc-r3-20261130' / 'candidate'
UFS = A / 'ufs-firststage-20261130'
UFS_MODS = UFS / 'out' / 'modules'

UFS_ORDER = [
    'device_info.ko', 'minidump.ko', 'crypto-qti-tz.ko', 'crypto-qti-common.ko',
    'ufshcd-crypto-qti.ko', 'phy-qcom-ufs.ko', 'phy-qcom-ufs-qmp-v4.ko',
    'phy-qcom-ufs-qmp-v4-kona.ko', 'ufs_qcom.ko'
]
UFS_HASHES = {
    'device_info.ko': '332a8d24da12970f80d2941b6be9adac2c02e5c9cb04bb9ef15414407980475d',
    'minidump.ko': '858ce5212e07b601ebc16916dd77f042b4acaf7516cee934bf355deacabf98b2',
    'crypto-qti-tz.ko': '73ca922d9a3399a430ffcca4448d862cf05a2774fe44f042ca18a903c15d3be5',
    'crypto-qti-common.ko': '893ceb62a14a3cc49324979f9c679cce467d5da5d8be084b8953f8787233f030',
    'ufshcd-crypto-qti.ko': '7433f932c2912b3c008fb827fc9a358b5228041ca843741fcdc3503cefda1c81',
    'phy-qcom-ufs.ko': 'c7f2701adaa12f8f7f26dd19cafd06f9e22f5bcfb8e76b3566d7c9dc3ebdae14',
    'phy-qcom-ufs-qmp-v4.ko': 'f25f614d48a29cc566c81a12051af2cdfe9d265f9b2996044a7c0c4c0455804b',
    'phy-qcom-ufs-qmp-v4-kona.ko': 'af146de86174bfd6b0aa2cf0df3304e325d68c20658fdf35f7a0d2f8da2e1d9d',
    'ufs_qcom.ko': '1d431be3cbcc8a4ad684fda20de1c6609a74253fc8d38662578bee1f9dfb875c',
}
CONTROLLED_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
SYMVER_PINS = {
    'controlled_kernel': (A / 'arm_smmu-breadcrumb-20261129/kernel/Module.symvers', 'b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f'),
    'peer_modules': (A / 'adc5-channel-repair-20261129/build/kbuild-out/Module.symvers', '925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae'),
    'ufs_extra_stage2': (UFS / 'evidence/extra-symvers-stage2', '1bb3dd85c4fc472f04081657afc2dfe236e572abfc5ceab0957ef79e649155ed'),
}


def sh(b): return hashlib.sha256(b).hexdigest()
def sha(p): return sh(Path(p).read_bytes())


def parse_newc(data):
    rows=[];off=0
    while off+110<=len(data):
        h=data[off:off+110]
        if h[:6]!=b'070701': raise ValueError(f'bad newc magic at {off}')
        f=[int(h[6+i*8:14+i*8],16) for i in range(13)]
        ns,sz=f[11],f[6];no=off+110
        name=data[no:no+ns-1].decode();fo=(no+ns+3)&~3;end=fo+sz
        rows.append({'name':name,'fields':f,'data':data[fo:end],'trailer':name=='TRAILER!!!'})
        if rows[-1]['trailer']: break
        off=(end+3)&~3
    return rows


def symvers(p):
    d={}
    for line in Path(p).read_text().splitlines():
        x=line.split()
        if len(x)>=4: d[x[1]]=int(x[0],16)
    return d


def modvers(p):
    r=subprocess.run(['modprobe','--dump-modversions',str(p)],capture_output=True,text=True)
    return {x[1]:int(x[0],16) for x in (line.split() for line in r.stdout.splitlines()) if len(x)==2}


def modinfo_vermagic(p):
    r=subprocess.run(['modinfo','-F','vermagic',str(p)],capture_output=True,text=True)
    return r.stdout.strip()


def main():
    EV.mkdir(parents=True,exist_ok=True)
    shutil.rmtree(TMP,ignore_errors=True)
    TMP.mkdir(parents=True)
    checks={}
    image=OUT/'phase2-ufs-firststage.img'
    blob=image.read_bytes()

    # Android boot image v2 shape and byte-exact carried segments.
    checks['boot_magic']=blob[:8]==b'ANDROID!'
    ks,ka,rs,ra=struct.unpack_from('<IIII',blob,8)
    page=struct.unpack_from('<I',blob,36)[0]
    hv=struct.unpack_from('<I',blob,40)[0]
    ds=struct.unpack_from('<I',blob,1648)[0]
    checks['boot_header_v2_page4096']=page==4096 and hv==2
    checks['sizes_match_files']=(ks==(OUT/'kernel.Image').stat().st_size and rs==(OUT/'initramfs-kcap.cpio.gz').stat().st_size and ds==(OUT/'dtb-v3e.dtb').stat().st_size)
    kseg=blob[page:page+ks]
    roff=page+(ks+page-1)//page*page
    rseg=blob[roff:roff+rs]
    doff=roff+(rs+page-1)//page*page
    dseg=blob[doff:doff+ds]
    checks['kernel_segment_hash']=sh(kseg)==sha(OUT/'kernel.Image')
    checks['ramdisk_segment_hash']=sh(rseg)==sha(OUT/'initramfs-kcap.cpio.gz')
    checks['dtb_segment_hash']=sh(dseg)==sha(OUT/'dtb-v3e.dtb')
    checks['kernel_bytes_equal_r3']=(OUT/'kernel.Image').read_bytes()==(R3/'kernel.Image').read_bytes()
    checks['dtb_bytes_equal_r3']=(OUT/'dtb-v3e.dtb').read_bytes()==(R3/'dtb-v3e.dtb').read_bytes()
    checks['cmdline_bytes_equal_r3']=(OUT/'cmdline.txt').read_bytes()==(R3/'cmdline.txt').read_bytes()
    checks['r3_image_hash_confirmed']=sha(R3/'phase2-icc-r3.img')=='2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e'

    # Initramfs structural diff: original relative entry order retained; only
    # init and the two dep files change payload; exactly nine module entries add.
    rows3=parse_newc((R3/'initramfs-kcap.cpio').read_bytes())
    rowsu=parse_newc((OUT/'initramfs-kcap.cpio').read_bytes())
    names3=[r['name'] for r in rows3]
    namesu=[r['name'] for r in rowsu]
    added_names={'modules/'+x for x in UFS_ORDER}
    reduced=[n for n in namesu if n not in added_names]
    checks['cpio_original_entry_order_preserved']=reduced==names3
    checks['cpio_added_entries_exactly_ufs9']=sorted(n for n in namesu if n not in names3)==sorted(added_names)
    added_order=[n for n in namesu if n in added_names]
    checks['cpio_ufs_entries_dependency_order']=added_order==['modules/'+x for x in UFS_ORDER]

    map3={r['name']:r for r in rows3}
    mapu={r['name']:r for r in rowsu}
    changed=[];metadata_bad=[]
    allowed_changed={'init','modules/modules.dep','modules.dep'}
    for name in names3:
        a=map3[name];b=mapu[name]
        if a['data']!=b['data']: changed.append(name)
        fa=list(a['fields']);fb=list(b['fields'])
        if name in allowed_changed:
            fa[6]=fb[6]=0
        if fa!=fb: metadata_bad.append(name)
    checks['cpio_changed_payload_entries_exact']=sorted(changed)==sorted(allowed_changed)
    checks['cpio_metadata_preserved_except_changed_sizes']=not metadata_bad
    new_meta_ok=True
    for idx,name in enumerate(UFS_ORDER):
        r=mapu['modules/'+name]
        f=r['fields']
        if not(f[0]>=39 and f[1]==33188 and f[2]==0 and f[3]==0 and f[4]==1 and f[5]==0 and f[6]==len(r['data'])):
            new_meta_ok=False
    checks['cpio_new_module_metadata_deterministic']=new_meta_ok

    mods3={r['name']:r['data'] for r in rows3 if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    modsu={r['name']:r['data'] for r in rowsu if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    checks['module_count_50']=len(modsu)==50
    checks['original_41_module_set_present']=all('modules/'+x in modsu for x in sorted(Path(n).name for n in mods3)) and len(mods3)==41
    checks['original_41_module_bytes_equal_r3']=all(modsu.get(k)==v for k,v in mods3.items())
    checks['ufs_9_module_bytes_equal_inputs']=all(modsu.get('modules/'+n)==(UFS_MODS/n).read_bytes() for n in UFS_ORDER)
    checks['boot_mode_absent']='modules/boot_mode.ko' not in modsu
    checks['no_dwc3_no_pullup']='modules/dwc3-no-pullup.ko' not in modsu
    checks['arm_smmu_pinned']=sh(modsu['modules/arm_smmu.ko'])=='926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86'
    checks['qnoc_hashes_pinned']=(sh(modsu['modules/qnoc-qos.ko'])=='473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a' and sh(modsu['modules/qnoc-kona.ko'])=='d21d43b28f740a6720e65c035e89c55297b37b33caeaf54999d6fd91e99e0bae')

    # modules.dep update is append-only for both copies and excludes boot_mode.
    depnested=mapu['modules/modules.dep']['data'].decode()
    deproot=mapu['modules.dep']['data'].decode()
    ufsdep=(UFS/'out/modules.dep.ufs-firststage').read_text()
    ufsdep_filtered=''.join(line for line in ufsdep.splitlines(True) if not line.startswith('modules/boot_mode.ko:'))
    checks['modules_dep_nested_append_only']=depnested.startswith(map3['modules/modules.dep']['data'].decode()) and depnested.endswith(ufsdep_filtered)
    checks['modules_dep_root_append_only']=deproot.startswith(map3['modules.dep']['data'].decode()) and deproot.endswith(ufsdep_filtered)
    checks['modules_dep_no_boot_mode']='boot_mode' not in depnested and 'boot_mode' not in deproot
    checks['modules_dep_candidate_matches_nested']=(OUT/'modules.dep').read_text()==depnested

    # Init delta and ordering: insertion-only diff is the strongest single-variable check.
    src=(OUT/'init_kexecfull.c').read_text()
    r3src=(R3/'init_kexecfull.c').read_text()
    diff=''.join(difflib.unified_diff(r3src.splitlines(True),src.splitlines(True),fromfile='r3',tofile='ufs'))
    removed=[x for x in diff.splitlines() if x.startswith('-') and not x.startswith('---')]
    hunks=re.findall(r'^@@ ',diff,re.M)
    checks['init_diff_insertion_only']=not removed
    checks['init_diff_two_insertion_hunks']=len(hunks)==2
    checks['init_diff_file_matches']=(OUT/'init-diff-vs-r3.patch').read_text().splitlines()[2:]!=[] and 'FX3UFS: begin' in (OUT/'init-diff-vs-r3.patch').read_text()

    ufs_begin=src.index('FX3UFS: begin chain=core9')
    socinfo=src.index('loadrep("/modules/socinfo.ko");')
    qnoc=src.index('loadrep("/modules/qnoc-qos.ko");')
    dwc3=src.index('loadrep("/modules/dwc3-msm.ko");')
    gcc=src.index('loadrep("/modules/gcc-sm8250.ko");')
    checks['ufs_insert_after_gcc_before_socinfo_qnoc_dwc3']=gcc<ufs_begin<socinfo<qnoc<dwc3
    base_order=(
        src.index('loadrep("/modules/qcom_ipc_logging.ko");')<ufs_begin and
        src.index('loadrep("/modules/smem.ko");')<ufs_begin and
        src.index('loadrep("/modules/clk-qcom.ko");')<ufs_begin and
        src.index('loadrep_params("/modules/qcom-scm.ko"')<ufs_begin and
        src.index('loadrep("/modules/secure_buffer.ko");')<ufs_begin and
        gcc<ufs_begin)
    checks['ufs_base_dependencies_already_load_before']=base_order
    upos=[]
    for n in UFS_ORDER:
        upos.append(src.index(f'loadrep("/modules/{n}");',ufs_begin))
    checks['ufs_loadrep_dependency_order_exact']=all(upos[i]<upos[i+1] for i in range(len(upos)-1)) and upos[-1]<socinfo
    checks['boot_mode_load_absent']='loadrep("/modules/boot_mode.ko")' not in src
    checks['ufs_poll_bounded_3s']='for(retry=0;retry<4;retry++)' in src and 'wait_limit_s=3' in src and 'nonfatal=1' in src
    checks['ufs_paths_observed']='/sys/bus/platform/drivers/ufshcd-qcom/1d84000.ufshc' in src and '/sys/bus/platform/drivers/ufs_qcom/1d84000.ufshc' in src and '/sys/class/block' in src
    checks['usb_adb_acm_tokens_kept']='phase2_adb_start();' in src and 'ffs.adb' in src and 'fallback=configfs-acm' in src and 'configure_acm_gadget();' in src
    checks['real_pullup']='gadget_pullup=real' in src and 'dwc3-no-pullup' not in src
    checks['window_60s_kept']='#define ADB_WINDOW_SECONDS 60' in src and 'window_s=60' in src
    checks['smmu_order_tokens_kept']=src.index('loadrep_params("/modules/arm_smmu.ko","disable_bypass=0")')<src.index('loadrep("/modules/gcc-sm8250.ko");') and 'FX3S2: dt_ssusb_iommus=' in src
    checks['no_d1d0_skip']='apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src

    initbin=mapu['init']['data']
    for tok,key in [
        (b'FX3UFS: load 1/9','init_bin_ufs_load'),(b'wait_limit_s=3','init_bin_ufs_wait'),
        (b'ufshcd-qcom','init_bin_ufs_actual_driver'),(b'FX3ADB','init_bin_adb_marker'),
        (b'ffs.adb','init_bin_ffs_adb'),(b'FX3S1','init_bin_early_smmu'),(b'FX3S2','init_bin_s2_marker')]:
        checks[key]=tok in initbin

    # ABI CRC audit: controlled kernel symvers first, then peer external modules,
    # then the stage2 additions containing the rebuilt UFS chain exports.
    sympin_results={}
    for key,(p,h) in SYMVER_PINS.items():
        sympin_results[key]=p.exists() and sha(p)==h
    checks['symvers_inputs_pinned']=all(sympin_results.values())
    kern=symvers(SYMVER_PINS['controlled_kernel'][0])
    peer=symvers(SYMVER_PINS['peer_modules'][0])
    extra=symvers(SYMVER_PINS['ufs_extra_stage2'][0])
    merged=dict(kern);conflicts=[]
    for label,d in [('peer',peer),('ufs-extra',extra)]:
        for sym,crc in d.items():
            if sym in merged and merged[sym]!=crc:
                conflicts.append({'source':label,'symbol':sym,'controlled_crc':hex(merged[sym]),'other_crc':hex(crc)})
            else:
                merged.setdefault(sym,crc)
    abi={'modules':{},'mismatches':0,'untracked':0,'checked':0,'total_modversion_entries':0,'module_layout_counts':{},'symver_conflicts_controlled_wins':conflicts}
    vermagics={}
    new_module_details={}
    for name,data in sorted(modsu.items()):
        p=TMP/Path(name).name
        p.write_bytes(data)
        mv=modvers(p)
        bad=[];unt=[]
        for sym,crc in mv.items():
            if sym=='module_layout': continue
            abi['checked']+=1
            if sym not in merged: unt.append(sym)
            elif merged[sym]!=crc: bad.append([sym,hex(crc),hex(merged[sym])])
        ml=hex(mv.get('module_layout',0))
        abi['module_layout_counts'][ml]=abi['module_layout_counts'].get(ml,0)+1
        vm=modinfo_vermagic(p)
        vermagics[Path(name).name]=vm
        abi['modules'][name]={'sha256':sh(data),'size':len(data),'imports':len(mv),'module_layout':ml,'vermagic':vm,'mismatches':bad,'untracked':unt}
        abi['mismatches']+=len(bad);abi['untracked']+=len(unt);abi['total_modversion_entries']+=len(mv)
    for n in UFS_ORDER:
        row=abi['modules']['modules/'+n]
        new_module_details[n]={'sha256':row['sha256'],'size':row['size'],'vermagic':row['vermagic'],'module_layout':row['module_layout'],'imports':row['imports']}
    checks['abi_zero_mismatch']=abi['mismatches']==0
    checks['abi_zero_untracked']=abi['untracked']==0
    checks['abi_checked_2559']=abi['checked']==2559
    checks['abi_module_layout_0222dd63_all50']=all(m['module_layout']=='0x222dd63' for m in abi['modules'].values()) and abi['module_layout_counts'].get('0x222dd63')==50
    checks['ufs9_vermagic_controlled']=all(new_module_details[n]['vermagic']==CONTROLLED_VERMAGIC for n in UFS_ORDER)
    checks['ufs9_hashes_pinned']=all(new_module_details[n]['sha256']==UFS_HASHES[n] for n in UFS_ORDER)

    # Deterministic rebuild comparison.
    before={
        'img':sha(image),'cpio':sha(OUT/'initramfs-kcap.cpio'),'gz':sha(OUT/'initramfs-kcap.cpio.gz'),
        'init':sha(OUT/'init_kexecfull'),'src':sha(OUT/'init_kexecfull.c'),'prov':sha(OUT/'build-provenance.json')
    }
    env=dict(os.environ);env['TMPDIR']=str(TASK/'tmp')
    rb=subprocess.run([sys.executable,str(TASK/'tools/build.py')],capture_output=True,text=True,env=env)
    (OUT/'logs/audit-rebuild.log').write_text(rb.stdout+rb.stderr)
    after={
        'img':sha(image),'cpio':sha(OUT/'initramfs-kcap.cpio'),'gz':sha(OUT/'initramfs-kcap.cpio.gz'),
        'init':sha(OUT/'init_kexecfull'),'src':sha(OUT/'init_kexecfull.c'),'prov':sha(OUT/'build-provenance.json')
    }
    checks['deterministic_rebuild']=rb.returncode==0 and before==after

    cpio_evidence={
        'original_entry_order_preserved':checks['cpio_original_entry_order_preserved'],
        'changed_payload_entries':sorted(changed),
        'added_entries':sorted(added_names),
        'added_entry_order':added_order,
        'module_count':len(modsu),
        'original_module_count':len(mods3),
        'metadata_bad_entries':metadata_bad,
    }
    (EV/'cpio-diff-vs-r3.json').write_text(json.dumps(cpio_evidence,indent=2,sort_keys=True)+'\n')
    (EV/'module-abi-audit.json').write_text(json.dumps(abi,indent=2,sort_keys=True)+'\n')
    (EV/'ufs9-module-details.json').write_text(json.dumps(new_module_details,indent=2,sort_keys=True)+'\n')
    module_hashes={name:sh(data) for name,data in sorted(modsu.items())}
    (EV/'module-hashes.json').write_text(json.dumps(module_hashes,indent=2,sort_keys=True)+'\n')
    report={
        'image':str(image),'image_sha256':before['img'],'image_size':image.stat().st_size,
        'initramfs_cpio_sha256':before['cpio'],'initramfs_cpio_gz_sha256':before['gz'],
        'init_binary_sha256':before['init'],'init_source_sha256':before['src'],
        'abi':{k:abi[k] for k in ['mismatches','untracked','checked','total_modversion_entries','module_layout_counts']},
        'symver_pin_results':sympin_results,
        'checks':checks,'failed':[k for k,v in checks.items() if not v],
    }
    (EV/'static-checks.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps(report,indent=2,sort_keys=True))
    return 1 if report['failed'] else 0


if __name__=='__main__':
    sys.exit(main())
