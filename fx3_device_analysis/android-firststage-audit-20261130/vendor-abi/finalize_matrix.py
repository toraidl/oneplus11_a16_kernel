#!/usr/bin/env python3
# Build the final vendor ABI matrix from extracted raw evidence.
# Writes only in vendor-abi/.
import json, re, hashlib
from pathlib import Path

OUT = Path('/home/bruce/kernel_build/fx3_device_analysis/android-firststage-audit-20261130/vendor-abi')
SRC = OUT / 'vendor-modules-extracted.json'
data = json.loads(SRC.read_text())
symvers_path = Path(data['evidence']['paths']['module_symvers'])
system_map_path = Path(data['evidence']['paths']['system_map'])
kernel_dir = Path(data['evidence']['paths']['kernel_dir'])
module_c = kernel_dir / 'kernel/module.c'
vmlinux = kernel_dir / 'vmlinux'
config_path = Path(data['evidence']['paths']['dist_config'])

def sha256_file(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024), b''):
            h.update(b)
    return h.hexdigest()

def norm_crc(v):
    if isinstance(v,str): v=int(v,16)
    return '0x%08x'%(v&0xffffffff)

symvers={}
for lineno,line in enumerate(symvers_path.read_text(errors='replace').splitlines(),1):
    p=line.split('\t')
    if len(p)>=4:
        while len(p)<5: p.append('')
        symvers[p[1]]={'crc':norm_crc(p[0]),'provider':p[2],'export_type':p[3],'namespace':p[4],'line':lineno}

system_map={}
for line in system_map_path.read_text(errors='replace').splitlines():
    p=line.split()
    if len(p)>=3: system_map.setdefault(p[2],[]).append({'type':p[1],'address':p[0]})

config_lines={}
config_text=config_path.read_text(errors='replace').splitlines()
for i,line in enumerate(config_text,1):
    key=None
    if line.startswith('# CONFIG_') and line.endswith(' is not set'):
        key=line[len('# CONFIG_'):-len(' is not set')]
        val='n'
    elif line.startswith('CONFIG_') and '=' in line:
        key=line.split('=',1)[0][len('CONFIG_'):]
        val=line.split('=',1)[1]
    if key: config_lines[key]={'line':i,'value':val,'text':line}

def cfg(key):
    e=config_lines.get(key)
    return e or {'line':None,'value':'ABSENT','text':'ABSENT'}

def dep_closure(mod, depmap):
    seen=set(); stack=list(depmap.get(mod,[]))
    while stack:
        x=stack.pop()
        if x in seen: continue
        seen.add(x)
        stack.extend(depmap.get(x,[]))
    return seen

def magic_tail(v):
    return v.split(' ',1)[1] if ' ' in v else ''

def classify_missing(sym):
    if sym=='__stack_chk_guard': return 'target CONFIG_STACKPROTECTOR_PER_TASK removes global canary symbol'
    if sym.startswith('__ll_sc_'): return 'target arm64 LSE atomics; legacy LL/SC helper absent'
    if sym=='printk': return 'API rename/rewrite: 5.15 exports _printk, not printk'
    if sym=='find_next_bit': return 'API rename/rewrite: 5.15 exports _find_next_bit, not find_next_bit'
    if sym in {'kmalloc_debug_enable','kmalloc_debug_caches'}: return 'Qualcomm kmalloc debug extension absent'
    if sym=='usleep_range': return 'API wrapper change: 5.15 inline wrapper calls exported usleep_range_state'
    if sym=='snd_soc_component_read32': return 'ASoC API removed/renamed; 5.15 exports snd_soc_component_read/read_field instead'
    if sym=='__alloc_workqueue_key': return 'workqueue API refactor; 5.15 exports alloc_workqueue instead'
    if sym in {'dma_alloc_from_dev_coherent','dma_release_from_dev_coherent'}: return 'DMA coherent helper exists internally but is not exported in target'
    if sym=='kzfree': return 'API rename: 5.15 exports kfree_sensitive, not kzfree'
    if sym in {'refcount_inc_checked','refcount_dec_checked'}: return 'checked refcount implementation/API absent in target config'
    if sym=='__iounmap': return 'API variation: target exports iounmap, not arch-private __iounmap on arm64'
    if sym.startswith(('cnss_','ipa_','wcnss_','cld80211')) or sym in {'register_cld_cmd_cb','deregister_cld_cmd_cb','register_oplus_wfd_wlan_ops'}:
        return 'Qualcomm/OEM connectivity platform service absent'
    if sym.startswith(('cfg80211','wiphy','ieee80211','regulatory')) or sym.startswith('__cfg80211'):
        return 'CONFIG_CFG80211 is disabled in target config'
    if sym.startswith(('qseecom','qtee_','ion_','msm_secure','dummy_dma_ops')):
        return 'Qualcomm TrustZone/ION secure-memory infrastructure absent'
    if sym.startswith(('dvb','dvbdmx')):
        return 'DVB core/API export absent or not enabled for vendor ABI'
    if sym.startswith('fb_'):
        return 'CONFIG_FB is disabled in target config'
    if sym.startswith(('rmnet','qmi_rmnet')) or sym.startswith('__tracepoint_rmnet'):
        return 'Qualcomm rmnet/QMI in-kernel service absent'
    if sym in {'subsystem_get','subsystem_put','ipc_log_context_create','ipc_log_context_destroy','ipc_log_string','oplus_set_ssr_state'}:
        return 'Qualcomm/OEM subsystem-restart/ipc-log service absent'
    if sym.startswith(('pm_qos_','__tracepoint_pm_qos')):
        return 'legacy PM QoS vendor API absent'
    return 'unclassified missing export'

# Loader patch evidence. Static source/config evidence only; no runtime claim.
module_lines=module_c.read_text(errors='replace').splitlines()
def find_marker(marker):
    for i,l in enumerate(module_lines,1):
        if marker in l: return i
    return None
loader_patch={
    'source_path':str(module_c),
    'source_sha256':sha256_file(module_c),
    'crc_bypass_marker_line':find_marker('fx3: bypass all module version/crc checks'),
    'vermagic_bypass_marker_line':find_marker('fx3: accept any vermagic'),
}
if vmlinux.exists():
    # Bounded binary scan is acceptable here because these are short byte needles.
    vb=vmlinux.read_bytes()
    for label,needle in {
        'vmlinux_contains_disagrees_about_version':b'disagrees about version',
        'vmlinux_contains_version_magic':b'version magic',
        'vmlinux_contains_no_symbol_version':b'no symbol version',
    }.items():
        loader_patch[label]=bool(needle in vb)
    loader_patch['vmlinux_path']=str(vmlinux)

vendor_exports=data['vendor_export_index']
depmap={m['file']:m.get('depends_modules_dep',[]) for m in data['modules']}
target_vermagic=data['evidence']['expected_target_vermagic_inferred']
target_tail=magic_tail(target_vermagic)
target_ml=data['target_module_layout_crc']

missing_freq={}
module_rows=[]
for m in data['modules']:
    undef=list(m['undefined_symbols'])
    cmp_by_sym={r['symbol']:r for r in m['import_comparison'] if r['symbol']!='module_layout'}
    all_rows=[]
    seen=set()
    # Versioned imports first.
    for r in m['import_comparison']:
        if r['symbol']=='module_layout':
            continue
        rr=dict(r); rr['versioned']=True; rr['in_undefined']=r['symbol'] in undef
        all_rows.append(rr); seen.add(r['symbol'])
    # Add undefined symbols that do not carry a modversion record.
    uv_counts={'kernel_present':0,'vendor_present':0,'missing':0,'namespace_blocked':0}
    closure=dep_closure(m['file'],depmap)
    for sym in undef:
        if sym in seen: continue
        row={'symbol':sym,'versioned':False,'in_undefined':True}
        if sym in symvers:
            ks=symvers[sym]
            row.update({'status':'UNVERSIONED_KERNEL_PRESENT','resolution':'kernel','target_crc':ks['crc'],
                        'target_provider':ks['provider'],'target_export_type':ks['export_type'],
                        'target_namespace':ks['namespace'],'target_symvers_line':ks['line'],
                        'namespace_block': bool(ks['namespace'] and ks['namespace'] not in m.get('import_ns',[]))})
            uv_counts['kernel_present']+=1
            if row['namespace_block']: uv_counts['namespace_blocked']+=1
        elif sym in vendor_exports:
            providers=vendor_exports[sym]
            selected=providers[0]
            row.update({'status':'UNVERSIONED_VENDOR_PRESENT','resolution':'vendor_module','providers':providers,
                        'selected_provider':selected,
                        'provider_in_modules_dep_closure':selected['module_file'] in closure})
            uv_counts['vendor_present']+=1
        else:
            sm=system_map.get(sym,[])
            cls=classify_missing(sym)
            row.update({'status':'UNVERSIONED_MISSING_EVERYWHERE','resolution':'unresolved','missing_class':cls,
                        'system_map_present':bool(sm),'system_map_types':sorted({x['type'] for x in sm}),
                        'system_map_ksymtab_present':('__ksymtab_'+sym) in system_map})
            uv_counts['missing']+=1
        all_rows.append(row)

    missing=[]; present_crc_mismatch=[]; present_crc_match=[]; vendor_resolved=[]
    kernel_ns_blocks=0; gpl_blocks=0
    for r in all_rows:
        sym=r['symbol']
        if r.get('status') in {'MISSING_EVERYWHERE','UNVERSIONED_MISSING_EVERYWHERE'}:
            missing.append(sym)
            cls=r.get('missing_class') or classify_missing(sym)
            ent=missing_freq.setdefault(sym,{'class':cls,'modules':[],'versioned_occurrences':0,'unversioned_occurrences':0})
            if m['file'] not in ent['modules']: ent['modules'].append(m['file'])
            ent['versioned_occurrences' if r.get('versioned') else 'unversioned_occurrences']+=1
        elif r.get('status')=='KERNEL_CRC_MISMATCH':
            present_crc_mismatch.append(sym)
        elif r.get('status')=='KERNEL_CRC_MATCH':
            present_crc_match.append(sym)
        elif 'VENDOR' in r.get('status',''):
            vendor_resolved.append(sym)
        if r.get('namespace_block'): kernel_ns_blocks+=1
        if r.get('gpl_license_block'): gpl_blocks+=1

    missing=sorted(set(missing)); present_crc_mismatch=sorted(set(present_crc_mismatch))
    hard_classes={}
    for s in missing:
        hard_classes.setdefault(classify_missing(s),0); hard_classes[classify_missing(s)]+=1
    versioned_missing=sum(1 for r in all_rows if r.get('versioned') and r.get('status')=='MISSING_EVERYWHERE')
    uv_missing=sum(1 for r in all_rows if not r.get('versioned') and r.get('status')=='UNVERSIONED_MISSING_EVERYWHERE')

    vmagic=m['vermagic']; vm_tail=magic_tail(vmagic)
    vm_full=(vmagic==target_vermagic)
    vm_tail_match=(vm_tail==target_tail)
    ml_import=next((x['crc'] for x in m['imports'] if x['symbol']=='module_layout'),'')

    # Independent gate matrix. "upstream" means the unpatched logic still visible below the fx3 early returns.
    gates={
        'vermagic_full_string': 'MATCH' if vm_full else 'DIFFERS',
        'vermagic_loader_tail_when_modversions': 'MATCH' if vm_tail_match else 'MISMATCH',
        'module_layout_crc': 'MATCH' if ml_import==target_ml else 'MISMATCH',
        'versioned_symbol_crc': 'MISMATCH_PRESENT' if present_crc_mismatch else 'NO_MISMATCH',
        'symbol_presence_all_undefined': 'MISSING_PRESENT' if missing else 'ALL_RESOLVED',
        'namespace': 'BLOCK_PRESENT' if kernel_ns_blocks else 'NO_BLOCK_OBSERVED',
        'gpl_license': 'BLOCK_PRESENT' if gpl_blocks else 'NO_BLOCK_OBSERVED',
    }
    if missing:
        upstream_verdict='NOT_LOADABLE_MISSING_SYMBOLS (and module_layout/CRC gates would also fail in unpatched loader)'
        fx3_verdict='NOT_LOADABLE_MISSING_SYMBOLS_EVEN_IF_FX3_CRC_AND_VERMAGIC_BYPASS_IS_ACTIVE'
    elif kernel_ns_blocks or gpl_blocks:
        upstream_verdict='NOT_LOADABLE_NAMESPACE_OR_GPL_CONSTRAINT'
        fx3_verdict=upstream_verdict+' (not bypassed by fx3 source patch)'
    elif ml_import!=target_ml or present_crc_mismatch or not vm_tail_match:
        upstream_verdict='NOT_LOADABLE_VERSION_OR_CRC_GATE'
        fx3_verdict='STATICALLY_RESOLVABLE_ONLY_IF_FX3_BYPASS_IS_COMPILED_IN; BINARY ABI RISK REMAINS'
    else:
        upstream_verdict='STATIC_ABI_SATISFIED_NOT_BOOT_VERIFIED'
        fx3_verdict=upstream_verdict

    if missing:
        fix='按源码移植/重建；不要优先做二进制 shim。先补齐硬缺失符号所属平台子系统或放弃该非关键模块。'
    elif present_crc_mismatch:
        fix='用同一 5.15 配置/头文件/Module.symvers 源码重建；fx3 bypass 只能绕过检查，不能消除 ABI 风险。'
    else:
        fix='仍需按目标内核签名/安装并在设备上运行时验证；静态审计不证明可启动。'

    row=dict(m)
    row['all_symbol_comparison']=all_rows
    row['unversioned_counts']=uv_counts
    row['missing_symbols_all']=missing
    row['missing_symbol_count_all']=len(missing)
    row['versioned_missing_count']=versioned_missing
    row['unversioned_missing_count']=uv_missing
    row['crc_mismatch_symbols']=present_crc_mismatch
    row['crc_mismatch_count']=len(present_crc_mismatch)
    row['kernel_crc_match_count']=len(set(present_crc_match))
    row['vendor_resolved_count']=len(set(vendor_resolved))
    row['missing_classes']=hard_classes
    row['vermagic_full_match']=vm_full
    row['vermagic_loader_tail_match']=vm_tail_match
    row['module_layout_import_crc']=ml_import
    row['module_layout_target_crc']=target_ml
    row['abi_gates']=gates
    row['upstream_unpatched_loader_verdict']=upstream_verdict
    row['fx3_patched_loader_static_verdict']=fx3_verdict
    row['minimal_fix']=fix
    module_rows.append(row)

# Frequencies ordered by affected module count.
freq=[]
for sym,e in missing_freq.items():
    freq.append({'symbol':sym,'class':e['class'],'module_count':len(e['modules']),
                 'modules':sorted(e['modules']),'versioned_occurrences':e['versioned_occurrences'],
                 'unversioned_occurrences':e['unversioned_occurrences']})
freq.sort(key=lambda x:(-x['module_count'],x['symbol']))

# Subsystem coverage from frozen dist config and frozen rc/list evidence.
def ev(key): return f"{config_path}:{cfg(key)['line']} {cfg(key)['text']}"
subsystem_coverage=[
 {'rank':1,'subsystem':'UFS host/storage','severity':'P0-first-stage-blocking','status':'FAIL_GAP_CONFIRMED','evidence':[ev('SCSI_UFSHCD'),ev('SCSI_UFSHCD_PLATFORM'),ev('SCSI_UFS_QCOM'),ev('MMC_SDHCI_MSM'),'/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/meta/fstab.qcom:87','/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/meta/stock-getprop.txt:1028'],'assessment':'UFS framework is built-in, but Qualcomm UFS glue is disabled; stock boot device is soc/1d84000.ufshc. No vendor .ko supplies this driver.'},
 {'rank':2,'subsystem':'UFS PHY / QMP PHY','severity':'P0-first-stage-blocking','status':'FAIL_GAP_CONFIRMED','evidence':[ev('PHY_QCOM_QMP'),ev('PHY_QCOM_QUSB2')],'assessment':'No Qualcomm QMP PHY driver is enabled. Device-tree binding/runtime probing is UNKNOWN because vendor_boot/devicetree runtime evidence is outside this freeze.'},
 {'rank':3,'subsystem':'clock / pinctrl','severity':'P0-first-stage-blocking','status':'FAIL_GAP_CONFIRMED','evidence':[ev('COMMON_CLK_QCOM'),ev('QCOM_GDSC'),ev('PINCTRL_MSM'),ev('PINCTRL_QCOM_SPMI_PMIC')],'assessment':'QCOM clock controller and MSM/PMIC pinctrl drivers are disabled; only generic framework/GDSC pieces are present.'},
 {'rank':4,'subsystem':'PMIC / regulator / SPMI','severity':'P0-first-stage-blocking','status':'FAIL_GAP_CONFIRMED','evidence':[ev('SPMI_MSM_PMIC_ARB'),ev('MFD_SPMI_PMIC'),ev('REGULATOR_QCOM_SPMI'),ev('QCOM_RPMH')],'assessment':'SPMI PMIC arbiter, SPMI PMIC MFD/regulator and RPMh control are disabled; power rail control for storage/PHY is absent in this static config.'},
 {'rank':5,'subsystem':'I2C / SPI','severity':'P1-platform-peripheral-blocking','status':'FAIL_GAP_CONFIRMED','evidence':[ev('I2C'),ev('I2C_QCOM_GENI'),ev('SPI'),ev('SPI_QCOM_GENI'),ev('QCOM_GENI_SE')],'assessment':'I2C/SPI cores and GENI SE core exist, but the Qualcomm GENI bus drivers are disabled.'},
 {'rank':6,'subsystem':'USB DWC3 / xHCI / PHY','severity':'P1-boot-service-gap-not-normal-first-stage-storage','status':'PARTIAL_GAP_CONFIRMED','evidence':[ev('USB_XHCI_HCD'),ev('USB_XHCI_PLATFORM'),ev('USB_DWC3'),ev('USB_DWC3_QCOM'),ev('PHY_QCOM_QMP'),ev('PHY_QCOM_QUSB2'),'/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/meta/init.target.rc:204'],'assessment':'DWC3/xHCI glue is built-in, but Qualcomm USB PHY/clock/regulator dependencies are absent. This can break adb/recovery USB even if normal UFS boot were repaired.'},
 {'rank':7,'subsystem':'firmware loader','severity':'P1-userspace-driver-blocking','status':'FRAMEWORK_PRESENT_CONTENT_UNKNOWN','evidence':[ev('FW_LOADER'),ev('FW_LOADER_USER_HELPER'),'/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/meta/vendor-file-list.txt:46'],'assessment':'request_firmware framework exists. Firmware binaries themselves are only listed, not frozen/verified here; actual availability in the target image is UNKNOWN.'},
 {'rank':8,'subsystem':'vendor .ko set','severity':'P2/P4-late-userspace','status':'NO_FIRST_STAGE_VENDOR_KO_CONFIRMED','evidence':['/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/vendor/lib/modules/modules.load:1','/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/meta/init.target.rc:43'],'assessment':'All 41 .ko files are audio/Wi-Fi/rmnet/media/diagnostic peripherals, not UFS/PMIC/clock/pinctrl bootstrap drivers. None is required-for-first-stage-storage in this matrix.'},
]

summary={
 'modules':len(module_rows),
 'versioned_imports_total':sum(m['import_count'] for m in module_rows),
 'undefined_symbols_total':sum(m['undefined_count'] for m in module_rows),
 'unique_missing_symbols':len(freq),
 'missing_symbol_occurrences_unique_per_module':sum(m['missing_symbol_count_all'] for m in module_rows),
 'modules_with_any_missing':sum(1 for m in module_rows if m['missing_symbol_count_all']),
 'modules_without_missing':sorted(m['file'] for m in module_rows if not m['missing_symbol_count_all']),
 'modules_with_crc_mismatch':sum(1 for m in module_rows if m['crc_mismatch_count']),
 'modules_importing_stack_chk_guard':sum(1 for m in module_rows if '__stack_chk_guard' in m['missing_symbols_all']),
 'modules_importing_printk':sum(1 for m in module_rows if 'printk' in m['missing_symbols_all']),
 'modules_importing_ll_sc':sum(1 for m in module_rows if any(x.startswith('__ll_sc_') for x in m['missing_symbols_all'])),
 'all_vermagic_full_string_differ':sum(1 for m in module_rows if not m['vermagic_full_match']),
 'all_vermagic_loader_tail_match':sum(1 for m in module_rows if m['vermagic_loader_tail_match']),
 'all_module_layout_mismatch':sum(1 for m in module_rows if m['module_layout_import_crc']!=target_ml),
}

final={'schema':'fx3-vendor-abi-matrix/2','generated_from':str(SRC),'evidence':data['evidence'],
       'loader_patch_static_evidence':loader_patch,'target_module_layout_crc':target_ml,
       'target_vermagic_inferred':target_vermagic,'summary':summary,
       'missing_symbol_frequency':freq,'subsystem_coverage':subsystem_coverage,
       'modules_load_order':data['modules_load_order'],'modules':module_rows,
       'caveats':['Static ABI/ELF audit only; not boot validation.','The fx3 bypass is evidenced in source; compiled/runtime activation is HYPOTHESIS, not CONFIRMED, without boot/runtime evidence.','CRC mismatch remains a binary ABI hazard even if a patched loader accepts it.']}
(OUT/'module-matrix.json').write_text(json.dumps(final,indent=2,ensure_ascii=False)+'\n')

# Compact TSV sorted by modules.load order.
header=['module','load_order','vendor_file_rank','sha256','license','vermagic_full','vermagic_tail_match','module_layout_import_crc','module_layout_target_crc','module_layout_match','undefined_total','versioned_imports','missing_all','versioned_missing','unversioned_missing','kernel_crc_match','kernel_crc_mismatch','vendor_resolved','namespace_blocks','symbol_presence_gate','upstream_unpatched_verdict','fx3_patched_static_verdict','firststage_criticality','required_for_firststage_boot','minimal_fix']
lines=['\t'.join(header)]
for m in sorted(module_rows,key=lambda x:(x.get('load_order') or 999,x['file'])):
    c=m['comparison_counts']; uv=m['unversioned_counts']
    vals=[m['file'],str(m.get('load_order') or ''),str(m.get('vendor_file_rank') or ''),m['sha256'],';'.join(m['licenses']),m['vermagic'],
          'YES' if m['vermagic_loader_tail_match'] else 'NO',m['module_layout_import_crc'],target_ml,'YES' if m['module_layout_import_crc']==target_ml else 'NO',
          str(m['undefined_count']),str(m['import_count']),str(m['missing_symbol_count_all']),str(m['versioned_missing_count']),str(m['unversioned_missing_count']),
          str(c['kernel_match']),str(c['kernel_crc_mismatch']),str(m['vendor_resolved_count']),str(c['namespace_blocked']+uv['namespace_blocked']),
          m['abi_gates']['symbol_presence_all_undefined'],m['upstream_unpatched_loader_verdict'],m['fx3_patched_loader_static_verdict'],m['firststage_criticality'],'NO',m['minimal_fix']]
    lines.append('\t'.join(str(v).replace('\t',' ').replace('\n',' ') for v in vals))
(OUT/'module-matrix.tsv').write_text('\n'.join(lines)+'\n')

with open(OUT/'missing-symbols-summary.tsv','w') as f:
    f.write('symbol\tmodule_count\tversioned_occurrences\tunversioned_occurrences\tclass\tmodules\n')
    for e in freq:
        f.write('\t'.join([e['symbol'],str(e['module_count']),str(e['versioned_occurrences']),str(e['unversioned_occurrences']),e['class'],','.join(e['modules'])]).replace('\n',' ')+'\n')
(OUT/'subsystem-coverage.json').write_text(json.dumps(subsystem_coverage,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'status':'ok','summary':summary,'artifacts':[str(OUT/'module-matrix.json'),str(OUT/'module-matrix.tsv'),str(OUT/'missing-symbols-summary.tsv')]},ensure_ascii=False))
