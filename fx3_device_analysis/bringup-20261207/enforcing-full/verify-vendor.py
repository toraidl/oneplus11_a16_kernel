#!/usr/bin/env python3
"""Check vendor image file deltas, packed xattrs, and module contents."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

OUT = Path(__file__).resolve().parent
IMAGE = OUT / 'vendor-5.15-enforcing.img'
EXTRACT = '/home/bruce/coloros_port/bin/Linux/x86_64/extract.erofs'

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def inventory(root):
    result = {}
    for path in root.rglob('*'):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            result[name] = ('link', str(path.readlink()))
        elif path.is_file():
            result[name] = ('file', digest(path))
        elif path.is_dir():
            result[name] = ('dir', '')
    return result

def main():
    if len(sys.argv) != 2:
        raise SystemExit('supply a fresh extraction directory name')
    dest = OUT / sys.argv[1]
    dest.mkdir()
    with (dest / 'extract.log').open('w') as log:
        subprocess.run([EXTRACT, '-i', IMAGE, '-x', '-o', dest], stdout=log,
                       stderr=subprocess.STDOUT, check=True)
    new = inventory(dest / 'vendor-5')
    old = inventory(OUT / 'rollback-readback/vendor-boot27')
    added = sorted(new.keys() - old.keys())
    removed = sorted(old.keys() - new.keys())
    changed = sorted(p for p in new.keys() & old.keys() if new[p] != old[p])
    fs, fc = {}, {}
    for row in (dest / 'config/vendor-5_fs_config').read_text().splitlines():
        if fields := row.split():
            fs[fields[0]] = fields[1:4]
    for row in (dest / 'config/vendor-5_file_contexts').read_text().splitlines():
        if fields := row.split():
            fc[fields[0].replace(r'\.', '.')] = fields[-1]

    record = json.loads((OUT / 'validation.json').read_text())
    checks = {}
    for name, item in record['modules'].items():
        module_path = f'lib/modules/5.15/{name}.ko'
        checks[name] = (
            new[module_path][1] == item['stripped_sha256']
            and fs['vendor-5/' + module_path] == ['0', '0', '0644']
            and fc['/vendor-5/' + module_path] == 'u:object_r:vendor_file:s0'
        )
    loader = 'bin/vendor_modprobe.sh'
    rc = 'etc/init/hw/init.fx3-5.15.rc'
    loader_ok = (
        new[loader][1] == digest(OUT / 'vendor_modprobe.sh')
        and fs['vendor-5/' + loader] == ['0', '2000', '0750']
        and fc['/vendor-5/' + loader] == 'u:object_r:vendor_modinstall-sh_exec:s0'
    )
    rc_ok = new[rc][1] == digest(OUT / 'init.fx3-5.15.rc')
    firmware = {
        'firmware/qca6390/regdb.bin': 'regdb.bin',
        'firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini': 'WCNSS_qcom_cfg.ini',
    }
    firmware_ok = all(
        new[path][1] == digest(OUT / 'wifi-config' / source)
        and fs['vendor-5/' + path] == ['0', '0', '0644']
        and fc['/vendor-5/' + path] == 'u:object_r:vendor_firmware_file:s0'
        for path, source in firmware.items()
    )
    wifi_compat = 'bin/fx3-wlan-ready.sh'
    wifi_compat_ok = (
        new[wifi_compat][1] == digest(OUT / 'fx3-wlan-ready.sh')
        and fs['vendor-5/' + wifi_compat] == ['0', '2000', '0644']
        and fc['/vendor-5/' + wifi_compat] == 'u:object_r:vendor_file:s0'
    )
    expected_added = {loader, rc, wifi_compat, *firmware, *(str(Path(path).parent) for path in firmware)}
    passed = (
        not removed and set(changed) == {
            'etc/selinux/vendor_file_contexts', 'ueventd.rc', 'etc/init/hw/init.qcom.rc'
        } and all(checks.values()) and loader_ok and rc_ok and firmware_ok and wifi_compat_ok
        and all(name.startswith('lib/modules/5.15') or name in expected_added for name in added)
    )
    record['vendor_readback'] = {
        'pass': passed, 'added': added, 'removed': removed, 'changed': changed,
        'modules_match': checks, 'init_match': rc_ok, 'loader_match': loader_ok, 'wifi_firmware_match': firmware_ok,
        'wifi_compat_match': wifi_compat_ok,
    }
    record['vendor_image'] = {'bytes': IMAGE.stat().st_size, 'sha256': digest(IMAGE)}
    (OUT / 'validation.json').write_text(json.dumps(record, indent=2) + '\n')
    print(record['vendor_image'], record['vendor_readback']['pass'])
    if not passed:
        raise SystemExit('vendor readback failed')

if __name__ == '__main__':
    main()
