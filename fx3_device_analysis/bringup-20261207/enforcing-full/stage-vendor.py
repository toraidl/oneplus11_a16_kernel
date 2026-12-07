#!/usr/bin/env python3
"""Validate the Find X3 module cohort and stage a versioned vendor payload."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess

OUT = Path(__file__).resolve().parent
BRINGUP = OUT.parent
ROOT = BRINGUP.parents[1]
VENDOR = Path('/home/bruce/coloros_port/build/portrom/images/vendor')
KERNEL = ROOT / '.kernel-sources/e5d9-v8-kernel-out/vmlinux.symvers'
STRIP = ROOT / 'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-strip'
BASE = BRINGUP / 'enforcing-fix/boot-integrated-27-enforcing.img'
BASE_SHA = '5068085ca161e21550077a8543cfab6aca0424485df492491b868ba6680f984e'
MOD = b'lib/modules/5.15/'
EXPECTED_MAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
EARLY = [
    '10-buildvariant', '11-oplusboot', '12-oplus_project', '13-oplus_bsp_fw_update',
    '14-panel_event_notifier', '15-fingerprint_spi', '15a-goodix_optical_fp',
    '16-oplus_bsp_tp_custom', '17-oplus_bsp_tp_comon', '18-oplus_bsp_tp_syna_comnon',
    '19-oplus_bsp_tp_tcm_oncell', '20-qpnp-power-on', '94-msm_geni_serial', '96-oplus_sensor',
]
LATE = [
    '00-pci-msm-drv', '05-cfg80211', '10-qrtr-mhi', '20-cnss_prealloc', '30-cnss_utils',
    '40-cnss_plat_ipc_qmi_svc', '45-wlan_firmware_service', '50-cnss_nl',
    '60-cnss2', '90-qca_cld3_wlan', '95-btpower',
]

def cmd(*args):
    return subprocess.check_output(args, text=True).strip()

def sha(blob):
    return hashlib.sha256(blob).hexdigest()

def crc_exports(path):
    symbols = cmd('readelf', '-Ws', path)
    exports = re.findall(r'^\s*\d+:\s+([\da-f]+)\s+\d+\s+\w+\s+\w+\s+\w+\s+ABS\s+__crc_(\w+)$', symbols, re.M)
    return symbols, {name: int(crc, 16) for crc, name in exports}

def crc_imports(path):
    return {name: int(crc, 16) for crc, name in
            (row.split() for row in cmd('modprobe', '--dump-modversions', path).splitlines())}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', action='store_true')
    args = parser.parse_args()
    helper = runpy.run_path(str(BRINGUP / 'enforcing-fix/pack-boot27-enforcing.py'))
    baseline = BASE.read_bytes()
    if sha(baseline) != BASE_SHA:
        raise SystemExit('boot-27 digest mismatch')
    compressed, _ = helper['split_footer'](helper['boot_parts'](baseline)['ramdisk'])
    archive = {n: data for n, _, data, _ in helper['parse_cpio'](gzip.decompress(compressed))}
    load = archive[MOD + b'modules.load'].decode().split()
    providers = {}
    for row in KERNEL.read_text().splitlines():
        crc, name, *_ = row.split()
        providers[name] = ('vmlinux', int(crc, 16))
    baseline_dir = OUT / 'boot27-modules'
    baseline_dir.mkdir(exist_ok=True)
    active = {line.strip() for line in (OUT / 'live/boot27-modules.txt').read_text().splitlines()}
    for name in load:
        if not name.endswith('.ko'):
            continue
        path = baseline_dir / name
        path.write_bytes(archive[MOD + name.encode()])
        if cmd('modinfo', '-F', 'name', path) not in active:
            continue
        _, exports = crc_exports(path)
        providers.update({symbol: (name, crc) for symbol, crc in exports.items()})

    stripped = OUT / 'stripped'
    stripped.mkdir(exist_ok=True)
    report = {}
    seen = set()
    module_rows = []
    dependencies = []
    for name in EARLY + LATE:
        pulled = OUT / 'original' / (name + '.ko')
        original = OUT / 'project-src/oplus_project.ko' if name == '12-oplus_project' else pulled
        module = cmd('modinfo', '-F', 'name', original)
        if module in seen or module in active:
            raise SystemExit(f'duplicate module name {module}')
        seen.add(module)
        path = stripped / (module + '.ko')
        subprocess.run([STRIP, '--strip-debug', '-o', path, original], check=True)
        symbols, exports = crc_exports(path)
        imports = crc_imports(path)
        errors = []
        local_deps = set()
        for symbol, crc in imports.items():
            owner = providers.get(symbol)
            if owner is None or owner[1] != crc:
                errors.append({'symbol': symbol, 'crc': f'{crc:08x}', 'provider': owner})
            if owner and owner[0] in module_rows:
                local_deps.add(owner[0])
        clashes = sorted(set(exports) & providers.keys())
        _, original_exports = crc_exports(original)
        gates = {
            'vermagic': cmd('modinfo', '-F', 'vermagic', path) == EXPECTED_MAGIC
                        == cmd('modinfo', '-F', 'vermagic', original),
            'cfi': bool(re.search(r'\bFUNC\b.*\b__cfi_check$', symbols, re.M)),
            'imports_preserved': bool(imports) and imports == crc_imports(original),
            'export_crcs_preserved': exports == original_exports,
            'providers_before_consumer': not errors,
            'no_duplicate_exports': not clashes,
        }
        report[module] = {
            'input': str(original.relative_to(OUT)), 'input_sha256': sha(original.read_bytes()),
            'pulled_sha256': sha(pulled.read_bytes()),
            'original_bytes': original.stat().st_size, 'stripped_bytes': path.stat().st_size,
            'stripped_gzip9_bytes': len(gzip.compress(path.read_bytes(), compresslevel=9, mtime=0)),
            'stripped_sha256': sha(path.read_bytes()), 'imports_checked': len(imports),
            'dependencies': sorted(local_deps), 'gates': gates, 'errors': errors,
            'duplicate_exports': clashes,
        }
        dependencies.append(f'{path.name}: {" ".join(sorted(local_deps))}'.rstrip())
        module_rows.append(path.name)
        providers.update({symbol: (path.name, crc) for symbol, crc in exports.items()})

    passed = all(all(row['gates'].values()) for row in report.values())
    result = {'modules_pass': passed, 'boot27_sha256': BASE_SHA, 'modules': report}
    (OUT / 'validation.json').write_text(json.dumps(result, indent=2) + '\n')
    project_old = crc_imports(OUT / 'original/12-oplus_project.ko')
    project_new = crc_imports(OUT / 'project-src/oplus_project.ko')
    project_old['qcom_smem_get'] = 0x5899664c
    if project_new != project_old:
        raise SystemExit('project rebuild changes imports besides the known SMEM CRC')
    if crc_exports(OUT / 'original/12-oplus_project.ko')[1] != crc_exports(OUT / 'project-src/oplus_project.ko')[1]:
        raise SystemExit('project rebuild changed exported CRCs')
    if not passed:
        raise SystemExit('ABI gates failed. See validation.json.')
    if not args.stage:
        return

    mod_dir = VENDOR / 'lib/modules/5.15'
    init_dir = VENDOR / 'etc/init/hw'
    init_rc = init_dir / 'init.fx3-5.15.rc'
    qcom_rc = init_dir / 'init.qcom.rc'
    qcom_base = (OUT / 'rollback/init.qcom.rc').read_bytes()
    if qcom_rc.read_bytes() != qcom_base:
        raise SystemExit('vendor init.qcom.rc differs from the pinned baseline')
    loader = VENDOR / 'bin/vendor_modprobe.sh'
    wifi_compat = VENDOR / 'bin/fx3-wlan-ready.sh'
    if mod_dir.exists() or init_rc.exists() or loader.exists() or wifi_compat.exists():
        raise SystemExit('existing staging path requires inspection')
    firmware = {
        'firmware/qca6390/regdb.bin': 'regdb.bin',
        'firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini': 'WCNSS_qcom_cfg.ini',
    }
    for name, source in firmware.items():
        if (VENDOR / name).exists() or not (OUT / 'wifi-config' / source).is_file():
            raise SystemExit(f'unexpected input or staging path for {name}')
    context_path = VENDOR / 'etc/selinux/vendor_file_contexts'
    contexts = context_path.read_bytes()
    if sha(contexts) != sha((OUT / 'live/vendor_file_contexts.boot27').read_bytes()):
        raise SystemExit('vendor file_contexts differs from the live baseline')
    rules = (OUT / 'fx3-battery-file_contexts').read_bytes()
    mod_dir.mkdir()
    for name in module_rows:
        shutil.copyfile(stripped / name, mod_dir / name)
    (mod_dir / 'modules.load').write_text('\n'.join(module_rows) + '\n')
    (mod_dir / 'modules.dep').write_text('\n'.join(dependencies) + '\n')
    for name in ('modules.alias', 'modules.options', 'modules.softdep'):
        (mod_dir / name).touch()
    for path in mod_dir.iterdir():
        path.chmod(0o644)
    init_rc.write_bytes((OUT / init_rc.name).read_bytes())
    init_rc.chmod(0o644)
    shutil.copyfile(OUT / loader.name, loader)
    loader.chmod(0o750)
    shutil.copyfile(OUT / wifi_compat.name, wifi_compat)
    wifi_compat.chmod(0o644)
    config = VENDOR.parent / 'config'
    with (config / 'vendor_fs_config').open('a') as stream:
        stream.write('\nvendor/bin/vendor_modprobe.sh 0 2000 0750\n')
        stream.write('vendor/bin/fx3-wlan-ready.sh 0 2000 0644\n')
    with (config / 'vendor_file_contexts').open('a') as stream:
        stream.write(r'/vendor/bin/vendor_modprobe\.sh u:object_r:vendor_modinstall-sh_exec:s0' + '\n')
        for name, source in firmware.items():
            target = VENDOR / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(OUT / 'wifi-config' / source, target)
            target.chmod(0o644)
            for entry in (name, str(Path(name).parent)):
                stream.write(f'/vendor/{re.escape(entry)} u:object_r:vendor_firmware_file:s0\n')
    qcom_rc.write_bytes(qcom_base + b'\nimport /vendor/etc/init/hw/init.fx3-5.15.rc\n')
    context_path.write_bytes(contexts.rstrip(b'\n') + b'\n\n' + rules)
    ueventd = VENDOR / 'ueventd.rc'
    with ueventd.open('a') as stream:
        stream.write('\n/dev/ttyHS0 0660 bluetooth net_bt\n')

if __name__ == '__main__':
    main()
