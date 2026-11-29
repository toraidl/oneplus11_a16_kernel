#!/usr/bin/env python3
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

TASK = Path('/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129')
B = Path('/home/bruce/kernel_build/fx3_device_analysis')
OLD = B / 'dwc3-gdsc-only-patch-20261129'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def file_info(path):
    path = Path(path)
    return {'path': str(path), 'sha256': sha(path), 'size': path.stat().st_size}

def read_json(path):
    return json.loads(Path(path).read_text())

def count_in_file(path, needle):
    try:
        return Path(path).read_text(errors='replace').count(needle)
    except FileNotFoundError:
        return -1

patchgen = read_json(TASK / 'evidence/patch-generation.json')
audit = read_json(TASK / 'evidence/audit-module-abi.json')
coverage = read_json(TASK / 'evidence/breadcrumb-coverage.json')
old_audit = read_json(OLD / 'evidence/audit-module-abi.json')

repro = {}
for line in (TASK / 'evidence/reproducibility.txt').read_text().splitlines():
    if '=' in line:
        k, v = line.split('=', 1)
        repro[k] = v

compiler = (TASK / 'evidence/compiler-version.txt').read_text().strip()
old_imp = old_audit['modules']['new']['import_map']
new_imp = audit['modules']['new']['import_map']
common = set(old_imp) & set(new_imp)
old_new_compare = {
    'old_gdsc_only_module': old_audit['modules']['new']['path'],
    'old_gdsc_only_sha256': old_audit['modules']['new']['sha256'],
    'new_breadcrumb_sha256': audit['modules']['new']['sha256'],
    'old_imports': len(old_imp),
    'new_imports': len(new_imp),
    'only_in_old_gdsc_only': sorted(set(old_imp) - set(new_imp)),
    'only_in_breadcrumb': sorted(set(new_imp) - set(old_imp)),
    'crc_changed_common': [
        {'symbol': s, 'old_crc': old_imp[s], 'new_crc': new_imp[s]}
        for s in sorted(common) if old_imp[s] != new_imp[s]
    ],
    'same_import_surface_and_crcs': set(old_imp) == set(new_imp) and all(old_imp[s] == new_imp[s] for s in common),
    'same_vermagic': old_audit['modules']['new']['vermagic'] == audit['modules']['new']['vermagic'],
    'same_depends': old_audit['modules']['new']['depends'] == audit['modules']['new']['depends'],
    'same_softdep': old_audit['modules']['new']['softdep'] == audit['modules']['new']['softdep'],
}

result = {
    'schema': 'dwc3-probe-breadcrumb-evidence-v1',
    'generated_utc': datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z'),
    'device_operations_performed': False,
    'adb_fastboot_su_dev_operations': 'none; host-only patch generation, source copy, kernel module build and static ELF/modversion audit',
    'write_scope': str(TASK) + ' only',
    'artifact': file_info(TASK / 'out/dwc3-msm.ko'),
    'deliverables': {
        'gdsc_only_patch': file_info(TASK / 'patch/dwc3-msm-gdsc-only.patch'),
        'probe_breadcrumb_patch': file_info(TASK / 'patch/dwc3-msm-probe-breadcrumb.patch'),
        'patched_gdsc_source': file_info(TASK / 'modules/dwc3-msm-core.gdsc.c'),
        'patched_breadcrumb_source': file_info(TASK / 'modules/dwc3-msm-core.c'),
        'build_script': file_info(TASK / 'build-modules.sh'),
        'patch_generator': file_info(TASK / 'builder/make_breadcrumb_patch.py'),
        'abi_audit_script': file_info(TASK / 'builder/audit_module.py'),
        'breadcrumb_validator': file_info(TASK / 'builder/validate_breadcrumbs.py'),
        'abi_audit_report': file_info(TASK / 'evidence/audit-module-abi.json'),
        'breadcrumb_coverage_report': file_info(TASK / 'evidence/breadcrumb-coverage.json'),
    },
    'inputs': {
        'canonical_dwc3_msm_core': file_info('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c'),
        'controlled_source_tree': str(B / 'usb-phy-core-private-build-20261129/builds/src-baseline'),
        'controlled_module_symvers': file_info(B / 'usb-phy-core-private-build-20261129/builds/src-baseline/Module.symvers'),
        'controlled_config': file_info(B / 'usb-phy-core-private-build-20261129/builds/src-baseline/.config'),
        'frozen_vmlinux': file_info(B / 'usb-phy-core-private-build-20261129/frozen/critical-artifacts/vmlinux'),
        'frozen_utsrelease': '#define UTS_RELEASE "5.15.197-o-g5f6c469e916c-dirty"',
        'peer_module_symvers': file_info(B / 'iommu-cma-provider-stage-a-r1-20261129/source/kernel/peer-Module.symvers'),
        'dist_dwc3_msm': file_info(B / 'msm-dwc3-consumer-stage-d0-20261129/dist-modules/dwc3-msm.ko'),
        'base_gdsc_only_patch': file_info(TASK / 'patch/dwc3-msm-gdsc-only.patch'),
    },
    'patch': {
        'apply_order': [
            'vendor dwc3-msm-core.c',
            'dwc3-msm-gdsc-only.patch',
            'dwc3-msm-probe-breadcrumb.patch',
        ],
        'base_gdsc_patched_sha256': patchgen['base_sha256'],
        'final_breadcrumb_source_sha256': patchgen['output_source_sha256'],
        'breadcrumb_patch_sha256': patchgen['output_patch_sha256'],
        'pure_addition': patchgen['pure_addition'],
        'diff_added_lines': patchgen['diff_added_lines'],
        'diff_removed_lines': patchgen['diff_removed_lines'],
        'insertion_count': patchgen['insertion_count'],
        'insertions': patchgen['insertions'],
        'required_steps': coverage['required_steps'],
        'structured_log_format': 'DWC3-PROBE-BREADCRUMB step=<name> ret=<n> [optional context fields]',
        'control_flow_changes': 'none; patch validation found zero removed source lines and only additive log statements',
    },
    'breadcrumb_coverage': {
        'report': str(TASK / 'evidence/breadcrumb-coverage.json'),
        'pass': coverage['pass'],
        'goto_err_count': coverage['goto_err_count'],
        'goto_put_dwc3_count': coverage['goto_put_dwc3_count'],
        'all_goto_error_paths_covered': coverage['all_goto_error_paths_covered'],
        'steps_in_source': coverage['steps_in_source'],
        'steps_in_module': coverage['steps_in_module'],
        'missing_required_steps_in_source': coverage['missing_required_steps_in_source'],
        'missing_required_steps_in_module': coverage['missing_required_steps_in_module'],
        'format_strings_in_module': coverage['breadcrumb_format_strings_in_module'],
    },
    'build': {
        'command': 'bash ' + str(TASK / 'build-modules.sh'),
        'audit_command': 'python3 ' + str(TASK / 'builder/audit_module.py'),
        'validate_command': 'python3 ' + str(TASK / 'builder/validate_breadcrumbs.py'),
        'compiler': compiler,
        'compile_warnings': count_in_file(TASK / 'logs/kbuild.log', 'warning:'),
        'compile_errors': count_in_file(TASK / 'logs/kbuild.log', 'error:'),
        'explicit_compatibility_defines': [
            'CONFIG_USB_DWC3_MSM_MODULE=1',
            'CONFIG_USB_REDRIVER_MODULE=1',
            'CONFIG_IPC_LOGGING_MODULE=1',
            'OPLUS_FEATURE_CHG_BASIC',
        ],
        'kernel_copy': str(TASK / 'kernel'),
        'module_copy': str(TASK / 'modules'),
        'make': 'make -C kernel M=modules ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- KBUILD_EXTRA_SYMBOLS=modules/dwc3-peer.symvers -j6 V=1 modules',
        'peer_symvers_rows': 13,
        'reproducibility': {
            'first_sha256': repro.get('first'),
            'second_sha256': repro.get('second'),
            'result': repro.get('result'),
            'unchanged': repro.get('result') == 'unchanged' and repro.get('first') == repro.get('second'),
        },
    },
    'abi_audit': {
        'report': str(TASK / 'evidence/audit-module-abi.json'),
        'pass': audit['pass'],
        'imports': audit['modules']['new']['imports'],
        'kernel_imports': audit['modules']['new']['kernel_imports'],
        'peer_imports': audit['modules']['new']['peer_imports'],
        'crc_mismatches': len(audit['modules']['new']['crc_mismatches']),
        'untracked_imports': len(audit['modules']['new']['untracked_imports']),
        'module_layout_crc': audit['modules']['new']['module_layout_crc'],
        'vermagic': audit['modules']['new']['vermagic'],
        'parameters': audit['modules']['new']['parameters'],
        'depends': audit['modules']['new']['depends'],
        'softdep': audit['modules']['new']['softdep'],
        'scmversion': audit['modules']['new']['scmversion'],
    },
    'dist_comparison': audit['comparison'],
    'gdsc_only_module_comparison': old_new_compare,
    'interpretation': {
        'purpose': 'locate the exact dwc3_msm_probe error path that returns -22 without dynamic debug',
        'runtime_reading': 'the last DWC3-PROBE-BREADCRUMB step before probe_error_exit identifies the failing stage; probe_error_exit ret is the exact propagated return value',
        'success_markers': ['probe_success_no_switch', 'probe_success'],
        'error_aggregator': 'probe_error_exit',
    },
    'remaining_risks': [
        'no device/runtime test performed in this task; log ordering and the actual -22 source remain to be observed only under separate explicit device authorization',
        'breadcrumb patch is diagnostic and uses error-level logging even for checkpoints so the messages survive restrictive log collection',
        'the patch intentionally does not change probe control flow, so it cannot fix -22 by itself',
    ],
}

out = TASK / 'evidence.json'
out.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({
    'evidence': str(out),
    'sha256': sha(out),
    'artifact_sha256': result['artifact']['sha256'],
    'abi_overall': result['abi_audit']['pass']['overall'],
    'coverage_pass': result['breadcrumb_coverage']['pass'],
    'reproducible': result['build']['reproducibility']['unchanged'],
}, indent=2, sort_keys=True))
