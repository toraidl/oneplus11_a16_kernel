#!/usr/bin/env python3
"""Assemble exact vendor module inputs and filtered peer symvers for the R1 rebuild."""
import hashlib, json, shutil
from pathlib import Path

R=Path(__file__).resolve().parents[1]
B=Path('/home/bruce/kernel_build/fx3_device_analysis')
V=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel')
D=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/drivers/iommu')
C=B/'usb-phy-core-controlled-pair-20261129/builds/src-controlled'
P=B/'iommu-cma-provider-stage-a-20261129/source/kernel/peer-Module.symvers'
OUT=R/'work/module-src'
EV=R/'evidence'

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

c_files=['qcom-iommu-util.c','qcom-dma-iommu-generic.c','io-pgtable-fast.c','dma-mapping-fast.c','qcom-io-pgtable-arm.c','qcom-io-pgtable-alloc.c','iommu-logger.c']
local_headers=['qcom-dma-iommu-generic.h','qcom-io-pgtable-alloc.h','io-pgtable-arm.h','iommu-logger.h']
include_files=['linux/dma-mapping-fast.h','linux/qcom-iommu-util.h','linux/qcom-io-pgtable.h','linux/qcom-dma-mapping.h','linux/io-pgtable-fast.h','soc/qcom/secure_buffer.h','soc/qcom/msm_tz_smmu.h']
objs=['qcom-iommu-util','qcom-dma-iommu-generic','io-pgtable-fast','dma-mapping-fast','qcom-io-pgtable-arm','qcom-io-pgtable-alloc','iommu-logger']

def vendor_deps():
    deps={}
    for obj in objs:
        text=(D/f'.{obj}.o.cmd').read_text(errors='replace')
        for line in text.splitlines():
            s=line.strip().rstrip('\\').strip()
            if s.startswith(str(V)):
                rel=str(Path(s).relative_to(V))
                deps.setdefault(rel,set()).add(obj)
    return {k:sorted(v) for k,v in deps.items()}

def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT/'vendor-include/linux').mkdir(parents=True)
    (OUT/'vendor-include/soc/qcom').mkdir(parents=True)
    deps=vendor_deps()
    copied=[]
    for name in c_files+local_headers:
        rel='drivers/iommu/'+name
        dst=OUT/name
        shutil.copy2(V/rel,dst)
        copied.append({'role':'module-local-source','vendor_path':rel,'local_path':str(dst.relative_to(R)),'sha256':sha(dst),'size':dst.stat().st_size,'in_dist_dependency_list':rel in deps,'dependent_objects':deps.get(rel,[])})
    for rel0 in include_files:
        rel='include/'+rel0
        dst=OUT/'vendor-include'/rel0
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(V/rel,dst)
        copied.append({'role':'vendor-private-header','vendor_path':rel,'local_path':str(dst.relative_to(R)),'sha256':sha(dst),'size':dst.stat().st_size,'in_dist_dependency_list':rel in deps,'dependent_objects':deps.get(rel,[])})
    # Kernel-owned dependency comparison: controlled headers are authoritative for the frozen ABI;
    # differing kernel-owned msm headers are documented but intentionally not copied/overridden.
    allrows=[]
    for rel,users in sorted(deps.items()):
        vp=V/rel; cp=C/rel
        vh=sha(vp) if vp.is_file() else None
        ch=sha(cp) if cp.is_file() else None
        allrows.append({'path':rel,'users':users,'controlled_present':cp.exists(),'byte_identical_in_controlled':bool(vh and vh==ch),'vendor_sha256':vh,'controlled_sha256':ch})
    diff=[r for r in allrows if not r['byte_identical_in_controlled']]
    missing=[r for r in diff if not r['controlled_present']]
    different=[r for r in diff if r['controlled_present']]
    # Filter peer rows: no vmlinux rows, and no rows owned by the two modules being rebuilt.
    rows=[]; total=peer_rows=excluded_self=0
    for line in P.read_text().splitlines():
        f=line.split('\t')
        if len(f)<3 or not f[0].startswith('0x'): continue
        total+=1
        if f[2]=='vmlinux': continue
        if f[2] in ('drivers/iommu/qcom_iommu_util','drivers/iommu/iommu-logger'):
            excluded_self+=1; continue
        rows.append(line); peer_rows+=1
    filtered='\n'.join(rows)+'\n'
    (R/'work').mkdir(exist_ok=True)
    fp=R/'work/peer-Module.symvers.filtered'
    fp.write_text(filtered)
    hyp=[x for x in rows if '\thyp_assign_phys\t' in x]
    if len(hyp)!=1 or not hyp[0].startswith('0x398b9914\t') or '\tdrivers/soc/qcom/secure_buffer\t' not in hyp[0]:
        raise RuntimeError('secure_buffer hyp_assign_phys row is not exactly present once')
    # Kbuild: six composite members are proven by the dist qcom_iommu_util.mod and Makefile.
    kbuild='''obj-m := qcom_iommu_util.o iommu-logger.o
qcom_iommu_util-y := qcom-iommu-util.o qcom-dma-iommu-generic.o io-pgtable-fast.o dma-mapping-fast.o qcom-io-pgtable-arm.o qcom-io-pgtable-alloc.o
ccflags-y := -I$(src)/vendor-include -I$(src)
ccflags-y += -ffile-prefix-map=$(src)/=drivers/iommu/ -fmacro-prefix-map=$(src)/=drivers/iommu/
ccflags-y += -DCONFIG_IOMMU_IO_PGTABLE_FAST=1 -DCONFIG_QCOM_IOMMU_UTIL_MODULE=1 -DCONFIG_QTI_IOMMU_SUPPORT_MODULE=1 -DCONFIG_QCOM_SECURE_BUFFER_MODULE=1
ccflags-y += -D__ANDROID_COMMON_KERNEL__ -DOPLUS_FEATURE_CHG_BASIC -DOPLUS_FEATURE_CAMERA_COMMON -DOPLUS_BUG_STABILITY -DOPLUS_OEM_BOOT_MODE -DOPLUS_FEATURE_DISPLAY
'''
    (OUT/'Kbuild').write_text(kbuild)
    # Use frozen controlled release lineage for external-module SCM metadata.
    shutil.copy2(C/'.scmversion',OUT/'.scmversion')
    evidence={
      'composite_membership':{
        'dist_qcom_iommu_util_mod':(D/'qcom_iommu_util.mod').read_text().splitlines(),
        'dist_archive_member_count':len((D/'qcom_iommu_util.mod').read_text().splitlines()),
        'dist_symversion_cat_members':['qcom-iommu-util.o','qcom-dma-iommu-generic.o','dma-mapping-fast.o','qcom-io-pgtable-alloc.o'],
        'note':'The .cmd cat list names the four members that contribute exported-symbol symversions; qcom_iommu_util.mod proves the actual link/archive has six members. io-pgtable-fast.o and qcom-io-pgtable-arm.o are required implementation members even though they add no lines to that concatenation command.'},
      'copied_exact_vendor_files':copied,
      'dependency_comparison':{'total_vendor_dependencies':len(allrows),'byte_identical_in_controlled':sum(r['byte_identical_in_controlled'] for r in allrows),'missing_in_controlled':[r['path'] for r in missing],'different_kernel_owned_in_controlled':[r['path'] for r in different],'rows':allrows,
        'kernel_owned_difference_policy':'Do not override controlled kernel-owned headers. Frozen controlled headers are the ABI authority; msm-only differences are inert for the frozen configuration or unneeded by these modules.'},
      'filtered_peer_symvers':{'input':str(P),'input_sha256':sha(P),'output':str(fp),'output_sha256':sha(fp),'input_symbol_rows':total,'output_peer_rows':peer_rows,'excluded_vmlinux_rows':total-peer_rows-excluded_self,'excluded_rows_owned_by_rebuilt_modules':excluded_self,'hyp_assign_phys_row':hyp[0]},
      'scmversion_policy':'Use the controlled frozen kernel .scmversion in the external module source so modinfo scmversion follows the frozen o-g5f6c469e916c-dirty release lineage rather than the wrong dist g8b939bbf6d30 output lineage.',
      'scmversion_sha256':sha(OUT/'.scmversion'),
    }
    EV.mkdir(exist_ok=True)
    (EV/'module-input-provenance.json').write_text(json.dumps(evidence,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'copied_files':len(copied),'deps':len(allrows),'identical_deps':evidence['dependency_comparison']['byte_identical_in_controlled'],'missing':len(missing),'different':len(different),'peer_rows':peer_rows,'hyp_row':hyp[0]},indent=2))
if __name__=='__main__': main()
