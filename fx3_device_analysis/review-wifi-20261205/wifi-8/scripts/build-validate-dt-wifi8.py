#!/usr/bin/env python3
"""Compile WiFi-8 overlays and prove standalone and integrated DT deltas."""
import hashlib, json, runpy, subprocess
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
OUT = ROOT / 'fx3_device_analysis/review-wifi-20261205/wifi-8'
W = ROOT / 'fx3_device_analysis/review-wifi-20261205'
VERIFY = runpy.run_path(str(ROOT / 'fx3_device_analysis/review-camera-20261204/stage1/verify.py'))
DTC = W / 'wifi-5/work/kernel-out/scripts/dtc/dtc'
FDTO = DTC.with_name('fdtoverlay')
STOCK = OUT / 'dt/stock-dtbo.0'
WIFI3_RAW = OUT / 'work/wifi-3-raw.dtb'
WIFI3_EFF = OUT / 'work/wifi-3-effective.dtb'
INTEGRATED_BASE = OUT / 'work/integrated-base-891934a4.dtb'
INTEGRATED_BASE_EFF = ROOT / 'fx3_device_analysis/review-audio-20261205/haptic-bus-fix-20261206/work/hapticbus-effective.dtb'
CLOCKS = OUT / 'dt/pcie-clocks.dts'
INTEGRATED = OUT / 'dt/wifi8-integrated.dts'
EXPECTED_BASE = '891934a4a4a84839a5e0d9efd011654290de606cdc7b864e9c18e6c331fe0ccb'
EXPECTED_STOCK = '568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6'
CLOCK_PATHS = ['/soc/qcom,pcie@1c00000', '/soc/qcom,pcie@1c10000']
WLAN_PATH = '/soc/qcom,cnss-qca6390@b0000000'
EXPECTED_CLOCKS = {
    CLOCK_PATHS[0]: [(0x16,0x35),(0x15,0),(0x16,0x31),(0x16,0x33),(0x16,0x34),(0x16,0x36),(0x16,0x49),(0x16,0x37),(0x16,4),(0x16,0x2e),(0x16,0x16)],
    CLOCK_PATHS[1]: [(0x16,0x43),(0x15,0),(0x16,0x3f),(0x16,0x41),(0x16,0x42),(0x16,0x44),(0x16,0x46),(0x16,0x45),(0x16,4),(0x16,0x30),(0x16,0x16)],
}

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def run(argv, log):
    result = subprocess.run([str(x) for x in argv], capture_output=True, text=True)
    Path(log).write_text(result.stdout + result.stderr)
    if result.returncode:
        raise SystemExit(f'command failed ({result.returncode}): {argv}\n{result.stdout}\n{result.stderr}')
def cells(raw): return VERIFY['u32s'](raw)
def diff(before, after):
    a,_ = VERIFY['load_fdt'](before); b,_ = VERIFY['load_fdt'](after)
    return VERIFY['diff_nodes'](a,b), a, b

def assert_clock_tree(nodes, baseline_nodes):
    for path, expected in EXPECTED_CLOCKS.items():
        old, new = baseline_nodes[path], nodes[path]
        assert new['clock-names'] == old['clock-names'], path + ' clock-names changed'
        assert new['max-clock-frequency-hz'] == old['max-clock-frequency-hz'], path + ' legacy frequency property changed'
        decoded = VERIFY['clock_spec'](new['clocks'], nodes)
        pairs = [(handle, spec[0]) for handle, provider, spec in decoded]
        assert pairs == expected, (path, pairs, expected)
        assert len(decoded) == 11
    assert cells(nodes[CLOCK_PATHS[0]]['clocks']) == [x for pair in EXPECTED_CLOCKS[CLOCK_PATHS[0]] for x in pair]
    assert cells(nodes[CLOCK_PATHS[1]]['clocks']) == [x for pair in EXPECTED_CLOCKS[CLOCK_PATHS[1]] for x in pair]

for path in (DTC, FDTO, STOCK, WIFI3_RAW, WIFI3_EFF, INTEGRATED_BASE, INTEGRATED_BASE_EFF):
    if not Path(path).is_file(): raise SystemExit(f'missing input/tool: {path}')
if sha(STOCK) != EXPECTED_STOCK: raise SystemExit('stock dtbo.0 hash mismatch')
if sha(INTEGRATED_BASE) != EXPECTED_BASE: raise SystemExit('integrated raw DTB hash mismatch')

pcl_dtbo = OUT / 'dt/pcie-clocks.dtbo'
int_dtbo = OUT / 'dt/wifi8-integrated.dtbo'
run([DTC, '-@', '-I', 'dts', '-O', 'dtb', '-o', pcl_dtbo, CLOCKS], OUT/'logs/dtc-pcie-clocks.log')
run([DTC, '-@', '-I', 'dts', '-O', 'dtb', '-o', int_dtbo, INTEGRATED], OUT/'logs/dtc-integrated-overlay.log')

wifi8_raw = OUT / 'work/wifi8-raw.dtb'
wifi8_eff = OUT / 'work/wifi8-effective.dtb'
int_raw = OUT / 'work/wifi8-integrated-raw.dtb'
int_eff = OUT / 'work/wifi8-integrated-effective.dtb'
run([FDTO, '-i', WIFI3_RAW, '-o', wifi8_raw, pcl_dtbo], OUT/'logs/fdtoverlay-wifi8-raw.log')
run([FDTO, '-i', WIFI3_EFF, '-o', wifi8_eff, pcl_dtbo], OUT/'logs/fdtoverlay-wifi8-effective.log')
run([FDTO, '-i', INTEGRATED_BASE, '-o', int_raw, int_dtbo], OUT/'logs/fdtoverlay-integrated-raw.log')
run([FDTO, '-i', int_raw, '-o', int_eff, STOCK], OUT/'logs/fdtoverlay-integrated-effective.log')
for dtb in (wifi8_raw,wifi8_eff,int_raw,int_eff):
    run([DTC, '-q', '-I', 'dtb', '-O', 'dts', '-o', str(dtb.with_suffix('.dts')), dtb], OUT/'logs'/('dtc-'+dtb.stem+'.log'))

raw_delta, wifi3_nodes, wifi8_nodes = diff(WIFI3_RAW, wifi8_raw)
eff_delta, wifi3_eff_nodes, wifi8_eff_nodes = diff(WIFI3_EFF, wifi8_eff)
expected_clocks = [('chgprop', path, 'clocks', wifi3_nodes[path]['clocks'].hex(), wifi8_nodes[path]['clocks'].hex()) for path in CLOCK_PATHS]
assert sorted(raw_delta) == sorted(expected_clocks), (raw_delta, expected_clocks)
expected_eff = [('chgprop', path, 'clocks', wifi3_eff_nodes[path]['clocks'].hex(), wifi8_eff_nodes[path]['clocks'].hex()) for path in CLOCK_PATHS]
assert sorted(eff_delta) == sorted(expected_eff), (eff_delta, expected_eff)
assert_clock_tree(wifi8_nodes, wifi3_nodes)
assert_clock_tree(wifi8_eff_nodes, wifi3_eff_nodes)

int_raw_delta, int_base_nodes, int_nodes = diff(INTEGRATED_BASE, int_raw)
int_eff_delta, int_base_eff_nodes, int_eff_nodes = diff(INTEGRATED_BASE_EFF, int_eff)
expected_int_raw = [('chgprop', path, 'clocks', int_base_nodes[path]['clocks'].hex(), int_nodes[path]['clocks'].hex()) for path in CLOCK_PATHS]
if 'qcom,wlan' not in int_base_nodes[WLAN_PATH]:
    expected_int_raw.append(('addprop', WLAN_PATH, 'qcom,wlan', '', ''))
assert sorted(int_raw_delta) == sorted(expected_int_raw), (int_raw_delta, expected_int_raw)
expected_int_eff = [('chgprop', path, 'clocks', int_base_eff_nodes[path]['clocks'].hex(), int_eff_nodes[path]['clocks'].hex()) for path in CLOCK_PATHS]
if 'qcom,wlan' not in int_base_eff_nodes[WLAN_PATH]:
    expected_int_eff.append(('addprop', WLAN_PATH, 'qcom,wlan', '', ''))
assert sorted(int_eff_delta) == sorted(expected_int_eff), (int_eff_delta, expected_int_eff)
assert_clock_tree(int_nodes, int_base_nodes)
assert_clock_tree(int_eff_nodes, int_base_eff_nodes)
assert int_nodes[WLAN_PATH].get('qcom,wlan') == b''
assert int_eff_nodes[WLAN_PATH].get('qcom,wlan') == b''

result = {
    'result':'PASS',
    'device_access':'none for DT validation',
    'standalone': {
        'base_raw_sha256':sha(WIFI3_RAW), 'overlay_sha256':sha(pcl_dtbo),
        'raw_sha256':sha(wifi8_raw), 'effective_sha256':sha(wifi8_eff),
        'raw_delta':raw_delta, 'effective_delta':eff_delta,
        'changed_properties':['/soc/qcom,pcie@1c00000:clocks','/soc/qcom,pcie@1c10000:clocks'],
    },
    'integrated': {
        'base_raw_path':str(INTEGRATED_BASE), 'base_raw_sha256':sha(INTEGRATED_BASE),
        'base_raw_expected_sha256':EXPECTED_BASE, 'combined_overlay_sha256':sha(int_dtbo),
        'raw_sha256':sha(int_raw), 'effective_sha256':sha(int_eff),
        'base_effective_sha256':sha(INTEGRATED_BASE_EFF),
        'raw_delta':int_raw_delta, 'effective_delta':int_eff_delta,
        'changed_properties':['/soc/qcom,pcie@1c00000:clocks','/soc/qcom,pcie@1c10000:clocks','/soc/qcom,cnss-qca6390@b0000000:qcom,wlan'],
        'qcom_wlan_boolean_preserved_in_effective_tree':int_eff_nodes[WLAN_PATH].get('qcom,wlan') == b'',
    },
    'clock_values':{path:[f'0x{x:x}' for x in cells(wifi8_nodes[path]['clocks'])] for path in CLOCK_PATHS},
    'preserved':{'clock_names':True,'max_clock_frequency_hz':True,'stock_dtbo_sha256':sha(STOCK)},
}
(OUT/'dt/validation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'result':result['result'],'standalone_raw_delta':len(raw_delta),'integrated_raw_delta':len(int_raw_delta),'integrated_effective_delta':len(int_eff_delta),'integrated_qcom_wlan':result['integrated']['qcom_wlan_boolean_preserved_in_effective_tree']},indent=2))
