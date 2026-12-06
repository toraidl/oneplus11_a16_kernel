#!/usr/bin/env python3
"""Read back boot-integrated-12-wifi.img and run all offline gates."""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import re
import subprocess
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
F = ROOT / 'fx3_device_analysis'
OUT = F / 'review-integrated-20261206/impl-wifi12'
WORK = OUT / 'work'

BASE_IMG = F / 'review-integrated-20261206/impl-probefix3/gaugeonly/boot-integrated-11-gaugeonly.img'
IMAGE = OUT / 'boot-integrated-12-wifi.img'
COHORT = WORK / 'integrated-bootload-cohort.cpio.gz'
GATE = F / 'review-charging-20261205/impl/offline-gate.py'
KERNEL_OUT = F / 'review-ksu-20261205/build-v3.2.2/out-ksu'
DTC = KERNEL_OUT / 'scripts/dtc/dtc'
FDTOVERLAY = KERNEL_OUT / 'scripts/dtc/fdtoverlay'
STOCK_DTBO = F / 'dtbo/dtbo.0'
WIFI_DTBO = F / 'review-wifi-20261205/wifi-8b/dt/wifi8-integrated.dtbo'
PACK_HELPER = F / 'review-integrated-20261206/impl-probefix3/pack-integrated-probefix3.py'
PACK_WIFI12 = OUT / 'pack-wifi12.py'

CAP = 100_663_296
MOD = b'lib/modules/5.15/'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def need(ok: bool, msg: str) -> None:
    if not ok:
        raise RuntimeError(msg)


def run(cmd, *, output: Path | None = None, expect: int = 0):
    p = subprocess.run([str(x) for x in cmd], capture_output=True, text=True)
    if output is not None:
        output.write_text(p.stdout + p.stderr)
    if p.returncode != expect:
        raise RuntimeError(f'command rc={p.returncode} expected={expect}: {cmd}\n{p.stdout}\n{p.stderr}')
    return p


def load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> None:
    helper = load_mod('pack_helper', PACK_HELPER)
    pw = load_mod('pack_wifi12', PACK_WIFI12)

    base_raw = BASE_IMG.read_bytes()
    cand_raw = IMAGE.read_bytes()
    need(len(cand_raw) <= CAP, f'size gate failed: {len(cand_raw)} > {CAP}')

    base = helper.boot_parts(base_raw)
    cand = helper.boot_parts(cand_raw)

    # Kernel & boot header
    need(cand['kernel'] == base['kernel'], 'kernel Image bytes differ from 11-gaugeonly')
    need(sha(cand['kernel']).startswith('6f1c834c'), f'unexpected kernel SHA: {sha(cand["kernel"])}')
    need(base_raw[:16] == cand_raw[:16] and base_raw[20:1648] == cand_raw[20:1648] and base_raw[1652:4096] == cand_raw[1652:4096],
         'unexpected boot header change')

    # Ramdisk / bootconfig / CPIO
    base_arch, base_footer = helper.split_footer(base['ramdisk'])
    cand_arch, cand_footer = helper.split_footer(cand['ramdisk'])
    need(cand_footer == base_footer, 'bootconfig footer differs from 11-gaugeonly')

    base_entries = helper.parse_cpio(gzip.decompress(base_arch))
    cand_entries = helper.parse_cpio(gzip.decompress(cand_arch))
    need(len(cand_entries) == len(base_entries) == 164, f'CPIO record count mismatch: {len(cand_entries)}')
    need([e[0] for e in cand_entries] == [e[0] for e in base_entries], 'CPIO member order changed')

    base_map = helper.as_map(base_entries)
    cand_map = helper.as_map(cand_entries)
    added = sorted(cand_map.keys() - base_map.keys())
    removed = sorted(base_map.keys() - cand_map.keys())
    changed = sorted(n for n in base_map.keys() & cand_map.keys() if base_map[n][2] != cand_map[n][2])
    need(not added and not removed and changed == [b'fx3-persist.sh'],
         f'CPIO delta mismatch: added={added}, removed={removed}, changed={changed}')
    need(cand_map[MOD + b'msm_kgsl.ko'][1] == base_map[MOD + b'msm_kgsl.ko'][1], 'msm_kgsl.ko differs')
    need(cand_map[MOD + b'fx3-bq28z610-bms.ko'][1] == base_map[MOD + b'fx3-bq28z610-bms.ko'][1], 'gauge ko differs')

    # Readback DTB + dtc roundtrip + raw/effective DT diff
    rb_dtb = WORK / 'readback-raw.dtb'
    rb_dtb.write_bytes(cand['dtb'])
    rb_dts = WORK / 'readback-raw.dts'
    run([DTC, '-s', '-I', 'dtb', '-O', 'dts', '-o', rb_dts, rb_dtb])
    base_dts = WORK / 'base-11-raw.dts'
    raw_diffs = pw.tree_diffs(pw.parse_dts(base_dts.read_text()), pw.parse_dts(rb_dts.read_text()))
    expected_dt = {
        ('/soc/qcom,pcie@1c00000', 'clocks', 'changed'),
        ('/soc/qcom,pcie@1c10000', 'clocks', 'changed'),
        ('/soc/qcom,cnss-qca6390@b0000000', 'qcom,wlan', 'added'),
    }
    actual_raw = {(n, prop, 'added' if o is None else ('removed' if nw is None else 'changed')) for n, prop, o, nw in raw_diffs}
    need(actual_raw == expected_dt, f'readback raw DT mismatch: {actual_raw ^ expected_dt}')

    rb_eff = WORK / 'readback-effective.dtb'
    run([FDTOVERLAY, '-i', rb_dtb, '-o', rb_eff, STOCK_DTBO])
    rb_eff_dts = WORK / 'readback-effective.dts'
    run([DTC, '-s', '-I', 'dtb', '-O', 'dts', '-o', rb_eff_dts, rb_eff])
    base_eff_dts = WORK / 'base-11-effective.dts'
    eff_diffs = pw.tree_diffs(pw.parse_dts(base_eff_dts.read_text()), pw.parse_dts(rb_eff_dts.read_text()))
    actual_eff = {(n, prop, 'added' if o is None else ('removed' if nw is None else 'changed')) for n, prop, o, nw in eff_diffs}
    need(actual_eff == expected_dt, f'readback effective DT mismatch: {actual_eff ^ expected_dt}')

    # fx3-persist.sh syntax & strings assertions (from packed image readback)
    persist_bytes = cand_map[b'fx3-persist.sh'][1]
    persist_rb = WORK / 'readback-fx3-persist.sh'
    persist_rb.write_bytes(persist_bytes)
    run(['sh', '-n', persist_rb])
    persist_text = persist_bytes.decode()
    required_strings = [
        '/data/local/tmp/fx3mods',
        'stage=dwc3_pm_off',
        'a600000.ssusb',
        'a600000.dwc3',
        '/sys/class/power_supply/usb/online',
        '/sys/class/power_supply/battery/capacity',
        'module load begin',
        'module load end',
        'insmod "$src"',
        'sync',
    ]
    for s in required_strings:
        need(s in persist_text, f'missing required string in fx3-persist.sh: {s}')
    need('skip WiFi module' not in persist_text, 'forbidden "skip WiFi module" still in fx3-persist.sh')

    # Active module ABI gate (129/129)
    gate = run(['python3', GATE, KERNEL_OUT / 'vmlinux', KERNEL_OUT / 'modules.builtin', COHORT],
               output=OUT / 'module-abi.log')
    need('RESULT PASS' in gate.stdout, 'active module ABI gate failed')
    summary = re.search(r'ramdisk modules: (\d+); modules.load entries: (\d+)', gate.stdout)
    mod_count = int(summary.group(1)) if summary else None
    load_count = int(summary.group(2)) if summary else None
    need(mod_count == 129 and load_count == 129, f'expected 129/129 active modules, got {mod_count}/{load_count}')

    # Full-record baseline comparison vs 11-gaugeonly
    base_cpio_gz = WORK / 'base-11.cpio.gz'
    base_cpio_gz.write_bytes(base_arch)
    cand_cpio_gz = WORK / 'readback-cand.cpio.gz'
    cand_cpio_gz.write_bytes(cand_arch)
    base_full = run(['python3', GATE, KERNEL_OUT / 'vmlinux', KERNEL_OUT / 'modules.builtin', base_cpio_gz],
                    output=OUT / 'module-abi-baseline-all-records.log', expect=1)
    cand_full = run(['python3', GATE, KERNEL_OUT / 'vmlinux', KERNEL_OUT / 'modules.builtin', cand_cpio_gz],
                    output=OUT / 'module-abi-integrated-all-records.log', expect=1)
    err_pfx = ('COLLISION ', 'ABI-MISMATCH ', 'CRC-PROBLEM ', 'LINK-PROBLEM ', 'OPTION-PROBLEM ')
    base_errs = sorted(l for l in base_full.stdout.splitlines() if l.startswith(err_pfx))
    cand_errs = sorted(l for l in cand_full.stdout.splitlines() if l.startswith(err_pfx))
    need(base_errs == cand_errs, 'all-record ABI diagnostics differ from 11-gaugeonly')

    validation = {
        'baseline': {
            'path': str(BASE_IMG.relative_to(ROOT)),
            'sha256': sha(base_raw),
            'size': len(base_raw),
        },
        'candidate': {
            'path': str(IMAGE.relative_to(ROOT)),
            'sha256': sha(cand_raw),
            'size': len(cand_raw),
            'cap_bytes': CAP,
            'headroom_bytes': CAP - len(cand_raw),
        },
        'offline': {
            'size_gate': {'result': 'PASS', 'size_bytes': len(cand_raw), 'cap_bytes': CAP, 'headroom_bytes': CAP - len(cand_raw)},
            'kernel_hash': {'result': 'PASS', 'sha256': sha(cand['kernel']), 'identical_to_baseline': True},
            'bootconfig_footer': {'result': 'PASS', 'sha256': sha(cand_footer), 'bytes': len(cand_footer), 'identical_to_baseline': True},
            'cpio': {
                'result': 'PASS',
                'record_count_including_trailer': len(cand_entries),
                'added': [],
                'removed': [],
                'replaced': ['fx3-persist.sh'],
                'msm_kgsl_sha256': sha(cand_map[MOD + b'msm_kgsl.ko'][1]),
                'gauge_sha256': sha(cand_map[MOD + b'fx3-bq28z610-bms.ko'][1]),
            },
            'dtb': {
                'result': 'PASS',
                'raw_sha256': sha(cand['dtb']),
                'effective_sha256': sha(rb_eff.read_bytes()),
                'wifi8_dtbo_sha256': sha(WIFI_DTBO.read_bytes()),
                'raw_delta': [{'node': n, 'property': p, 'before': o, 'after': nw} for n, p, o, nw in raw_diffs],
                'effective_delta': [{'node': n, 'property': p, 'before': o, 'after': nw} for n, p, o, nw in eff_diffs],
                'dtc_decompile_readback': 'PASS',
            },
            'fx3_persist': {
                'result': 'PASS',
                'sha256': sha(persist_bytes),
                'size_bytes': len(persist_bytes),
                'sh_n_syntax': 'PASS',
                'required_strings_present': required_strings,
                'forbidden_strings_absent': ['skip WiFi module'],
            },
            'active_module_abi': {
                'result': 'PASS',
                'module_count': mod_count,
                'modules_load_entries': load_count,
                'gate_log': 'module-abi.log',
                'all_record_baseline_diagnostics': len(base_errs),
                'all_record_candidate_diagnostics_match_baseline': True,
            },
        },
        'runtime_booted': False,
        'device_operations_performed': False,
    }
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2, sort_keys=True) + '\n')

    print('VALIDATION PASS')
    print(f'image={IMAGE.name} size={len(cand_raw)} sha256={sha(cand_raw)} headroom={CAP - len(cand_raw)}')
    print(f'cpio_records={len(cand_entries)} diff={changed}')
    print(f'kernel_sha={sha(cand["kernel"])}')
    print(f'raw_dtb_sha={sha(cand["dtb"])} eff_dtb_sha={sha(rb_eff.read_bytes())}')
    print(f'active_abi={mod_count}/{load_count} baseline_diag={len(base_errs)}')


if __name__ == '__main__':
    main()
