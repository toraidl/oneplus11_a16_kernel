#!/usr/bin/env python3
"""Compare two local 4.19 source distributions without mutating either tree."""

import hashlib
import subprocess
from pathlib import Path

maintained = Path('/home/bruce/android_kernel_oneplus_sm8250/drivers/power/oplus')
drops = Path('/home/bruce/oplus_kernel_sm8250')
kernel_drop = drops / 'android_kernel_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3'
oem = (drops / 'android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3'
       / 'vendor/oplus/kernel/charger')


def run(*argv):
    print('COMMAND:', *argv)
    result = subprocess.run(argv, text=True, capture_output=True)
    print('EXIT:', result.returncode)
    if result.stdout:
        print(result.stdout, end='')
    if result.stderr:
        print(result.stderr, end='')
    return result.returncode


def inventory(root):
    relevant = {}
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            relevant[path.relative_to(root)] = 'symlink:' + str(path.readlink())
        elif path.is_file() and (path.suffix in {'.c', '.h', '.lds', '.mk'} or
                                path.name in {'Makefile', 'Kconfig', 'Kbuild'}):
            relevant[path.relative_to(root)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return relevant


print('Replay: python3 docs/charging/evidence/compare-419.py')
for path in (maintained, kernel_drop/'drivers/power/oplus', oem,
             maintained/'v1/charger_ic', oem/'v1/charger_ic'):
    run('ls', '-ld', str(path))
    run('readlink', '-f', str(path))
record = run('diff', '-rq', str(maintained), str(oem))
assert record == 1
run('diff', '-rq', str(maintained.parent/'supply/qcom'), str(kernel_drop/'drivers/power/supply/qcom'))
m, o = inventory(maintained), inventory(oem)
statuses = {'equal': 0, 'different': 0, 'maintained-only': 0, 'oem-only': 0}
print('Canonical physical-file inventory with V1 symlink targets')
print('status\tmaintained SHA-256 or symlink\tOEM SHA-256 or symlink\tpath')
for name in sorted(m.keys() | o.keys()):
    left, right = m.get(name), o.get(name)
    mode = ('oem-only' if left is None else 'maintained-only' if right is None
            else 'equal' if left == right else 'different')
    statuses[mode] += 1
    print(f'{mode}\t{left or "-"}\t{right or "-"}\t{name}')
print('Totals:', statuses)
