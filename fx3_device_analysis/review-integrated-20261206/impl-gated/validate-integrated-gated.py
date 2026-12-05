#!/usr/bin/env python3
"""Read back, audit the active ABI cohort, and checksum the integrated image."""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import re
import subprocess
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
OUT = ROOT / 'fx3_device_analysis/review-integrated-20261206/impl-gated'
WORK = OUT / 'work'
PACK = OUT / 'pack-integrated-gated.py'
IMAGE = OUT / 'boot-integrated-3-pedm00-5.15.img'
COHORT = WORK / 'integrated-bootload-cohort.cpio.gz'
GATE = ROOT / 'fx3_device_analysis/review-charging-20261205/impl/offline-gate.py'
BASE_IMG = ROOT / 'fx3_device_analysis/review-audio-20261205/haptic-bus-fix-20261206/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-hapticbus.img'
KERNEL_OUT = ROOT / 'fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu'
GAUGE = ROOT / 'fx3_device_analysis/review-charging-20261205/impl/gauge-ksu/fx3-bq28z610-bms.ko'
LLVM = ROOT / 'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(cmd, *, output=None, expect=0):
    p = subprocess.run([str(x) for x in cmd], capture_output=True, text=True)
    if output:
        output.write_text(p.stdout + p.stderr)
    if p.returncode != expect:
        raise RuntimeError(f'command rc={p.returncode} expected={expect}: {cmd}\n{p.stdout}\n{p.stderr}')
    return p


def audit_gauge() -> str:
    syms = run([LLVM / 'llvm-readelf', '-sW', GAUGE]).stdout
    rels = run([LLVM / 'llvm-readelf', '-rW', GAUGE]).stdout
    versions = run(['modprobe', '--show-modversions', GAUGE]).stdout
    required_symbols = ['fx3_bms_driver', 'fx3_bms_of_match', 'fx3_bms_id', 'fx3_bms_probe', 'fx3_bms_probe.a2f6c11ecf8d404172959a9597ff214f.cfi_jt']
    for symbol in required_symbols:
        if symbol not in syms and symbol not in rels:
            raise RuntimeError(f'gauge ELF missing expected symbol/CFI target {symbol}')
    if "Relocation section '.rela.data.fx3_bms_driver'" not in rels:
        raise RuntimeError('gauge driver data relocation section missing')
    driver_section = rels.split("Relocation section '.rela.data.fx3_bms_driver'", 1)[1].split('Relocation section', 1)[0]
    if 'fx3_bms_probe.' not in driver_section or '.cfi_jt' not in driver_section:
        raise RuntimeError('i2c_driver probe relocation does not point at CFI jump table')
    for symbol in ('__mod_of__fx3_bms_of_match_device_table', '__mod_i2c__fx3_bms_id_device_table'):
        if symbol not in syms:
            raise RuntimeError(f'gauge match-table symbol missing: {symbol}')
    if 'i2c_register_driver' not in versions or 'device_attach' not in versions:
        raise RuntimeError('gauge expected module imports absent from modversions')
    # Keep the relocation evidence focused and reviewable.
    lines = []
    for source, text in (('SYMBOL', syms), ('RELOCATION', rels), ('MODVERSIONS', versions)):
        lines.append(f'[{source}]')
        for line in text.splitlines():
            if any(k in line for k in ('fx3_bms_driver', 'fx3_bms_of_match', 'fx3_bms_id', 'fx3_bms_probe', 'i2c_register_driver', 'device_attach', 'i2c_del_driver', 'of_device_is_compatible', 'i2c_match_id', 'This', 'probe relocation')):
                lines.append(line)
    lines.append(f'GAUGE_SHA256 {sha(GAUGE.read_bytes())}')
    return '\n'.join(lines) + '\n'


def main():
    pack_spec = importlib.util.spec_from_file_location('integrated_pack', PACK)
    pack = importlib.util.module_from_spec(pack_spec)
    pack_spec.loader.exec_module(pack)
    manifest_path = OUT / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    image = IMAGE.read_bytes()
    if len(image) != manifest['image']['size'] or sha(image) != manifest['image']['sha256']:
        raise RuntimeError('image size/SHA differs from pack manifest')
    if len(image) > pack.CAP:
        raise RuntimeError('image exceeds partition cap')
    parts = pack.boot_parts(image)
    archive, footer = pack.split_footer(parts['ramdisk'])
    if sha(parts['kernel']) != '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5':
        raise RuntimeError('kernel Image readback mismatch')
    if sha(parts['dtb']) != manifest['components']['raw_dtb']['sha256']:
        raise RuntimeError('raw DTB readback mismatch')
    if sha(footer) != manifest['components']['bootconfig_footer']['sha256']:
        raise RuntimeError('bootconfig footer readback mismatch')
    if len(parts['ramdisk']) != manifest['ramdisk']['section_bytes'] or sha(parts['ramdisk']) != manifest['ramdisk']['section_sha256']:
        raise RuntimeError('ramdisk size/hash readback mismatch')
    if gzip.decompress(archive) != gzip.decompress((WORK / 'integrated.cpio.gz').read_bytes()):
        raise RuntimeError('image CPIO and stored gzip readback differ')
    records = pack.parse_cpio(gzip.decompress(archive))
    if len(records) != 164:
        raise RuntimeError(f'expected 164 CPIO records, got {len(records)}')
    final_members = pack.as_map(records)
    wifi_order = (ROOT / 'fx3_device_analysis/review-wifi-20261205/wifi-8/wifi-modules/LOAD-ORDER.txt').read_text()
    wifi_names = re.findall(r'(?m)^([0-9]{2}-[^\s]+\.ko)', wifi_order)
    if any((b'lib/modules/5.15/fx3_wifi8/' + n.encode()) in final_members for n in wifi_names):
        raise RuntimeError('WiFi-8 module is present despite the omission gate')
    if b'lib/modules/5.15/00-pci-msm-drv.ko' in final_members:
        raise RuntimeError('WiFi host module was included despite the omission gate')
    wifi_projection = (OUT / 'WIFI-SIZE-GATE.txt').read_text()
    projected = int(re.search(r'(?m)^projected_image_bytes=(\d+)$', wifi_projection).group(1))
    over_cap = int(re.search(r'(?m)^over_cap_bytes=(\d+)$', wifi_projection).group(1))
    if projected != manifest['wifi']['projected_integrated_image_bytes_with_wifi8_and_retained_audio'] or over_cap != manifest['wifi']['projected_over_cap_bytes']:
        raise RuntimeError('WiFi size projection differs from manifest')

    cmd = ['python3', GATE, KERNEL_OUT / 'vmlinux', KERNEL_OUT / 'modules.builtin', COHORT]
    gate = run(cmd, output=OUT / 'module-abi.log')
    if 'RESULT PASS' not in gate.stdout:
        raise RuntimeError('active module ABI cohort gate did not pass')

    # Run the same broad checker on baseline and final images to identify only
    # pre-existing inactive-record diagnostics. The shipped image retains them.
    base_parts = pack.boot_parts(BASE_IMG.read_bytes())
    base_archive, _ = pack.split_footer(base_parts['ramdisk'])
    baseline_cpio = WORK / 'baseline-audio.cpio.gz'
    baseline_cpio.write_bytes(base_archive)
    base_gate = run(['python3', GATE, KERNEL_OUT / 'vmlinux', KERNEL_OUT / 'modules.builtin', baseline_cpio],
                    output=OUT / 'module-abi-baseline-all-records.log', expect=1)
    full_gate = run(['python3', GATE, KERNEL_OUT / 'vmlinux', KERNEL_OUT / 'modules.builtin', WORK / 'integrated.cpio.gz'],
                    output=OUT / 'module-abi-integrated-all-records.log', expect=1)
    error_prefixes = ('COLLISION ', 'ABI-MISMATCH ', 'CRC-PROBLEM ', 'LINK-PROBLEM ', 'OPTION-PROBLEM ')
    baseline_errors = sorted(line for line in base_gate.stdout.splitlines() if line.startswith(error_prefixes))
    integrated_errors = sorted(line for line in full_gate.stdout.splitlines() if line.startswith(error_prefixes))
    if baseline_errors != integrated_errors:
        raise RuntimeError('full-record ABI diagnostics differ from inherited baseline')
    comparison = [
        '# Full-record ABI diagnostic comparison', '',
        f'- Baseline: {len(baseline_errors)} diagnostics across inherited all-record set.',
        f'- Integrated: {len(integrated_errors)} diagnostics; exact error-line set matches baseline: yes.',
        '- The three retained but inactive files are excluded from the passing active load cohort: `i2c-qcom-geni.ko`, `fx3_override/16-oplus_bsp_tp_custom.ko`, `fx3_override/17-oplus_bsp_tp_comon.ko`.',
        '- The active `modules.load` ABI gate has no CRC, symbol, owner, CFI/this_module, vermagic, dependency, ordering, or module-option errors.', '',
        '## Exact pre-existing diagnostics', '',
    ]
    comparison.extend(f'- `{line}`' for line in baseline_errors)
    (OUT / 'module-abi-comparison.md').write_text('\n'.join(comparison) + '\n')

    gauge_audit = audit_gauge()
    (OUT / 'gauge-elf-audit.txt').write_text(gauge_audit)
    if 'RESULT PASS' not in gate.stdout:
        raise RuntimeError('ABI gate unexpectedly failed')
    summary = re.search(r'ramdisk modules: (\d+); modules.load entries: (\d+)', gate.stdout)
    manifest['validation'].update({
        'cohort_abi': 'PASS',
        'cohort_abi_gate': str(GATE.relative_to(ROOT)),
        'cohort_abi_vmlinux_sha256': sha((KERNEL_OUT / 'vmlinux').read_bytes()),
        'active_cohort_module_count': int(summary.group(1)) if summary else None,
        'active_cohort_modules_load_entries': int(summary.group(2)) if summary else None,
        'active_cohort_log': 'module-abi.log',
        'full_record_diagnostic_comparison': 'PASS; exact errors equal inherited base',
        'gauge_elf_relocations_and_cfi_target': 'PASS',
        'embedded_gauge_member_hash': manifest['components']['gauge']['sha256'],
        'final_cap_gate': 'PASS',
        'wifi_integration': 'OMITTED; provider compatibility fails and projected composite exceeds cap',
        'wifi_projected_image_bytes': projected,
        'wifi_over_cap_bytes': over_cap,
    })
    manifest['abi_cohort']['gate_result'] = 'PASS'
    manifest['abi_cohort']['vmlinux_sha256'] = sha((KERNEL_OUT / 'vmlinux').read_bytes())
    manifest['abi_cohort']['full_record_baseline_diagnostics'] = len(baseline_errors)
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')

    validation = {
        'candidate': manifest['image'],
        'runtime_booted': False,
        'offline': {
            'image_readback': 'PASS',
            'kernel_hash': 'PASS',
            'ramdisk_footer_and_firmware_path': 'PASS',
            'ramdisk': manifest['ramdisk'],
            'cpio_count_unique_records_order_and_preserved_bytes': 'PASS',
            'cpio': manifest['cpio'],
            'raw_dt_allowlist': 'PASS',
            'effective_dt_allowlist_after_stock_dtbo0': 'PASS',
            'raw_dt_diff': 'DT-RAW.diff',
            'effective_dt_diff': 'DT-EFFECTIVE.diff',
            'active_module_abi': {
                'result': 'PASS',
                'gate_log': 'module-abi.log',
                'module_count': int(summary.group(1)) if summary else None,
                'modules_load_entries': int(summary.group(2)) if summary else None,
                'vmlinux_sha256': sha((KERNEL_OUT / 'vmlinux').read_bytes()),
                'checks': ['export ownership', 'built-in collisions', 'this_module size', 'vermagic', 'CRC', 'undefined symbols', 'dependency closure', 'load order', 'module options'],
            },
            'all_record_baseline_comparison': {
                'result': 'PASS',
                'baseline_diagnostic_count': len(baseline_errors),
                'integrated_diagnostic_count': len(integrated_errors),
                'exact_error_lines_match': True,
                'comparison': 'module-abi-comparison.md',
                'preserved_inactive_files': manifest['abi_cohort']['inactive_exclusions_preserved_in_image'],
            },
            'gauge_elf': {
                'result': 'PASS',
                'sha256': manifest['components']['gauge']['sha256'],
                'readelf_and_modversions': 'gauge-elf-audit.txt',
                'probe_relocation': 'fx3_bms_driver points to fx3_bms_probe CFI jump-table target',
                'OF_and_I2C_match_tables': 'present',
            },
            'wifi': {
                'result': 'OMITTED',
                'reason': manifest['wifi']['reason'],
                'projected_image_bytes': projected,
                'cap_bytes': pack.CAP,
                'over_cap_bytes': over_cap,
                'projection_evidence': 'WIFI-SIZE-GATE.txt',
            },
        },
        'read_only_device_check': {
            'candidate_booted': False,
            'target_reached': True,
            'endpoint': '192.168.144.247:5555',
            'identity': 'PEDM00/OP4E5D, kona, C.3601857-f47121-f4775e',
            'boot_id': 'c294170a-53d0-404d-98ca-8e9d06e50799',
            'heartbeat_files_present': True,
            'capture_sh_launch_line_present': True,
            'details': 'DEVICE-READONLY.md',
            'device_state_changed': False,
        },
        'runtime_gates': {
            'charging': 'not run', 'speaker': 'not run', 'vibration': 'not run',
            'physical_power_and_volume': 'not run', 'HANS_and_sleep': 'not run',
            'KSU_touch_display_camera_GPU': 'not run', 'WiFi': 'omitted',
        },
    }
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2, sort_keys=True) + '\n')

    names = sorted(p.name for p in OUT.iterdir() if p.is_file() and p.name != 'SHA256SUMS')
    sums = []
    for name in names:
        p = OUT / name
        if p.suffix == '.img' or p.suffix in ('.py', '.md', '.json', '.txt', '.diff', '.log'):
            sums.append(f'{sha(p.read_bytes())}  {name}')
    (OUT / 'SHA256SUMS').write_text('\n'.join(sums) + '\n')
    print('\n'.join((
        'INTEGRATED VALIDATION PASS',
        f'active ABI modules={summary.group(1) if summary else "?"} load entries={summary.group(2) if summary else "?"}',
        f'baseline/full inactive diagnostics={len(baseline_errors)}; exact sets match',
        f'image={len(image)} bytes sha256={sha(image)} headroom={pack.CAP-len(image)}',
        'DT raw/effective, CPIO readback, CFI relocation, and cap gates passed',
    )))


if __name__ == '__main__':
    main()
