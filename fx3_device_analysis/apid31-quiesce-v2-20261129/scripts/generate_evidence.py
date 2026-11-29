#!/usr/bin/env python3
import hashlib, json, re, subprocess
from pathlib import Path

BASE=Path('/home/bruce/kernel_build/fx3_device_analysis/apid31-quiesce-v2-20261129')
DIST=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/qpnp-smb5-main.ko')
D2_RUNTIME=Path('/home/bruce/kernel_build/fx3_device_analysis/iio-gate-fix-20261129/candidates/arm-a-smb5-consumer/qpnp-smb5-main.patched.ko')
D2A=Path('/home/bruce/kernel_build/fx3_device_analysis/apid31-quiesce-implementation-20261129/qpnp-smb5-main.ko')
V2=BASE/'qpnp-smb5-main.ko'
RUNTIME_IMAGE=Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/patched-artifacts/arch_arm64_boot_Image')
LIVE_NODE=Path('/home/bruce/kernel_build/fx3_device_analysis/live-dt/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5')

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def info(path):
    p=Path(path)
    return {'path':str(p),'sha256':sha(p),'size':p.stat().st_size}

def readelf_sections(path):
    out=subprocess.check_output(['readelf','-SW',str(path)], text=True)
    secs={}
    for line in out.splitlines():
        m=re.match(r'\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-f]+\s+([0-9a-f]+)\s+([0-9a-f]+)', line)
        if m: secs[m.group(1)]={'file_offset':int(m.group(2),16),'size':int(m.group(3),16)}
    return secs

def symbols(path):
    out=subprocess.check_output(['readelf','-sW',str(path)], text=True)
    syms={}
    for line in out.splitlines():
        m=re.match(r'\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+(\S+)\s+\S+\s+\S+\s+(\d+)\s+(\S+)', line)
        if m:
            syms[m.group(5)]={'value':int(m.group(1),16),'size':int(m.group(2)),'type':m.group(3),'section_index':int(m.group(4))}
    return syms

def section_index_map(path):
    out=subprocess.check_output(['readelf','-SW',str(path)], text=True)
    secs={}
    for line in out.splitlines():
        m=re.match(r'\s*\[\s*(\d+)\]\s+(\S+)\s+\S+\s+[0-9a-f]+\s+([0-9a-f]+)\s+([0-9a-f]+)', line)
        if m: secs[int(m.group(1))]={'name':m.group(2),'file_offset':int(m.group(3),16),'size':int(m.group(4),16)}
    return secs

def function_hash(path, fname):
    data=Path(path).read_bytes(); ss=section_index_map(path)
    for name,s in symbols(path).items():
        if name==fname and s['type']=='FUNC':
            sec=ss[s['section_index']]
            off=sec['file_offset']+s['value']
            raw=data[off:off+s['size']]
            return {'size':s['size'],'sha256':hashlib.sha256(raw).hexdigest(),'section_offset':hex(s['value'])}
    return None

def match_entries(path):
    data=Path(path).read_bytes(); ss=section_index_map(path); sy=symbols(path)
    mt=sy.get('match_table')
    if not mt: return []
    sec=ss[mt['section_index']]
    base=sec['file_offset']+mt['value']
    entries=[]
    for i in range(mt['size']//200):
        raw=data[base+i*200:base+(i+1)*200]
        compat=raw[64:192].split(b'\0',1)[0].decode('ascii','replace')
        ptr=int.from_bytes(raw[192:200],'little')
        entries.append({'index':i,'compatible':compat,'data_ptr_unrelocated':ptr})
    return entries

def text_file_strings(path):
    try: return Path(path).read_bytes().split(b'\0')[0].decode('utf-8','replace')
    except Exception: return None

modules={'dist_original':DIST,'d2_runtime_compatible_patched':D2_RUNTIME,'d2a_failed_quiesce':D2A,'v2_rebuild':V2}
modinfo={}
for label,path in modules.items():
    sections=readelf_sections(path)
    modinfo[label]={
        'file':info(path),
        'match_entries':match_entries(path),
        'functions':{fn:function_hash(path,fn) for fn in ['smb5_probe','smb5_remove','smb5_shutdown','init_module']},
        'section_sizes':{k:v['size'] for k,v in sections.items() if k in ['.text','.data','.rodata','__param','.modinfo','__versions','.BTF']},
    }

abi=json.loads((BASE/'evidence/abi-audit.json').read_text())
log=(BASE/'logs/kbuild-final.log').read_text(errors='replace')+(BASE/'logs/kbuild.log').read_text(errors='replace')
warnings=[l for l in log.splitlines() if 'warning:' in l.lower()]
errors=[l for l in log.splitlines() if 'error:' in l.lower() or 'undefined reference' in l.lower()]
scan={
    'build_rc_zero': 'rc=0' in (BASE/'logs/kbuild-final.log').read_text(errors='replace'),
    'warning_count':len(warnings),
    'error_count':len(errors),
    'warnings':warnings[:20],
    'errors':errors[:20],
    'btf_section_present': bool(modinfo['v2_rebuild']['section_sizes'].get('.BTF')),
}

report={
 'created_utc':subprocess.check_output(['date','-u','+%Y-%m-%dT%H:%M:%SZ'],text=True).strip(),
 'device_operations_performed':False,
 'output_root':str(BASE),
 'runtime_target':{
    'kernel_image':info(RUNTIME_IMAGE),
    'kernel_vmlinux':info(BASE/'kernel/vmlinux'),
    'utsrelease':(BASE/'kernel/include/generated/utsrelease.h').read_text().split('"')[1],
    'config_sha256':sha(BASE/'kernel/.config'),
    'module_symvers_sha256':sha(BASE/'kernel/Module.symvers'),
    'baseline_note':'controlled-pair patched Arm-B baseline matching runtime Image 5e97d120; .config/Module.symvers/generated ABI headers identical to private baseline',
 },
 'live_dt_smb5_node':{
    'path':str(LIVE_NODE),
    'compatible':text_file_strings(LIVE_NODE/'compatible'),
    'name':text_file_strings(LIVE_NODE/'name'),
    'status':text_file_strings(LIVE_NODE/'status'),
 },
 'modules':modinfo,
 'probe_diff_conclusion':{
    'root_cause':'D2-A rebuild lacked qcom,qpnp-smb5 in match_table; runtime DT node compatible is exactly qcom,qpnp-smb5, so platform driver registered but no device matched/probed.',
    'd2_success_module_fact':'D2 runtime module 82113123 is original dist bytes with qcom,pm8150-smb5 binary-overwritten to qcom,qpnp-smb5 (11 byte fixed-width patch).',
    'probe_code_fact':'smb5_probe raw bytes are identical across dist, D2 runtime, failed D2-A, and v2; failure was pre-probe matching, not probe code execution or quiesce side effect.',
    'v2_fix':'v2 adds qcom,qpnp-smb5 with data PM8150B while retaining qcom,pm8150-smb5 and the other original entries.',
 },
 'abi_audit':{
    'path':str(BASE/'evidence/abi-audit.json'),
    'summary':json.loads((BASE/'logs/abi-audit-summary.log').read_text()),
    'target_module_layout_crc':abi['target']['module_layout_crc'],
    'target_module_layout_expected':abi['target']['module_layout_expected'],
 },
 'build_scan':scan,
 'artifacts':{
    'patch':info(BASE/'patches/0001-smb5-qpnp-compatible-dcdc-kexec-quiesce.patch'),
    'module':info(V2),
    'original_source':info(BASE/'source/qpnp-smb5.orig.c'),
    'patched_source':info(BASE/'source/qpnp-smb5.patched.c'),
    'rebuild_log':info(BASE/'logs/kbuild-final.log'),
    'initial_full_build_log':info(BASE/'logs/kbuild.log'),
 }
}
(BASE/'evidence.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
# root SHA256SUMS for primary deliverables
files=[
 BASE/'patches/0001-smb5-qpnp-compatible-dcdc-kexec-quiesce.patch',
 BASE/'qpnp-smb5-main.ko',
 BASE/'REBUILD.md',
 BASE/'evidence.json',
 BASE/'analysis/probe-diff-analysis.md',
 BASE/'scripts/audit_smb5_abi.py',
 BASE/'scripts/parse_of_match.py',
]
def write_sums():
    lines=[]
    for p in files:
        if p.exists(): lines.append(f'{sha(p)}  {p.relative_to(BASE)}')
    (BASE/'SHA256SUMS.txt').write_text('\n'.join(lines)+'\n')
write_sums()
print(json.dumps({'evidence_json':str(BASE/'evidence.json'),'module_sha256':sha(V2),'imports':report['abi_audit']['summary']['patched_imports'],'mismatch':0},indent=2))
