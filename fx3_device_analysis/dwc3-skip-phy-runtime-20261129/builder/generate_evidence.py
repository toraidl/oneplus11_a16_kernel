#!/usr/bin/env python3
"""Generate machine-readable evidence for the skip_phy_runtime controlled rebuild."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import subprocess

TASK = Path('/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129')
B = Path('/home/bruce/kernel_build/fx3_device_analysis')
K = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform')
V = K / 'msm-kernel'
BASE = B / 'usb-phy-core-private-build-20261129/builds/src-baseline'
FROZEN = B / 'usb-phy-core-private-build-20261129/frozen/critical-artifacts'
PEER = B / 'iommu-cma-provider-stage-a-r1-20261129/source/kernel/peer-Module.symvers'
DIST = B / 'msm-dwc3-consumer-stage-d0-20261129/dist-modules/dwc3-msm.ko'
PATCH = TASK / 'patch/dwc3-msm-skip-phy-runtime.patch'
PATCHED = TASK / 'modules/dwc3-msm-core.c'
MODULE = TASK / 'out/dwc3-msm.ko'
AUDIT = TASK / 'evidence/audit-module-abi.json'
PATCHGEN = TASK / 'evidence/patch-generation.json'
BUILD_SCRIPT = TASK / 'build-modules.sh'
MAKE_PATCH = TASK / 'builder/make_patch.py'
AUDIT_SCRIPT = TASK / 'builder/audit_module.py'


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def entry(p: Path):
    return {'path': str(p), 'sha256': sha(p), 'size': p.stat().st_size}


def count_needle(path: Path, needle: str) -> int:
    return sum(1 for line in path.read_text(errors='replace').splitlines() if needle in line)


def compiler_version() -> str:
    clang = K / 'prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang'
    try:
        out = subprocess.run([str(clang), '--version'], capture_output=True, text=True, check=True).stdout
        return out.splitlines()[0]
    except Exception as exc:  # evidence should still be generated if the host tool query fails
        return f'unavailable: {exc}'


patchgen = json.loads(PATCHGEN.read_text())
audit = json.loads(AUDIT.read_text())
new = audit['modules']['new']
dist = audit['modules']['dist']
source_lines = PATCHED.read_text().splitlines()

set_suspend_rows = []
for i, line in enumerate(source_lines, start=1):
    if 'usb_phy_set_suspend(' not in line:
        continue
    window = '\n'.join(source_lines[max(0, i - 5):i])
    gated = 'skip_phy_runtime' in window
    if i < 4500:
        area = 'dwc3_msm_suspend/resume or ext-event gadget cleanup'
    elif i > 6280:
        area = 'host-mode SS PHY power helper'
    else:
        area = 'other'
    set_suspend_rows.append({
        'line': i,
        'statement': line.strip(),
        'skip_phy_runtime_gated': gated,
        'area': area,
    })

static_checks = {
    'skip_phy_runtime_param_declaration': 'module_param(skip_phy_runtime, bool, 0444);' in PATCHED.read_text(),
    'structured_active_log_present': 'DWC3-SKIP-PHY-RUNTIME active=1' in PATCHED.read_text(),
    'usb_phy_set_suspend_total': len(set_suspend_rows),
    'usb_phy_set_suspend_rows': set_suspend_rows,
    'runtime_pullup_relevant_gated_count': sum(1 for r in set_suspend_rows if r['skip_phy_runtime_gated']),
    'host_helper_ungated_count': sum(1 for r in set_suspend_rows if not r['skip_phy_runtime_gated']),
    'core_init_preserves_hs_phy_init': 'ret = usb_phy_init(mdwc->hs_phy);' in PATCHED.read_text(),
    'core_init_preserves_ss_phy_init': 'ret = usb_phy_init(mdwc->ss_phy);' in PATCHED.read_text(),
    'core_init_preserves_of_platform_populate': 'ret = of_platform_populate(node, NULL, NULL, mdwc->dev);' in PATCHED.read_text(),
    'core_init_has_no_skip_phy_runtime_gate': 'skip_phy_runtime' not in PATCHED.read_text().split('static int dwc3_msm_core_init', 1)[1].split('static int dwc3_msm_parse_core_params', 1)[0],
    'patched_source_sha256_matches_patch_generator': sha(PATCHED) == patchgen['patched_sha256'],
}
static_checks['expected_five_gadget_runtime_calls_gated'] = static_checks['runtime_pullup_relevant_gated_count'] == 5
static_checks['expected_two_host_helper_calls_ungated'] = static_checks['host_helper_ungated_count'] == 2
static_checks['overall'] = all(
    v for k, v in static_checks.items()
    if isinstance(v, bool)
)
(STATIC_OUT := TASK / 'evidence/static-gates.json').write_text(
    json.dumps(static_checks, indent=2, sort_keys=True) + '\n')

support = []
for rel, vendor in [
    ('debug_ipc.c', V / 'drivers/usb/dwc3/debug_ipc.c'),
    ('dwc3-msm-ops.c', V / 'drivers/usb/dwc3/dwc3-msm-ops.c'),
    ('debug-ipc.h', V / 'drivers/usb/dwc3/debug-ipc.h'),
    ('include/linux/usb/dwc3-msm.h', V / 'include/linux/usb/dwc3-msm.h'),
    ('include/linux/usb/redriver.h', V / 'include/linux/usb/redriver.h'),
    ('include/linux/soc/qcom/wcd939x-i2c.h', V / 'include/linux/soc/qcom/wcd939x-i2c.h'),
    ('include/linux/clk/qcom.h', V / 'include/linux/clk/qcom.h'),
    ('include/linux/ipc_logging.h', V / 'include/linux/ipc_logging.h'),
]:
    if rel.startswith('include/'):
        copy = TASK / 'modules/vendor-include' / rel.removeprefix('include/')
    else:
        copy = TASK / 'modules' / rel
    support.append({
        'file': rel,
        'module_copy_sha256': sha(copy),
        'vendor_sha256': sha(vendor),
        'same_as_vendor': sha(copy) == sha(vendor),
    })

kbuild_log = TASK / 'logs/kbuild.log'
peer_rows = sum(1 for line in (TASK / 'modules/dwc3-peer.symvers').read_text().splitlines() if line.startswith('0x'))

evidence = {
    'schema': 'dwc3-skip-phy-runtime-evidence-v1',
    'generated_utc': datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z'),
    'device_operations_performed': False,
    'adb_fastboot_su_dev_operations': 'none; host-only source copy, patch generation, controlled kernel module build and ELF/modversion audit',
    'write_scope': str(TASK) + ' only',
    'inputs': {
        'canonical_dwc3_msm_core': entry(V / 'drivers/usb/dwc3/dwc3-msm-core.c'),
        'base_gdsc_patch': entry(B / 'dwc3-gdsc-only-patch-20261129/patch/dwc3-msm-gdsc-only.patch'),
        'controlled_source_tree': str(BASE),
        'controlled_module_symvers': entry(BASE / 'Module.symvers'),
        'controlled_config': entry(BASE / '.config'),
        'frozen_vmlinux': entry(FROZEN / 'vmlinux'),
        'frozen_utsrelease': (FROZEN / 'include_generated_utsrelease.h').read_text().strip(),
        'peer_module_symvers': entry(PEER),
        'dist_dwc3_msm': entry(DIST),
    },
    'patch': {
        'path': str(PATCH),
        'sha256': sha(PATCH),
        'size': PATCH.stat().st_size,
        'original_sha256': patchgen['original_sha256'],
        'patched_sha256': patchgen['patched_sha256'],
        'patched_size': patchgen['patched_size'],
        'base': 'reviewed dwc3-msm-gdsc-only.patch plus independent skip_phy_runtime gates',
        'base_gdsc_patch_sha256': patchgen['base_gdsc_patch_sha256'],
        'skip_delta_replacement_count': patchgen['replacement_count'],
        'combined_logical_anchor_count': patchgen['combined_logical_anchor_count'],
        'parameters': [
            'gdsc_only bool default false mode 0444',
            'skip_phy_runtime bool default false mode 0444',
        ],
        'structured_log': 'DWC3-SKIP-PHY-RUNTIME active=1',
        'semantics': patchgen['skip_phy_runtime_semantics'],
        'static_check_report': str(STATIC_OUT),
        'static_checks_pass': static_checks['overall'],
    },
    'build': {
        'script': entry(BUILD_SCRIPT),
        'make_patch_script': entry(MAKE_PATCH),
        'audit_script': entry(AUDIT_SCRIPT),
        'command': f'bash {BUILD_SCRIPT}',
        'audit_command': f'python3 {AUDIT_SCRIPT}',
        'make': 'make -C kernel M=modules ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- KBUILD_EXTRA_SYMBOLS=modules/dwc3-peer.symvers -j6 V=1 modules',
        'kernel_copy': str(TASK / 'kernel'),
        'module_copy': str(TASK / 'modules'),
        'kernel_copy_marker': str(TASK / 'kernel/.skip-phy-runtime-copy-complete'),
        'compiler': compiler_version(),
        'compile_warnings': count_needle(kbuild_log, 'warning:'),
        'compile_errors_final': count_needle(kbuild_log, 'error:'),
        'peer_symvers_rows': peer_rows,
        'reprocheck': (TASK / 'logs/reprocheck.log').read_text().strip().replace('\n', '; ') if (TASK / 'logs/reprocheck.log').exists() else 'not run',
        'explicit_compatibility_defines': [
            'CONFIG_USB_DWC3_MSM_MODULE=1',
            'CONFIG_USB_REDRIVER_MODULE=1',
            'CONFIG_IPC_LOGGING_MODULE=1',
            'OPLUS_FEATURE_CHG_BASIC',
        ],
        'support_files': support,
    },
    'artifact': {
        'path': str(MODULE),
        'sha256': sha(MODULE),
        'size': MODULE.stat().st_size,
    },
    'abi_audit': {
        'report': str(AUDIT),
        'report_sha256': sha(AUDIT),
        'imports': new['imports'],
        'kernel_imports': new['kernel_imports'],
        'peer_imports': new['peer_imports'],
        'crc_mismatches': len(new['crc_mismatches']),
        'untracked_imports': len(new['untracked_imports']),
        'module_layout_crc': new['module_layout_crc'],
        'vermagic': new['vermagic'],
        'depends': new['depends'],
        'softdep': new['softdep'],
        'scmversion': new['scmversion'],
        'parameters': new['parameters'],
        'pass': audit['pass'],
    },
    'dist_comparison': {
        'dist_sha256': dist['sha256'],
        'new_sha256': new['sha256'],
        'same_binary': audit['comparison']['same_sha256'],
        'dist_imports': audit['comparison']['dist_imports'],
        'new_imports': audit['comparison']['new_imports'],
        'common_imports': audit['comparison']['common_imports'],
        'only_in_new': audit['comparison']['only_in_new'],
        'only_in_dist': audit['comparison']['only_in_dist'],
        'crc_changed_common': audit['comparison']['crc_changed_common'],
        'dist_vermagic': dist['vermagic'],
        'new_vermagic': new['vermagic'],
        'vermagic_changed': audit['comparison']['vermagic_changed'],
        'depends_same': audit['comparison']['depends_same'],
        'softdep_same': audit['comparison']['softdep_same'],
        'dist_scmversion': dist['scmversion'],
        'new_scmversion': new['scmversion'],
    },
    'remaining_risks': [
        'no device/runtime test performed; pullup enumeration, PHY state and hang behavior remain unverified on hardware',
        'skip_phy_runtime gates direct usb_phy_set_suspend calls in the gadget runtime suspend/resume and EUD cleanup paths, but controller GDSC, clocks, core MMIO, power-collapse recovery and gadget soft-connect remain active',
        'host-mode dwc3_msm_host_ss_powerup/powerdown direct SS PHY calls are intentionally outside this gadget-pullup experiment and remain ungated',
        'binary differs from dist by design and controlled vermagic/scmversion metadata differs from dist; neither is an import CRC mismatch',
    ],
}

out = TASK / 'evidence.json'
out.write_text(json.dumps(evidence, indent=2, sort_keys=True) + '\n')
print(json.dumps({
    'evidence': str(out),
    'evidence_sha256': sha(out),
    'static_checks_pass': static_checks['overall'],
    'abi_overall': audit['pass']['overall'],
    'module_sha256': evidence['artifact']['sha256'],
}, indent=2, sort_keys=True))
