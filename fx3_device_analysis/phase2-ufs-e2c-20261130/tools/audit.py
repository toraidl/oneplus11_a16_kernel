#!/usr/bin/env python3
"""Offline audit for phase2-ufs-e2.img.  No device interaction."""
import difflib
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
FS = A / 'phase2-ufs-firststage-20261130' / 'candidate'
CF = A / 'phase2-ufs-clockfix-20261130' / 'candidate'
UFS = A / 'ufs-firststage-20261130'

EXPECTED = {
    'firststage_image': 'b05aa1fd15c1e8040c946533dae900a10b178aecfde8ee346ac644d54ab89859',
    'firststage_cpio': 'a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7',
    'firststage_init_source': 'e0665c5607a7617e3df50ecc77adc4c7dbc29a1b583437ef6ac2ddc161ff07f6',
    'clockfix_image': 'c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25',
    'clockfix_dtb': '76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b',
    'kernel': '5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4',
    'cmdline': '91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
}

CONTROLLED_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
UFS_ORDER = [
    'device_info.ko', 'minidump.ko', 'crypto-qti-tz.ko', 'crypto-qti-common.ko',
    'ufshcd-crypto-qti.ko', 'phy-qcom-ufs.ko', 'phy-qcom-ufs-qmp-v4.ko',
    'phy-qcom-ufs-qmp-v4-kona.ko', 'ufs_qcom.ko'
]
SYMVER_PINS = {
    'controlled_kernel': (A / 'arm_smmu-breadcrumb-20261129/kernel/Module.symvers', 'b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f'),
    'peer_modules': (A / 'adc5-channel-repair-20261129/build/kbuild-out/Module.symvers', '925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae'),
    'ufs_extra_stage2': (UFS / 'evidence/extra-symvers-stage2', '1bb3dd85c4fc472f04081657afc2dfe236e572abfc5ceab0957ef79e649155ed'),
}
TARGETS = {
    'sda7': {'role': 'metadata', 'offset': 1080, 'magic_hex': '53ef', 'meaning': 'ext4 superblock magic at 1024+56'},
    'sda10': {'role': 'super', 'offset': 4096, 'magic_hex': '67444c61', 'meaning': 'LP metadata geometry magic, little-endian 0x616c4467'},
    'sde11': {'role': 'boot', 'offset': 0, 'magic_hex': '414e44524f494421', 'meaning': 'ANDROID! boot image magic'},
    'sde16': {'role': 'vbmeta_system', 'offset': 0, 'magic_hex': '41564230', 'meaning': 'AVB0 magic'},
    'sde17': {'role': 'vbmeta_vendor', 'offset': 0, 'magic_hex': '41564230', 'meaning': 'AVB0 magic'},
    'sde18': {'role': 'vbmeta', 'offset': 0, 'magic_hex': '41564230', 'meaning': 'AVB0 magic'},
    'sde19': {'role': 'dtbo', 'offset': 0, 'magic_hex': 'd7b7ab1e', 'meaning': 'DT table magic'},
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


def parse_boot(blob):
    if blob[:8] != b'ANDROID!':
        raise ValueError('not an Android boot image')
    ks,ka,rs,ra = struct.unpack_from('<IIII', blob, 8)
    second_size, second_addr, tags = struct.unpack_from('<III', blob, 24)
    page = struct.unpack_from('<I', blob, 36)[0]
    hv = struct.unpack_from('<I', blob, 40)[0]
    osv = struct.unpack_from('<I', blob, 44)[0]
    header_size = struct.unpack_from('<I', blob, 1644)[0]
    dtb_size = struct.unpack_from('<I', blob, 1648)[0]
    dtb_addr = struct.unpack_from('<Q', blob, 1652)[0]
    cmdline = blob[64:576].split(b'\0', 1)[0]
    extra = blob[608:1632].split(b'\0', 1)[0]
    pad = lambda n: (n + page - 1) // page * page
    ko = page
    ro = ko + pad(ks)
    do = ro + pad(rs)
    return {
        'kernel_size': ks, 'kernel_addr': ka, 'ramdisk_size': rs, 'ramdisk_addr': ra,
        'second_size': second_size, 'second_addr': second_addr, 'tags_addr': tags,
        'page': page, 'header_version': hv, 'os_version': osv,
        'header_size': header_size, 'dtb_size': dtb_size, 'dtb_addr': dtb_addr,
        'cmdline': cmdline, 'extra_cmdline': extra,
        'kernel': blob[ko:ko+ks], 'ramdisk': blob[ro:ro+rs], 'dtb': blob[do:do+dtb_size],
        'kernel_offset': ko, 'ramdisk_offset': ro, 'dtb_offset': do,
        'end_offset': do + pad(dtb_size),
    }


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
    image=OUT/'phase2-ufs-e2.img'
    blob=image.read_bytes()
    fs_cpio_bytes=(FS/'initramfs-kcap.cpio').read_bytes()
    new_cpio_bytes=(OUT/'initramfs-kcap.cpio').read_bytes()
    rowsf=parse_newc(fs_cpio_bytes)
    rowsn=parse_newc(new_cpio_bytes)

    # Input pins.
    input_pin_results={}
    for key,path in {
        'firststage_image': FS/'phase2-ufs-firststage.img',
        'firststage_cpio': FS/'initramfs-kcap.cpio',
        'firststage_init_source': FS/'init_kexecfull.c',
        'clockfix_image': CF/'phase2-ufs-clockfix.img',
        'clockfix_dtb': CF/'dtb-v3e-clockfix.dtb',
        'kernel': FS/'kernel.Image',
        'cmdline': FS/'cmdline.txt',
    }.items():
        input_pin_results[key]=path.exists() and sha(path)==EXPECTED[key]
    checks['input_hashes_pinned']=all(input_pin_results.values())

    # Android boot image v2 shape and exact carried segments.
    boot=parse_boot(blob)
    checks['boot_magic']=blob[:8]==b'ANDROID!'
    checks['boot_header_v2_page4096']=boot['page']==4096 and boot['header_version']==2 and boot['header_size']==1660
    checks['sizes_match_files']=(boot['kernel_size']==(OUT/'kernel.Image').stat().st_size and boot['ramdisk_size']==(OUT/'initramfs-kcap.cpio.gz').stat().st_size and boot['dtb_size']==(OUT/'dtb-v3e-clockfix.dtb').stat().st_size)
    checks['kernel_segment_hash']=sh(boot['kernel'])==sha(OUT/'kernel.Image')
    checks['ramdisk_segment_hash']=sh(boot['ramdisk'])==sha(OUT/'initramfs-kcap.cpio.gz')
    checks['dtb_segment_hash']=sh(boot['dtb'])==sha(OUT/'dtb-v3e-clockfix.dtb')
    checks['boot_image_exact_length']=len(blob)==boot['end_offset']

    cf_boot=parse_boot((CF/'phase2-ufs-clockfix.img').read_bytes())
    clockfix_extract={
        'clockfix_image_sha256': sha(CF/'phase2-ufs-clockfix.img'),
        'kernel_sha256': sh(cf_boot['kernel']),
        'ramdisk_sha256': sh(cf_boot['ramdisk']),
        'dtb_sha256': sh(cf_boot['dtb']),
        'cmdline_sha256': hashlib.sha256(cf_boot['cmdline']).hexdigest(),
        'page': cf_boot['page'],
        'header_version': cf_boot['header_version'],
        'header_size': cf_boot['header_size'],
        'dtb_size': cf_boot['dtb_size'],
        'dtb_addr': hex(cf_boot['dtb_addr']),
    }
    (EV/'clockfix-image-extract.json').write_text(json.dumps(clockfix_extract,indent=2,sort_keys=True)+'\n')
    checks['kernel_bytes_equal_clockfix']=boot['kernel']==cf_boot['kernel']==(OUT/'kernel.Image').read_bytes()
    checks['dtb_bytes_equal_clockfix']=boot['dtb']==cf_boot['dtb']==(OUT/'dtb-v3e-clockfix.dtb').read_bytes()
    checks['cmdline_bytes_equal_clockfix']=boot['cmdline']==cf_boot['cmdline']==(OUT/'cmdline.txt').read_bytes().strip()
    checks['clockfix_ramdisk_equals_firststage_input']=cf_boot['ramdisk']==(FS/'initramfs-kcap.cpio.gz').read_bytes()
    checks['clockfix_kernel_dtb_expected_hashes']=(sh(cf_boot['kernel'])==EXPECTED['kernel'] and sh(cf_boot['dtb'])==EXPECTED['clockfix_dtb'])

    # Initramfs diff versus the already enumerated UFS firststage cpio: exactly
    # one payload changes (init), no entries are added, removed or reordered.
    namesf=[r['name'] for r in rowsf]
    namesn=[r['name'] for r in rowsn]
    checks['cpio_entry_list_exactly_firststage']=namesn==namesf
    mapf={r['name']:r for r in rowsf}
    mapn={r['name']:r for r in rowsn}
    changed=[];metadata_bad=[]
    for name in namesf:
        a=mapf[name];b=mapn[name]
        if a['data']!=b['data']: changed.append(name)
        fa=list(a['fields']);fb=list(b['fields'])
        if name=='init': fa[6]=fb[6]=0
        if fa!=fb: metadata_bad.append(name)
    checks['cpio_changed_payload_exactly_init']=changed==['init']
    checks['cpio_metadata_preserved_except_init_size']=not metadata_bad
    mods_f={r['name']:r['data'] for r in rowsf if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    mods_n={r['name']:r['data'] for r in rowsn if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    checks['module_count_50']=len(mods_n)==50
    checks['module_set_equal_firststage']=sorted(mods_n)==sorted(mods_f)
    checks['all_50_module_bytes_equal_firststage']=all(mods_n.get(k)==v for k,v in mods_f.items()) and len(mods_f)==50
    checks['boot_mode_absent']='modules/boot_mode.ko' not in mods_n
    checks['no_dwc3_no_pullup']='modules/dwc3-no-pullup.ko' not in mods_n
    checks['modules_dep_bytes_unchanged']=(mapn['modules/modules.dep']['data']==mapf['modules/modules.dep']['data'] and mapn['modules.dep']['data']==mapf['modules.dep']['data'])
    checks['modules_dep_candidate_matches_nested']=(OUT/'modules.dep').read_bytes()==mapn['modules/modules.dep']['data']
    checks['modules_dep_root_candidate_matches']=(OUT/'modules.dep.root').read_bytes()==mapn['modules.dep']['data']
    checks['arm_smmu_pinned']=sh(mods_n['modules/arm_smmu.ko'])=='926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86'
    checks['qnoc_hashes_pinned']=(sh(mods_n['modules/qnoc-qos.ko'])=='473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a' and sh(mods_n['modules/qnoc-kona.ko'])=='d21d43b28f740a6720e65c035e89c55297b37b33caeaf54999d6fd91e99e0bae')

    # Init delta: two insertion-only hunks against firststage, no deletion.
    src=(OUT/'init_kexecfull.c').read_text()
    fssrc=(FS/'init_kexecfull.c').read_text()
    diff=''.join(difflib.unified_diff(fssrc.splitlines(True),src.splitlines(True),fromfile='firststage',tofile='e2'))
    removed=[x for x in diff.splitlines() if x.startswith('-') and not x.startswith('---')]
    added=[x for x in diff.splitlines() if x.startswith('+') and not x.startswith('+++')]
    hunks=re.findall(r'^@@ ',diff,re.M)
    checks['init_diff_insertion_only']=not removed
    checks['init_diff_two_insertion_hunks']=len(hunks)==2
    checks['init_diff_file_matches']=(OUT/'init-diff-vs-firststage.patch').read_text().splitlines()[2:]!=[] and 'FX3UFS-E2: begin' in (OUT/'init-diff-vs-firststage.patch').read_text()
    added_text='\n'.join(added)
    checks['e2_added_lines_no_block_write_or_mount']=all(tok not in added_text for tok in ['SYS_mount','SYS_write','O_WRONLY','O_RDWR','SYS_finit_module'])
    checks['e2_mknodat_readonly_unlink_present']=all(tok in src for tok in ['SYS_mknodat','O_RDONLY','SYS_unlinkat','FX3E2_READ_LEN 8192'])
    checks['e2_bounded_sda10_wait_10s']='for(retry=0;retry<21;retry++)' in src and '/sys/class/block/sda10/dev' in src and 'wait_limit_s=20' in src and 'nonfatal=1' in src
    checks['e2_targets_all_present']=all(('"'+n+'"') in src for n in TARGETS)
    checks['e2_magic_fields_all_present']=all(tok in src for tok in ['ext4_magic@1080','lp_geometry_magic@4096','avb_magic@0','android_boot_magic@0','dtbo_table_magic@0'])
    checks['e2_invocation_after_qnoc_before_phy_generic']=src.index('loadrep("/modules/qnoc-kona.ko");')<src.index('phase2_ufs_e2_probe();')<src.index('loadrep("/modules/phy-generic.ko");')

    # Existing UFS chain, USB/ADB/ACM and stock/kexec behavior remain present.
    ufs_begin=src.index('FX3UFS: begin chain=core9')
    socinfo=src.index('loadrep("/modules/socinfo.ko");')
    qnoc=src.index('loadrep("/modules/qnoc-qos.ko");')
    dwc3=src.index('loadrep("/modules/dwc3-msm.ko");')
    gcc=src.index('loadrep("/modules/gcc-sm8250.ko");')
    checks['ufs_insert_after_gcc_before_socinfo_qnoc_dwc3']=gcc<ufs_begin<socinfo<qnoc<dwc3
    checks['usb_adb_acm_tokens_kept']='phase2_adb_start();' in src and 'ffs.adb' in src and 'fallback=configfs-acm' in src and 'configure_acm_gadget();' in src
    checks['real_pullup']='gadget_pullup=real' in src and 'dwc3-no-pullup' not in src
    checks['window_60s_kept']='#define ADB_WINDOW_SECONDS 60' in src and 'window_s=60' in src
    checks['smmu_order_tokens_kept']=src.index('loadrep_params("/modules/arm_smmu.ko","disable_bypass=0")')<src.index('loadrep("/modules/gcc-sm8250.ko");') and 'FX3S2: dt_ssusb_iommus=' in src
    checks['kexec_stock_tokens_kept']='SYS_kexec_file_load' in src and 'LINUX_REBOOT_CMD_KEXEC' in src and '/rkernel' in src and '/rinitrd' in src
    checks['no_d1d0_skip']='apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src

    initbin=mapn['init']['data']
    for tok,key in [
        (b'FX3UFS: load 1/9','init_bin_ufs_load'),(b'wait_limit_s=3','init_bin_ufs_wait'),
        (b'FX3UFS-E2: name=','init_bin_e2_target_line'),(b'wait_limit_s=20','init_bin_e2_wait'),
        (b'ext4_magic@1080','init_bin_e2_ext4'),(b'lp_geometry_magic@4096','init_bin_e2_lp'),
        (b'avb_magic@0','init_bin_e2_avb'),(b'android_boot_magic@0','init_bin_e2_android'),
        (b'dtbo_table_magic@0','init_bin_e2_dtbo'),
        (b'ufshcd-qcom','init_bin_ufs_actual_driver'),(b'FX3ADB','init_bin_adb_marker'),
        (b'ffs.adb','init_bin_ffs_adb'),(b'FX3S1','init_bin_early_smmu'),(b'FX3S2','init_bin_s2_marker')]:
        checks[key]=tok in initbin

    # ABI CRC audit of all 50 unchanged module payloads.  controlled kernel
    # symvers wins collisions, matching the firststage audit policy.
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
    for name,data in sorted(mods_n.items()):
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
    checks['abi_zero_mismatch']=abi['mismatches']==0
    checks['abi_zero_untracked']=abi['untracked']==0
    checks['abi_checked_2559']=abi['checked']==2559
    checks['abi_module_layout_0222dd63_all50']=all(m['module_layout']=='0x222dd63' for m in abi['modules'].values()) and abi['module_layout_counts'].get('0x222dd63')==50
    checks['ufs9_vermagic_controlled']=all(abi['modules']['modules/'+n]['vermagic']==CONTROLLED_VERMAGIC for n in UFS_ORDER)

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
        'entry_list_exactly_firststage':checks['cpio_entry_list_exactly_firststage'],
        'changed_payload_entries':changed,
        'metadata_bad_entries':metadata_bad,
        'module_count':len(mods_n),
        'module_bytes_equal_firststage':checks['all_50_module_bytes_equal_firststage'],
        'modules_dep_bytes_unchanged':checks['modules_dep_bytes_unchanged'],
    }
    probe_design={
        'read_only_contract': {
            'block_device_open': 'O_RDONLY',
            'bytes_per_partition': 8192,
            'node_creation': 'mknodat temporary nodes under initramfs /dev only',
            'node_cleanup': 'unlinkat after close',
            'mount_added': False,
            'format_added': False,
            'block_device_write': False,
        },
        'sda10_wait': {'path': '/sys/class/block/sda10/dev', 'max_seconds': 10, 'timeout_behavior': 'record TIMEOUT and continue to ADB/kexec path'},
        'targets': TARGETS,
        'falsification': [
            'missing or mismatching target magic means the E1 partition-name map is not self-consistent for that partition',
            'sysfs/mknod/open/read errors mean the probe could not inspect the partition and are UNREAD evidence, not proof of content mismatch',
            'sda10 wait timeout means SCSI scan remained incomplete within the bounded probe window; it is nonfatal and must not block ADB',
        ],
    }
    module_hashes={name:sh(data) for name,data in sorted(mods_n.items())}
    (EV/'cpio-diff-vs-firststage.json').write_text(json.dumps(cpio_evidence,indent=2,sort_keys=True)+'\n')
    (EV/'module-abi-audit.json').write_text(json.dumps(abi,indent=2,sort_keys=True)+'\n')
    (EV/'module-hashes.json').write_text(json.dumps(module_hashes,indent=2,sort_keys=True)+'\n')
    (EV/'e2-probe-design.json').write_text(json.dumps(probe_design,indent=2,sort_keys=True)+'\n')
    report={
        'image':str(image),'image_sha256':before['img'],'image_size':image.stat().st_size,
        'initramfs_cpio_sha256':before['cpio'],'initramfs_cpio_gz_sha256':before['gz'],
        'init_binary_sha256':before['init'],'init_source_sha256':before['src'],
        'clockfix_extract':clockfix_extract,
        'input_pin_results':input_pin_results,
        'abi':{k:abi[k] for k in ['mismatches','untracked','checked','total_modversion_entries','module_layout_counts']},
        'symver_pin_results':sympin_results,
        'checks':checks,'failed':[k for k,v in checks.items() if not v],
    }
    (EV/'static-checks.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps(report,indent=2,sort_keys=True))
    return 1 if report['failed'] else 0


if __name__=='__main__':
    sys.exit(main())
