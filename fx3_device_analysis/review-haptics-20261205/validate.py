#!/usr/bin/env python3
"""Offline validation for the qti-haptics external module; no device access."""
import hashlib, json, re, subprocess
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
REVIEW = ROOT / 'fx3_device_analysis/review-haptics-20261205'
KSRC = ROOT / '.kernel-sources/e5-src'
MOD = REVIEW / 'src/qti-haptics.ko'
SRC = REVIEW / 'src/qti-haptics.c'
STOCK = Path('/home/bruce/android_kernel_oneplus_sm8250/drivers/input/misc/qti-haptics.c')
LLVM = ROOT / 'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin'
EFFECTIVE_DTS = ROOT / 'fx3_device_analysis/review-r47msg-display-stagec1-20261202/dt/effective-e5d.dts'
LIVE_DT_NODE = ROOT / 'fx3_device_analysis/live-dt/soc/qcom,spmi@c440000/qcom,pm8150b@3/qcom,haptics@c000'
BASE_LOAD = REVIEW / 'evidence/base-ramdisk-modules.load'
BASE_DEP = REVIEW / 'evidence/base-ramdisk-modules.dep'
OUT = REVIEW / 'validation/validation.json'
EXPECTED_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'

def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1048576), b''):
            h.update(chunk)
    return h.hexdigest()

def run(cmd):
    p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        raise RuntimeError(f'{cmd}: {p.stderr or p.stdout}')
    return p.stdout

def modinfo(path):
    d, aliases = {}, []
    for line in run(['modinfo', str(path)]).splitlines():
        if ':' not in line: continue
        k, v = [x.strip() for x in line.split(':', 1)]
        if k == 'alias': aliases.append(v)
        else: d[k] = v
    d['aliases'] = aliases
    return d

def versions(path):
    rows = []
    for line in run(['modprobe', '--dump-modversions', str(path)]).splitlines():
        a = line.split()
        if len(a) >= 2: rows.append({'crc': a[0].lower(), 'symbol': a[1]})
    return rows

def symvers(path, provider_override=None):
    out = {}
    if not path.exists(): return out
    for line in path.read_text().splitlines():
        a = line.split('\t')
        if len(a) >= 4:
            provider = provider_override or a[2]
            out[a[1]] = {'crc': a[0].lower(), 'provider': provider, 'export': a[3]}
    return out

def undef(path):
    names = []
    for line in run([str(LLVM / 'llvm-nm'), '--undefined-only', str(path)]).splitlines():
        a = line.split()
        if a: names.append(a[-1])
    return sorted(set(names))

def block(text, token):
    st = text.find(token)
    if st < 0: return ''
    br = text.find('{', st)
    depth = 0
    for i in range(br, len(text)):
        if text[i] == '{': depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0: return text[st:i+1]
    return ''

def prop(node, name):
    p = node / name
    return p.read_bytes() if p.exists() else None

def cstr(b): return b.split(b'\0')[0].decode('ascii', 'replace') if b else None
def u32s(b): return [int.from_bytes(b[i:i+4], 'big') for i in range(0, len(b) - len(b) % 4, 4)] if b else []
def cfg(txt, name):
    m = re.search(rf'^{name}=(y|m)\s*$', txt, re.M)
    if m: return m.group(1)
    return 'n' if re.search(rf'^# {name} is not set\s*$', txt, re.M) else 'absent'

def check_module(path, providers):
    mi = modinfo(path)
    vv = versions(path)
    un = undef(path)
    res, missing, mismatch = [], [], []
    for row in vv:
        got = providers.get(row['symbol'])
        if not got: missing.append(row['symbol'])
        elif got['crc'] != row['crc']:
            mismatch.append({'symbol': row['symbol'], 'module_crc': row['crc'], 'provider_crc': got['crc'], 'provider': got['provider']})
        else: res.append({'symbol': row['symbol'], 'crc': row['crc'], 'provider': got['provider']})
    return {
        'path': str(path), 'sha256': sha256(path), 'size_bytes': path.stat().st_size,
        'modinfo': mi, 'undefined_count': len(un), 'undefined_symbols': un,
        'modversion_count': len(vv), 'resolved_count': len(res),
        'unresolved_modversion_symbols': missing, 'crc_mismatches': mismatch,
        'undefined_without_version_record': sorted(set(un) - {x['symbol'] for x in vv}),
        'vermagic_exact': mi.get('vermagic') == EXPECTED_VERMAGIC,
    }

kernel_syms = symvers(KSRC / 'Module.symvers')
primary = check_module(MOD, kernel_syms)
source_text = SRC.read_text()
compatibles = re.findall(r'\{\s*\.compatible\s*=\s*"([^"]+)"\s*\}', source_text)

# DT evidence: stable decompiled effective DT plus stock live /proc/device-tree snapshot.
dt = EFFECTIVE_DTS.read_text(errors='replace') if EFFECTIVE_DTS.exists() else ''
spmi_block = block(dt, 'qcom,spmi@c440000') if dt else ''
hap_block = block(dt, 'qcom,haptics@c000') if dt else ''
live = {'present': LIVE_DT_NODE.is_dir()}
if LIVE_DT_NODE.is_dir():
    ib = prop(LIVE_DT_NODE, 'interrupt-names') or b''
    live.update({
        'path': str(LIVE_DT_NODE), 'compatible': cstr(prop(LIVE_DT_NODE, 'compatible')),
        'reg_u32': u32s(prop(LIVE_DT_NODE, 'reg')),
        'interrupt_names': [x.decode() for x in ib.split(b'\0') if x],
        'actuator_type': cstr(prop(LIVE_DT_NODE, 'qcom,actuator-type')),
        'vmax_mv': (u32s(prop(LIVE_DT_NODE, 'qcom,vmax-mv')) or [None])[0],
        'play_rate_us': (u32s(prop(LIVE_DT_NODE, 'qcom,play-rate-us')) or [None])[0],
        'has_vdd_supply': (LIVE_DT_NODE / 'vdd-supply').exists(),
        'waveform_child_count': len([x for x in LIVE_DT_NODE.iterdir() if x.is_dir() and x.name.startswith('wf_')]),
    })

load_lines = [x.strip() for x in BASE_LOAD.read_text().splitlines() if x.strip() and not x.strip().startswith('#')]
positions = {name: i + 1 for i, name in enumerate(load_lines)}
spmi_order_names = ['regmap-spmi.ko', 'spmi-pmic-arb.ko', 'qcom-spmi-pmic.ko']
spmi_positions = {x: positions.get(x) for x in spmi_order_names}
spmi_ordered = all(spmi_positions.get(x) for x in spmi_order_names) and spmi_positions['regmap-spmi.ko'] < spmi_positions['spmi-pmic-arb.ko'] < spmi_positions['qcom-spmi-pmic.ko']
qti_dep_lines = [x for x in BASE_DEP.read_text().splitlines() if x.startswith('qti-haptics.ko')]

config_text = (KSRC / '.config').read_text()
config = {n: cfg(config_text, n) for n in [
    'CONFIG_INPUT','CONFIG_INPUT_MISC','CONFIG_INPUT_FF_MEMLESS','CONFIG_REGMAP','CONFIG_DEBUG_FS',
    'CONFIG_MODULES','CONFIG_MODVERSIONS','CONFIG_MODULE_SIG','CONFIG_MODULE_SIG_FORCE','CONFIG_SPMI',
    'CONFIG_SPMI_MSM_PMIC_ARB','CONFIG_REGMAP_SPMI','CONFIG_MFD_SPMI_PMIC','CONFIG_REGULATOR_FIXED_VOLTAGE'
]}

# Optional reference-only provider build. Validate peer imports against kernel+local symvers.
opt_dir = REVIEW / 'optional-spmi-deps/src'
optional = {'present': opt_dir.is_dir(), 'modules': {}, 'intended_use': 'reference/fallback only; the retained base ramdisk already contains same-named SPMI provider modules'}
if opt_dir.is_dir():
    opt_syms = dict(kernel_syms)
    for k, v in symvers(opt_dir / 'Module.symvers', 'optional-local').items(): opt_syms[k] = v
    for ko in sorted(opt_dir.glob('*.ko')):
        optional['modules'][ko.name] = check_module(ko, opt_syms)
    optional['all_vermagic_exact'] = all(x['vermagic_exact'] for x in optional['modules'].values())
    optional['all_crcs_resolved'] = all(not x['unresolved_modversion_symbols'] and not x['crc_mismatches'] and not x['undefined_without_version_record'] for x in optional['modules'].values())

runtime = {
    'base_ramdisk_modules_load_evidence': str(BASE_LOAD),
    'base_ramdisk_spmi_provider_positions_1_based': spmi_positions,
    'base_ramdisk_spmi_provider_order_valid': spmi_ordered,
    'base_ramdisk_already_has_qti_haptics_line': 'qti-haptics.ko' in positions,
    'base_ramdisk_qti_haptics_modules_dep_lines': qti_dep_lines,
    'recommended_modules_load_insertion': 'insert qti-haptics.ko after pinctrl-kona.ko; appending at the end is also dependency-safe because qti-haptics.ko has no ELF module dependencies',
    'recommended_modules_dep_line': 'qti-haptics.ko:',
    'bind_readiness_assessment': 'Base ramdisk already loads the SPMI provider stack before other vendor modules, so no arbiter/regmap/MFD kernel rebuild is required. qti-haptics.ko still has to be added; it cannot autoload because the stock source has no MODULE_DEVICE_TABLE(of, ...) alias.',
    'physical_actuation_caveat': 'Stock also probes the separate awinic,aw8697_haptic I2C device and OPLUS userspace logs LinearmotorVibrator/aw8697 ioctls. This QTI module proves the PM8150B input FF path only; it does not prove that vibrator 0/physical actuation is owned by PM8150B rather than AW8697.',
}

result = {
    'schema': 'qti-haptics-offline-validation-v2', 'device_access': False,
    'module': primary,
    'source': {'path': str(SRC), 'sha256': sha256(SRC), 'stock_reference_path': str(STOCK), 'stock_reference_sha256': sha256(STOCK), 'compatible_strings_in_match_table': compatibles},
    'build': {'command': f'make -C {KSRC} M={REVIEW}/src ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- modules', 'kernel_release': (KSRC / 'include/config/kernel.release').read_text().strip(), 'log_path': str(REVIEW / 'logs/build.log'), 'log_sha256': sha256(REVIEW / 'logs/build.log')},
    'dt': {
        'effective_dts_path': str(EFFECTIVE_DTS), 'effective_dts_present': EFFECTIVE_DTS.exists(),
        'spmi_controller_present_in_effective_dts': bool(spmi_block),
        'spmi_controller_compatible_qcom_spmi_pmic_arb': 'qcom,spmi-pmic-arb' in spmi_block,
        'haptics_node_present_in_effective_dts': bool(hap_block),
        'haptics_node_compatible_qcom_haptics': 'compatible = "qcom,haptics"' in hap_block,
        'haptics_waveform_children_in_effective_dts': len(re.findall(r'\n\s*wf_\d+\s*\{', hap_block)),
        'haptics_has_vdd_supply_in_effective_dts': 'vdd-supply' in hap_block,
        'stock_live_dt_snapshot': live,
        'of_modinfo_aliases': primary['modinfo'].get('aliases', []),
        'match_assessment': 'compatible qcom,haptics is present in the static match table; no OF modalias is emitted because stock source omits MODULE_DEVICE_TABLE',
    },
    'kernel_config': config,
    'runtime': runtime,
    'optional_spmi_deps': optional,
}
result['pass'] = (primary['vermagic_exact'] and not primary['unresolved_modversion_symbols'] and not primary['crc_mismatches'] and not primary['undefined_without_version_record'] and result['dt']['haptics_node_compatible_qcom_haptics'] and live.get('compatible') == 'qcom,haptics' and spmi_ordered)
OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
print(json.dumps({'pass': result['pass'], 'module_sha256': primary['sha256'], 'vermagic_exact': primary['vermagic_exact'], 'modversions': primary['modversion_count'], 'crc_errors': primary['crc_mismatches'], 'unresolved': primary['unresolved_modversion_symbols'], 'base_spmi_order_valid': spmi_ordered, 'optional_deps_crcs_resolved': optional.get('all_crcs_resolved'), 'output': str(OUT)}, indent=2, sort_keys=True))
