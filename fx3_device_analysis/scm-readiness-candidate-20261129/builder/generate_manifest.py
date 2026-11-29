#!/usr/bin/env python3
"""Generate input/output hashes, SHA256SUMS and MANIFEST for offline review."""
import hashlib,json
from pathlib import Path
TASK=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 inputs=[
  'source/tested-7216-baseline/usb-cascade-repair.img','source/tested-7216-baseline/kernel.Image','source/tested-7216-baseline/dtb-v3e.dtb','source/tested-7216-baseline/cmdline.txt','source/tested-7216-baseline/initramfs-kcap.cpio','source/tested-7216-baseline/initramfs-kcap.cpio.gz','source/tested-7216-baseline/init_kexecfull.c','source/tested-7216-baseline/modules.dep','source/dt/stock-dtbo-entry-0','source/kernel/kernel-Module.symvers','source/kernel/original-peer-Module.symvers','source/scm-v2/qcom-scm-diag.ko','source/scm-v2/qcom-scm.Module.symvers','source/scm-v2/qcom-scm-kexec-diag-v2.patch','source/scm_runtime.c.inc']
 outputs=[
  'candidate/usb-cascade-repair.img','candidate/kernel.Image','candidate/dtb-v3e.dtb','candidate/scm-readiness-base.dts','candidate/initramfs-kcap.cpio','candidate/initramfs-kcap.cpio.gz','candidate/init_kexecfull','candidate/init_kexecfull.c','candidate/init_kexecfull.patch','candidate/actual-peer.Module.symvers','candidate/module-abi-audit.json','candidate/module-dependency-closure.json','candidate/bootv2-readback.json','candidate/cpio-entry-diff-summary.json','evidence/dt-validation.json','evidence/scm-provider-export-audit.json','evidence/final-static-check.json']
 lines=['# frozen/input hashes']
 for x in inputs:lines.append(f'{sha(TASK/x)}  {x}')
 lines.append('# output hashes')
 for x in outputs:lines.append(f'{sha(TASK/x)}  {x}')
 (TASK/'INPUT_OUTPUT_HASHES.txt').write_text('\n'.join(lines)+'\n')
 files=[]
 for p in sorted(TASK.rglob('*')):
  if p.is_file() and p.name not in ('MANIFEST.json','SHA256SUMS.txt'):
   rel=p.relative_to(TASK).as_posix();files.append({'path':rel,'bytes':p.stat().st_size,'sha256':sha(p)})
 (TASK/'SHA256SUMS.txt').write_text(''.join(f"{x['sha256']}  {x['path']}\n" for x in files))
 manifest={'adb_fastboot_used':False,'artemis_used':False,'device_operations_performed':False,'device_results_present':False,'file_count':len(files)+1,'files':files+[{'path':'SHA256SUMS.txt','bytes':(TASK/'SHA256SUMS.txt').stat().st_size,'sha256':sha(TASK/'SHA256SUMS.txt')}], 'image_sha256':'9367663933073c221b59e282222c32f3d3b793c30b8b5665e378e7223648f249','rebuild_command':'python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/builder/build_candidate.py','future_wrapper_commands_not_executed':['python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/builder/reviewed_run.py scm-readiness-s0','python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/builder/reviewed_run.py scm-readiness-s0 --boot'],'wrapper_invocation':'python3 builder/reviewed_run.py --help only','exclusive_write_root':'/home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129'}
 (TASK/'MANIFEST.json').write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'files':len(files)+1,'manifest':'written'}))
if __name__=='__main__':main()
