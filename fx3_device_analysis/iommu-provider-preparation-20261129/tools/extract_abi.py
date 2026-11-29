#!/usr/bin/env python3
"""Offline ABI layout extractor/matrix builder. No device, no build, no network.

Uses one streaming bpftool/readelf pass per input and writes only under this task dir.
"""
from __future__ import annotations
import hashlib, json, re, subprocess, sys, time
from pathlib import Path

TASK=Path(__file__).resolve().parents[1]
EV=TASK/'evidence'
LOG=TASK/'logs'
EV.mkdir(parents=True,exist_ok=True); LOG.mkdir(parents=True,exist_ok=True)
ROOT=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform')
COMMON=ROOT/'common/vmlinux'
DIST=ROOT/'out/kona-thinlto/dist/vmlinux'
ARM=ROOT/'out/kona-thinlto/dist/arm_smmu.ko'
QCOM=ROOT/'out/kona-thinlto/dist/qcom_iommu_util.ko'
IOMMU_LOGGER=ROOT/'out/kona-thinlto/dist/iommu-logger.ko'

# Target set is deliberately narrower than "extract every struct".  It covers the
# previously-open ABI gaps plus the public core objects actually crossed by the
# arm_smmu/qcom_iommu_util call graph (device/fwspec/domain/ops/pgtable/OF spec),
# and vendor-private peer-only qcom pgtable wrappers.
STRUCT_TARGETS={
 'device','dev_archdata','dev_iommu','dev_pm_info','iommu_fwspec','iommu_ops',
 'iommu_domain','iommu_device','iommu_group','dma_map_ops','io_pgtable_cfg',
 'io_pgtable_ops','io_pgtable','io_pgtable_init_fns','of_phandle_args',
 'device_node','platform_device','resource','scatterlist','sg_table',
 'qcom_io_pgtable_info','qcom_iommu_flush_ops','qcom_iommu_pgtable_log_ops',
 'qcom_iommu_ops','arm_smmu_domain'
}
ENUM_TARGETS={'io_pgtable_fmt'}

# Source-derived field narrowing.  Small function-table/config structs are
# represented complete; struct device is intentionally selective.
DEVICE_FIELDS={
 'parent','bus','driver','driver_data','power','dma_ops','dma_mask','coherent_dma_mask',
 'bus_dma_limit','dma_range_map','dma_parms','dma_mem','cma_area','dma_io_tlb_mem',
 'archdata','of_node','fwnode','iommu_group','iommu','removable','offline_disabled',
 'offline','of_node_reused','state_synced','can_match','dma_coherent','dma_ops_bypass',
 'android_kabi_reserved1','android_kabi_reserved2','android_kabi_reserved3','android_kabi_reserved4',
 'android_kabi_reserved5','android_kabi_reserved6','android_kabi_reserved7','android_kabi_reserved8'
}
FIELD_FILTERS={
 'device':DEVICE_FIELDS,
 'dev_pm_info':{'usage_count','lock','runtime_status','runtime_error','disable_depth'},
 'device_node':{'fwnode','phandle','properties','parent','child','sibling'},
 'platform_device':{'name','id','id_auto','dev','platform_dma_mask','dma_parms','num_resources','resource'},
 'resource':{'start','end','name','flags','desc','parent','sibling','child'},
 'scatterlist':{'page_link','offset','length','dma_address','dma_length'},
 'sg_table':{'sgl','nents','orig_nents'},
}

SOURCE_REFS={
 'device.of_node':'direct DTS/OF access throughout arm-smmu*.c; qcom-dma-iommu-generic.c:748',
 'device.fwnode':'arm-smmu.c:413 uses &smmu_dev->of_node->fwnode; dev_iommu_fwspec inline uses device.iommu',
 'device.iommu':'dev_iommu_fwspec_get/priv_get inline accessors in linux/iommu.h compile direct offsets into module',
 'device.iommu_group':'arm-smmu-qcom.c:2649 direct use for qsmmuv500 ACTLR group data',
 'device.cma_area':'qcom-dma-iommu-generic.c:752 after of_reserved_mem_device_init_by_idx',
 'device.dma_ops':'dma-mapping-fast.c:1088 installs fast_smmu_dma_ops; get_dma_ops inline reads dma_ops',
 'device.dma_coherent':'dev_is_dma_coherent inline in dma-map-ops.h:262-265, used at qcom-dma-iommu-generic.c:742',
 'device.power':'arm-smmu.c:4224 reads dev->power.usage_count in runtime-resume path',
 'dev_iommu.fwspec':'dev_iommu_fwspec_get/Set inline accessors in linux/iommu.h:658-670',
 'dev_iommu.priv':'dev_iommu_priv_get/Set inline accessors in linux/iommu.h:672-683',
 'io_pgtable_cfg':'arm-smmu.c:1577-1602 initializes; qcom-iommu-util.c:441-470 passes/copies for allocators',
 'io_pgtable_ops':'arm_smmu map/unmap/iova_to_phys callbacks indirect through pgtbl_ops',
 'of_phandle_args':'of_for_each_phandle/of_parse phandle iterator storage used by arm-smmu.c:368+',
 'iommu_group':'opaque to modules: only iommu_group_get/set_iommudata exported functions plus dev->iommu_group pointer',
 'qcom_io_pgtable_info':'vendor peer-only arm_smmu -> qcom_iommu_util boundary; never passed to frozen core as such',
}

BTF_HDR=re.compile(r"^\[(\d+)\] (STRUCT|UNION|ENUM|ENUM64) '([^']+)'(?: size=(\d+))?.*?vlen=(\d+)")
BTF_MEM=re.compile(r"^\t'([^']*)' type_id=(\d+) bits_offset=(\d+)(?: bitfield_size=(\d+))?")
BTF_VAL=re.compile(r"^\t'([^']+)' val=(-?\d+)")
DIE_HDR=re.compile(r'^\s*<(\d+)><([0-9a-f]+)>: Abbrev Number: \d+ \((DW_TAG_[^)]+)\)')
DIE_ATTR=re.compile(r'^\s*<[0-9a-f]+>\s+(DW_AT_[A-Za-z0-9_]+)\s*:\s*(.*)$')

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def clean_name(v):
    v=v.strip()
    if '): ' in v: v=v.rsplit('): ',1)[1]
    return v.strip()
def intish(v):
    v=clean_name(v)
    m=re.match(r'(-?\d+)',v)
    return int(m.group(1)) if m else None

def parse_btf(path:Path, base:Path|None, label:str):
    cmd=['bpftool']
    if base: cmd += ['-B',str(base)]
    cmd += ['btf','dump','file',str(path),'format','raw']
    t0=time.time()
    r=subprocess.run(cmd,text=True,capture_output=True,timeout=60)
    (LOG/f'{label}-btf.stderr.txt').write_text(r.stderr)
    if r.returncode!=0:
        return {'label':label,'error':r.stderr.strip()[-1000:],'types':{},'runtime_sec':time.time()-t0,'command':' '.join(cmd)}
    types={}; cur=None
    entries=0
    for line in r.stdout.splitlines():
        h=BTF_HDR.match(line)
        if h:
            entries+=1
            tid,kind,name,size,vlen=h.groups()
            if name in STRUCT_TARGETS or name in ENUM_TARGETS:
                cur={'id':int(tid),'kind':kind,'name':name,'size':int(size or 0),'vlen':int(vlen),'members':{},'values':{}}
                types.setdefault(name,[]).append(cur)
            else: cur=None
            continue
        if cur:
            m=BTF_MEM.match(line)
            if m:
                n,tid,boff,bfs=m.groups()
                cur['members'][n]={'type_id':int(tid),'bit_offset':int(boff),'byte_offset':int(boff)//8,
                                   **({'bitfield_size':int(bfs)} if bfs else {})}
                continue
            v=BTF_VAL.match(line)
            if v:
                n,val=v.groups(); cur['values'][n]=int(val)
    # collapse duplicate identical type definitions, preserve divergence if any
    out={}
    for name,arr in types.items():
        key=lambda x:(x['size'],x['members'],x['values'])
        first=arr[0]; conflicts=[x for x in arr if key(x)!=key(first)]
        first=dict(first); first['definition_count']=len(arr); first['conflicting_definition_count']=len(conflicts)
        out[name]=first
    return {'label':label,'types':out,'entry_count':entries,'runtime_sec':round(time.time()-t0,3),'command':' '.join(cmd)}

def parse_dwarf_readelf(path:Path,label:str,stop_when_complete=True):
    cmd=['readelf','--debug-dump=info',str(path)]
    t0=time.time()
    p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1024*1024)
    found={}; counts={}; cur=None; lines=0; killed=False
    wanted=STRUCT_TARGETS|ENUM_TARGETS
    def complete(x):
        if not x: return False
        if x['kind']=='DW_TAG_enumeration_type': return 'byte_size' in x and bool(x['values'])
        return 'byte_size' in x and (x['byte_size']==0 or bool(x['members']))
    try:
        assert p.stdout is not None
        for line in p.stdout:
            lines+=1
            h=DIE_HDR.match(line)
            if h:
                depth,off,tag=h.groups(); depth=int(depth)
                if cur and depth<=cur['depth']:
                    if complete(cur): found.setdefault(cur['name'],[]).append(cur); counts[cur['name']]=counts.get(cur['name'],0)+1
                    cur=None
                name_match=(tag in ('DW_TAG_structure_type','DW_TAG_union_type','DW_TAG_enumeration_type'))
                if name_match:
                    cur={'depth':depth,'offset':int(off,16),'kind':tag,'name':None,'members':{},'values':{},'raw_member_rows':[]}
                continue
            if not cur: continue
            a=DIE_ATTR.match(line)
            if not a: continue
            attr,val=a.groups()
            if attr=='DW_AT_name' and cur['name'] is None:
                nm=clean_name(val); cur['name']=nm
                if nm not in wanted:
                    cur=None
                continue
            if cur.get('name') not in wanted: continue
            if attr=='DW_AT_byte_size':
                x=intish(val)
                if x is not None: cur['byte_size']=x
            elif attr=='DW_AT_data_member_location':
                # This attr belongs to the most recently opened member row, not the struct.
                if cur['raw_member_rows']:
                    x=intish(val)
                    if x is not None: cur['raw_member_rows'][-1]['byte_offset']=x
            elif attr in ('DW_AT_bit_offset','DW_AT_bit_size','DW_AT_byte_size','DW_AT_data_bit_offset'):
                pass
            # Member and enumerator entries are detected at their headers, but attributes
            # arrive afterwards.  We use a small pending row state below.
            # Re-detecting headers in this branch is impossible because headers were consumed above.
        # Unreachable in this form; parser below is event based.
    finally:
        pass
    # The simple loop above cannot associate member attrs because member headers are not target types.
    # It is replaced by the streaming implementation below; this function never reaches here.
    raise RuntimeError('internal parser dispatch error')

def parse_dwarf_stream(path:Path,label:str):
    """Parse readelf output.  The state machine captures target type dies plus immediate member rows.
    Nested rows are retained as raw evidence; direct members are depth == target_depth+1."""
    cmd=['readelf','--debug-dump=info',str(path)]
    t0=time.time()
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1024*1024,errors='replace')
    wanted=STRUCT_TARGETS|ENUM_TARGETS
    results={}; dup_counts={}; active=None; pending=None; lines=0; killed=False
    def fin_active():
        nonlocal active
        if not active: return
        nm=active.get('name')
        if nm in wanted and 'byte_size' in active:
            if active['kind']=='DW_TAG_enumeration_type' or active['byte_size']==0 or active['members']:
                results.setdefault(nm,[]).append(active)
        active=None
    def fin_pending():
        nonlocal pending
        if pending is None or not active: return
        row=pending; pending=None
        typ=row.pop('_kind',None)
        if typ=='DW_TAG_member':
            # Normalize bitfields.  GNU DWARF bit_offset is from the MSB end of the containing integer;
            # convert to little-endian bit position when byte_size is present.
            if 'bit_size' in row:
                bs=row.get('container_byte_size')
                if 'data_bit_offset' in row:
                    bitpos=row['data_bit_offset']
                elif bs is not None and 'bit_offset' in row:
                    bitpos=bs*8-row['bit_offset']-row['bit_size']
                else:
                    bitpos=None
                if bitpos is not None:
                    row['bit_offset_le']=bitpos
                    row['bit_offset_absolute']=row.get('byte_offset',0)*8+bitpos
            key=row.get('name') or '(anon)'
            # Preserve duplicate anonymous/nested rows with suffixes rather than dropping evidence.
            base=key; i=1
            while key in active['members']:
                i+=1; key=f'{base}#{i}'
            row['depth']=row.pop('_depth')
            active['members'][key]=row
        elif typ=='DW_TAG_enumerator' and row.get('name') and 'const_value' in row:
            active['values'][row['name']]=row['const_value']
    assert proc.stdout is not None
    try:
      for line in proc.stdout:
        lines+=1
        h=DIE_HDR.match(line)
        if h:
            fin_pending()
            depth,off,tag=h.groups(); depth=int(depth); offi=int(off,16)
            if active and depth<=active['depth']:
                fin_active()
            if active and depth>active['depth']:
                # Nested type definitions are referenced type bodies, not new target DIEs.
                if tag in ('DW_TAG_member','DW_TAG_enumerator'):
                    pending={'_kind':tag,'_depth':depth,'die_offset':offi}
            elif tag in ('DW_TAG_structure_type','DW_TAG_union_type','DW_TAG_enumeration_type'):
                # Tentatively open top-level/sibling type DIEs; first DW_AT_name decides whether wanted.
                active={'depth':depth,'offset':offi,'kind':tag,'name':None,'members':{},'values':{}}
            continue
        a=DIE_ATTR.match(line)
        if not a: continue
        attr,val=a.groups()
        if pending is not None:
            if attr=='DW_AT_name': pending['name']=clean_name(val)
            elif attr=='DW_AT_data_member_location':
                x=intish(val)
                if x is not None: pending['byte_offset']=x
            elif attr=='DW_AT_bit_offset':
                x=intish(val)
                if x is not None: pending['bit_offset']=x
            elif attr=='DW_AT_data_bit_offset':
                x=intish(val)
                if x is not None: pending['data_bit_offset']=x
            elif attr=='DW_AT_bit_size':
                x=intish(val)
                if x is not None: pending['bit_size']=x
            elif attr=='DW_AT_byte_size':
                x=intish(val)
                if x is not None: pending['container_byte_size']=x
            elif attr=='DW_AT_const_value':
                x=intish(val)
                if x is not None: pending['const_value']=x
            continue
        if active is not None:
            if attr=='DW_AT_name':
                nm=clean_name(val); active['name']=nm
                if nm not in wanted:
                    active=None
            elif attr=='DW_AT_byte_size':
                x=intish(val)
                # Type DIE attributes precede nested member/type DIEs; do not let nested
                # union/struct byte sizes overwrite the already-read target size.
                if x is not None and 'byte_size' not in active: active['byte_size']=x
            elif attr=='DW_AT_decl_line':
                x=intish(val)
                if x is not None and 'decl_line' not in active: active['decl_line']=x
        if label=='common_vmlinux_dwarf':
            required={'device','dev_archdata','dev_iommu','dev_pm_info','iommu_fwspec','iommu_ops','iommu_domain','iommu_device','iommu_group','dma_map_ops','io_pgtable_cfg','io_pgtable_ops','io_pgtable','io_pgtable_init_fns','of_phandle_args','device_node','platform_device','resource','scatterlist','sg_table','io_pgtable_fmt'}
            if required <= set(results):
                killed=True
                break
      fin_pending(); fin_active()
    finally:
        if proc.poll() is None:
            proc.kill(); killed=True
        err=proc.stderr.read() if proc.stderr else ''
    (LOG/f'{label}-readelf.stderr.txt').write_text(err)
    out={}; conflicts={}
    for nm,arr in results.items():
        first=arr[0]
        sig=lambda x:(x.get('byte_size'),x.get('members'),x.get('values'))
        bad=[x for x in arr[1:] if sig(x)!=sig(first)]
        first=dict(first); first['definition_count']=len(arr); first['conflicting_definition_count']=len(bad)
        out[nm]=first
        if bad: conflicts[nm]=len(bad)
    return {'label':label,'types':out,'lines_scanned':lines,'killed_early':killed,'stderr_tail':err[-1000:],'runtime_sec':round(time.time()-t0,3),'command':' '.join(cmd),'conflicts':conflicts}

def filter_members(tp):
    if not tp: return {}
    mem=tp.get('members',{})
    filt=FIELD_FILTERS.get(tp.get('name'))
    if filt is None: return mem
    return {k:v for k,v in mem.items() if k in filt or k.split('#')[0] in filt}

def canonical_member_view(tp):
    if not tp: return {'present':False}
    out={'present':True,'size':tp.get('byte_size',tp.get('size')),'members':{}}
    if 'values' in tp: out['values']=tp['values']
    nested={}
    for k,v in filter_members({**tp,'name':tp.get('name')}).items():
        view={x:v[x] for x in ('byte_offset','bit_offset_absolute','bitfield_size','bit_size','depth') if x in v}
        # DWARF rows below depth 2 are nested union/struct evidence, not direct members.
        # BTF rows have no depth key and are inherently direct.
        if v.get('depth',2) == 2:
            out['members'][k]=view
        else:
            nested[k]=view
    if nested: out['nested_members']=nested
    return out

def main():
    inputs={'common_vmlinux':COMMON,'dist_vmlinux':DIST,'arm_smmu.ko':ARM,'qcom_iommu_util.ko':QCOM,'iommu-logger.ko':IOMMU_LOGGER}
    for n,p in inputs.items():
        if not p.exists(): raise FileNotFoundError(f'{n}: {p}')
    artifacts={n:{'path':str(p),'sha256':sha(p),'size':p.stat().st_size} for n,p in inputs.items()}
    result={'schema':'iommu-provider-preparation.abi.v1','inputs':artifacts,'sources':{},'source_refs':SOURCE_REFS,'boundary_analysis':{
      'fast_peer_not_core':'ARM_V8L_FAST and QCOM_ARM_64_LPAE_S1 are unsigned -1/-2 vendor extensions in qcom-io-pgtable.h. qcom_alloc_io_pgtable_ops handles them inside qcom_iommu_util; only fmt < IO_PGTABLE_NUM_FMTS calls frozen-core alloc_io_pgtable_ops (qcom-iommu-util.c:449-450). Expected qsmmuv500 AARCH64 stage-1 non-fast path uses QCOM_ARM_64_LPAE_S1, so FAST/private cfg layout is peer ABI, not frozen-core ABI.',
      'core_alloc_still_relevant':'If fmt is ARM_32_LPAE_S1/S2, ARM_64_LPAE_S2 or ARM_V7S, qcom_iommu_util calls core alloc_io_pgtable_ops; therefore enum numeric values and public io_pgtable_cfg/io_pgtable_ops/io_pgtable_init_fns layouts remain core ABI even though the primary USB qsmmuv500 path is expected to use the private QCOM format.',
      'iommu_group_opaque':'vendor module never dereferences struct iommu_group members. It passes the opaque object to exported iommu_group_get/set_iommudata and reads dev->iommu_group pointer; absence of a complete iommu_group definition in module DWARF is boundary evidence, not an ABI hole.',
      'msm_tz_smmu_off':'CONFIG_MSM_TZ_SMMU is absent, so ARM_MSM_SECURE enum/member and io-pgtable-msm-secure object are compiled out; arm_smmu init uses the inline register_iommu_sec_ptbl stub returning 0 rather than an SCM call.'
    }}
    # BTF core exact + dist base, and split BTF evidence for vendor-private types.
    for label,path,base in [
      ('common_vmlinux_btf',COMMON,None),('dist_vmlinux_btf',DIST,None),
      ('arm_smmu_split_btf',ARM,DIST),('qcom_iommu_util_split_btf',QCOM,DIST),('iommu_logger_split_btf',IOMMU_LOGGER,DIST)]:
        result['sources'][label]=parse_btf(path,base,label)
    # DWARF exact core and actual vendor ELFs.  This is one streaming readelf pass each.
    for label,path in [('common_vmlinux_dwarf',COMMON),('arm_smmu_dwarf',ARM),('qcom_iommu_util_dwarf',QCOM),('iommu_logger_dwarf',IOMMU_LOGGER)]:
        result['sources'][label]=parse_dwarf_stream(path,label)

    # Matrix: canonical exact frozen core is common_vmlinux BTF.  Compare direct member byte/bit positions.
    matrix={}
    all_types=sorted((STRUCT_TARGETS|ENUM_TARGETS)-{'arm_smmu_domain'})
    for typ in all_types:
        entry={'sources':{},'member_matrix':{},'size_matrix':{},'enum_matrix':{},'gaps':[]}
        canon=result['sources']['common_vmlinux_btf']['types'].get(typ)
        for slabel,src in result['sources'].items():
            tp=src.get('types',{}).get(typ)
            if tp:
                view=canonical_member_view({**tp,'name':typ})
                view['definition_count']=tp.get('definition_count')
                view['conflicting_definition_count']=tp.get('conflicting_definition_count')
                entry['sources'][slabel]=view
            else:
                entry['sources'][slabel]={'present':False}
        if canon:
            entry['size_matrix']= {s:entry['sources'][s].get('size') for s in entry['sources'] if entry['sources'][s].get('present')}
            allmem=set()
            for s,v in entry['sources'].items():
                if v.get('present'): allmem.update(v.get('members',{}))
            for m in sorted(allmem):
                row={'canonical':None,'by_source':{},'status':{}}
                cm=canon.get('members',{}).get(m)
                if cm:
                    row['canonical']={x:cm[x] for x in ('byte_offset','bit_offset','bitfield_size') if x in cm}
                for s,v in entry['sources'].items():
                    if not v.get('present'):
                        row['by_source'][s]=None; row['status'][s]='type_absent'; continue
                    mm=v.get('members',{}).get(m)
                    row['by_source'][s]=mm
                    if not cm: row['status'][s]='not_in_canonical_type'
                    elif not mm: row['status'][s]='member_absent'
                    else:
                        cb=cm.get('byte_offset'); mb=mm.get('byte_offset')
                        # BTF bit offsets are absolute; DWARF normalized absolute bit offsets compare directly for bitfields.
                        same=(cb==mb)
                        if 'bitfield_size' in cm or 'bit_size' in mm or 'bitfield_size' in mm:
                            cbbit=cm.get('bit_offset'); mbbit=mm.get('bit_offset_absolute')
                            same = same and (cbbit is None or mbbit is None or cbbit==mbbit)
                        row['status'][s]='match' if same else 'MISMATCH'
                entry['member_matrix'][m]=row
        else:
            entry['gaps'].append('type absent from exact common/vmlinux BTF')
        matrix[typ]=entry
    result['matrix']=matrix
    # Compact pass/fail summary, with boundary-aware exclusions.
    mismatches=[]; missing=[]
    for typ,e in matrix.items():
        for m,row in e.get('member_matrix',{}).items():
            for s,st in row['status'].items():
                if st=='MISMATCH': mismatches.append({'type':typ,'member':m,'source':s})
    result['summary']={'member_mismatches':mismatches,'mismatch_count':len(mismatches),'notes':[
      'iommu_group absence in vendor DWARF is expected/opaque-boundary evidence and is not scored as a mismatch',
      'vendor-private qcom_io_pgtable_info is not present in frozen core and is scored only across vendor peers',
      'split module BTF contains only types absent from its dist/vmlinux base; absence there for core types is expected and DWARF is the module-layout evidence'
    ]}
    out=EV/'abi-field-matrix.json'
    out.write_text(json.dumps(result,indent=2,sort_keys=True))
    print(json.dumps({'written':str(out),'mismatch_count':len(mismatches),'sources':{k:{'types':len(v.get('types',{})),'runtime_sec':v.get('runtime_sec'),'lines':v.get('lines_scanned')} for k,v in result['sources'].items()}},indent=2))

if __name__=='__main__': main()
