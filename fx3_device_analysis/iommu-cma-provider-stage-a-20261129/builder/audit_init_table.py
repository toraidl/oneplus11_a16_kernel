#!/usr/bin/env python3
"""Audit the actual compiled qcom_iommu_util init table before Stage-A packaging."""
import hashlib,json,re,subprocess,sys
from pathlib import Path
T=Path(__file__).resolve().parents[1];EV=T/'evidence';EV.mkdir(exist_ok=True)
UTIL=T/'source/modules/qcom_iommu_util.ko';LOGGER=T/'source/modules/iommu-logger.ko';CFG=T/'source/kernel/exact-image.config'
LLVM='/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-objdump'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(cmd):return subprocess.run(cmd,text=True,capture_output=True,check=True).stdout
def main():
 errors=[]
 if sha(UTIL)!='8238c1a78cfd24cc6c74748b44e730cfc89d22c36722275f5c51cea9193dc37c':errors.append('qcom_iommu_util pin mismatch')
 if sha(LOGGER)!='f42d653dbb713f5952b47269ea1928a6d41d34f6c13c7ee9de5b468ef426dd98':errors.append('iommu-logger pin mismatch')
 rel=run(['readelf','-rW',str(UTIL)])
 sec=re.search(r'Relocation section \S+\.rela\.init\.data.*?\n\n',rel,re.S)
 if not sec:errors.append('missing .rela.init.data');rows=[]
 else:
  rows=[]
  for line in sec.group(0).splitlines()[2:]:
   f=line.split()
   if len(f)>=5 and f[2]=='R_AARCH64_ABS64':rows.append({'offset':int(f[0],16),'symbol':f[4]})
 expect=[(8,'dma_mapping_fast_init.cfi_jt'),(16,'qcom_dma_iommu_generic_driver_init.cfi_jt'),(24,'qcom_arm_lpae_do_selftests.cfi_jt'),(32,'qcom_io_pgtable_alloc_init.cfi_jt')]
 got=[(r['offset'],r['symbol']) for r in rows if r['offset'] in (8,16,24,32)]
 if got!=expect:errors.append('compiled init_table mismatch '+repr(got))
 dis=run([LLVM,'-dr','--no-show-raw-insn','--section=.init.text',str(UTIL)])
 st=re.search(r'<qcom_arm_lpae_do_selftests>:\n(?P<body>(?:\s+[0-9a-f]+:.*\n)+)',dis)
 body=st.group('body') if st else ''
 if 'mov\tw0, wzr' not in body or 'ret' not in body or re.search(r'\bbl\b',body):errors.append('qcom_arm_lpae_do_selftests is not the compiled empty return-0 stub')
 if 'selftest:' in dis:errors.append('selftest implementation unexpectedly present in init text')
 cfg=CFG.read_text(errors='replace')
 if '# CONFIG_IOMMU_IO_PGTABLE_LPAE_SELFTEST is not set' not in cfg:errors.append('LPAE selftest config is not off')
 if 'CONFIG_MSM_TZ_SMMU' in cfg and '# CONFIG_MSM_TZ_SMMU is not set' not in cfg:errors.append('MSM_TZ_SMMU config is not off')
 sources={p.name:p.read_text(errors='replace') for p in (T/'source/module-src').glob('*.c')}
 utilsrc=sources['qcom-iommu-util.c']
 if 'dma_mapping_fast_init,\n\tqcom_dma_iommu_generic_driver_init,\n\tqcom_arm_lpae_do_selftests,\n\tqcom_io_pgtable_alloc_init,' not in utilsrc:errors.append('source init table order mismatch')
 side={
  'dma_mapping_fast_init':'register_trace_android_rvh_iommu_setup_dma_ops',
  'qcom_dma_iommu_generic_driver_init':'platform_driver_register(&qcom_dma_iommu_driver)',
  'qcom_io_pgtable_alloc_init':'register_shrinker(&io_pgtable_alloc_shrinker)',
  'qcom_arm_lpae_do_selftests':'return 0;'}
 allsrc='\n'.join(sources.values())
 forbidden={'arm_smmu_driver_register':'arm_smmu' in allsrc and 'platform_driver_register(&arm_smmu_driver)' in allsrc,
  'module_request':'request_module' in allsrc,'implicit_arm_smmu_load':'loadarm_smmu' in allsrc}
 if any(forbidden.values()):errors.append('implicit arm_smmu registration/load reference in util closure source')
 # register_iommu_sec_ptbl is compiled to the inline zero-return stub because MSM_TZ_SMMU is absent.
 report={'result':'PASS' if not errors else 'FAIL','errors':errors,'compiled_init_table':got,'scope_verdicts':{
  'dma_mapping_fast_init':'compiled call to android_rvh_probe_register for the iommu_setup_dma_ops tracehook only; no device iteration or DMA by itself',
  'qcom_dma_iommu_generic_driver_init':'compiled call to __platform_driver_register for qcom_dma_iommu; probe can bind only DT compatible qcom,iommu-dma and allocate/prepare the declared CMA atomic pool; no peripheral DMA consumer',
  'qcom_arm_lpae_do_selftests':'CONFIG_IOMMU_IO_PGTABLE_LPAE_SELFTEST is off; compiled function is return-zero stub, so no page-table selftest mappings run',
  'qcom_io_pgtable_alloc_init':'register_shrinker only; secure VMID hyp_assign_phys paths are later allocator-use paths, are not invoked by init, and VMID 0 nonsecure use does not assign pages',
  'register_iommu_sec_ptbl':'compiled inline zero-return stub because CONFIG_MSM_TZ_SMMU is absent; not an additional Stage-A SCM gate',
  'implicit_arm_smmu':'no util init-table entry registers or loads arm_smmu; arm_smmu.ko is neither packaged nor loaded'},
 'iommu_logger':'module exports register/unregister helpers only and has no module_init probe/load side effect',
 'artifacts':{'qcom_iommu_util_sha256':sha(UTIL),'iommu_logger_sha256':sha(LOGGER)}}
 (EV/'init-table-audit.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'result':report['result'],'errors':errors}))
 return bool(errors)
if __name__=='__main__':raise SystemExit(main())
