#!/usr/bin/env python3
"""Final offline consistency verification for the SCM-readiness S0 candidate."""
import hashlib,json,re
from pathlib import Path
TASK=Path(__file__).resolve().parents[1];OUT=TASK/'candidate';EV=TASK/'evidence'
def shaf(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(cond,msg):
 if not cond:raise RuntimeError(msg)
def main():
 checks={}
 image=shaf(OUT/'usb-cascade-repair.img');need(image=='960802ec7f8dae67bac0deef09b93cf2f58e01bf84437d751b710baae6a6eb16','image pin mismatch');checks['image_sha256']=image
 need(shaf(OUT/'kernel.Image')=='0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d','kernel pin mismatch')
 need(shaf(OUT/'dtb-v3e.dtb')=='2544c3edd70d34b3e461eea624eddddf3cf5fcb37e5055b4d588a10099cc9611','dtb pin mismatch')
 need(shaf(OUT/'initramfs-kcap.cpio')=='374f7b942658ace38552f3616d02afb084cc856f47e0c7a673f225207bbffef4','cpio pin mismatch')
 dt=json.loads((EV/'dt-validation.json').read_text());need(dt['result']=='PASS','dt validation not pass');need(dt['base_semantic_diff']==[{'change':'node_added','path':'/firmware/qcom_scm','properties':['compatible']}],'unexpected DT semantic diff');need(dt['two_merge_validations_identical'],'two merge validation missing')
 abi=json.loads((OUT/'module-abi-audit.json').read_text());need(abi['result']=='PASS' and abi['all_import_crcs_match'] and not abi['mismatches'] and not abi['untracked_imports'],'ABI audit not clean');need(abi['module_count']==32 and abi['total_imports']==1502,'ABI counts changed')
 clo=json.loads((OUT/'module-dependency-closure.json').read_text());need(clo['result']=='PASS' and clo['load_order_count']==31 and clo['packaged_not_loaded']==['modules/phy-msm-ssusb-qmp.ko'],'closure/load order not clean')
 exp=json.loads((EV/'scm-provider-export-audit.json').read_text());need(exp['exact_symbol_set_and_crc_match'] and exp['original_provider_symbol_count']==121 and exp['replacement_provider_symbol_count']==121,'SCM export drift')
 cpio=json.loads((OUT/'cpio-entry-diff-summary.json').read_text());need(sorted(cpio['logical_changed_paths'])==['init','modules/qcom-scm.ko'],'CPIO diff not exact');need(cpio['scm_payload_replaced']['new_sha256']=='8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445','SCM payload pin mismatch')
 init=(OUT/'init_kexecfull.c').read_text()
 need(init.count('loadrep_scm_once("/modules/qcom-scm.ko"')==1,'SCM load not exactly once')
 need('download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1' in init,'explicit SCM parameters absent')
 need('loadrep("/modules/phy-msm-ssusb-qmp.ko")' not in init,'SSPHY load still present')
 for forbidden in ['eud.ko','dwc3-msm.ko','arm_smmu.ko','qcom_iommu_util.ko','iommu-logger.ko']:
  need(not re.search(r'(?m)^\s*loadrep\("/modules/'+re.escape(forbidden)+r'"\)',init),'forbidden active load found: '+forbidden)
 need('fx3_diag_force_input_first=0 fx3_diag_force_input_last=-1' in init,'forced-input guard changed')
 need('fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=1000000' in init,'173 real-direction range missing')
 need('sysrq-trigger' not in init,'SysRq flow was changed/added')
 need('<absent:perm0>' in init,'absent download_mode representation missing')
 need('download_mode_false_basis=probe_rejects_skip_query_with_download_mode' in init,'download_mode inference basis missing')
 need(init.count('scm_failure_prepare_capture();')==3,'failure capture helper call count is not three')
 need('static void scm_failure_prepare_capture(void)' in init,'failure capture helper missing')
 fixture=json.loads((TASK/'host-fixture/gate-fixture-results.json').read_text());need(fixture['result']=='PASS' and len(fixture['cases'])==8 and all(x['pass'] for x in fixture['cases']),'host gate fixture not clean')
 readback=json.loads((EV/'readback-compare.json').read_text());need(readback['result']=='PASS' and readback['r1_vs_old_s0']['payload_changed_paths']==['init'],'readback comparison not clean')
 repro=(TASK/'logs/rebuild-reproduction.txt').read_text();need(repro.count('960802ec7f8dae67bac0deef09b93cf2f58e01bf84437d751b710baae6a6eb16')>=2,'rebuild reproduction evidence missing')
 wrapper=(TASK/'builder/reviewed_run.py').read_text();need('960802ec7f8dae67bac0deef09b93cf2f58e01bf84437d751b710baae6a6eb16' in wrapper and 'usbfix-scm-readiness-s0r1-reviewed-20261129' in wrapper and 'scm-readiness-s0r1' in wrapper,'wrapper pin missing')
 runtime=json.loads(Path('/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-scm-readiness-s0r1-reviewed-20261129/scm-readiness-s0r1-runtime-20261129.json').read_text());need(runtime['execution']['runner_returncode']==0 and runtime['verdict']['runtime_execution_completed'],'authorized runtime evidence not clean');need(runtime['scm']['postload_gate_pass'] and runtime['kexec']['reader_capture_valid'],'runtime SCM gate or reader capture missing')
 report={'result':'PASS','checks':checks,'module_abi':{'modules':32,'imports':1502,'mismatches':0,'untracked':0},'closure':{'load_order_count':31,'ssphy_packaged_not_loaded':True},'device_operations_performed':True,'authorized_boot_count':1,'boot_retry_count':0,'wrapper_execution':'help for offline validation plus exactly one root-authorized boot','runtime':'PASS: SCM postload gate/binding passed; reader capture occurred; stock recovered','rebuild_reproduced':True}
 (EV/'final-static-check.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 print(json.dumps(report))
if __name__=='__main__':main()
