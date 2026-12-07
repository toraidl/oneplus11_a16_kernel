#!/usr/bin/env python3
import subprocess
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207')
KO = ROOT / 'sensors-fix/oplus_sensor.ko'
REFS = [
    Path('/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/vmlinux.symvers'),
    ROOT / 'all-exports.symvers',
]
LLVM_NM = '/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-nm'

refs = {}
for path in REFS:
    for line in path.read_text().splitlines():
        cols = line.split()
        if len(cols) >= 2:
            refs.setdefault(cols[1], set()).add(cols[0].lower())

raw = subprocess.check_output(['modprobe', '--dump-modversions', str(KO)], text=True)
ok = mism = miss = 0
details = []
for line in raw.splitlines():
    cols = line.split()
    if len(cols) < 2:
        continue
    crc, sym = cols[0].lower(), cols[1]
    if sym not in refs:
        miss += 1
        details.append(f'miss {sym} {crc}')
    elif crc in refs[sym]:
        ok += 1
    else:
        mism += 1
        details.append(f'mism {sym} have={crc} want={"/".join(sorted(refs[sym]))}')

nm = subprocess.run([LLVM_NM, str(KO)], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout
cfi = '__cfi_check' in nm
modinfo = subprocess.check_output(['modinfo', str(KO)], text=True)
vermagic = next((x.split(':', 1)[1].strip() for x in modinfo.splitlines() if x.startswith('vermagic:')), '')
depends = next((x.split(':', 1)[1].strip() for x in modinfo.splitlines() if x.startswith('depends:')), '')
print(f'oplus_sensor: ok={ok} mism={mism} miss={miss} cfi_check={"yes" if cfi else "no"} depends={depends or "<none>"} vermagic={vermagic}')
if details:
    print('\n'.join('  ' + x for x in details))
print(f'cfi_jump_table_entries={sum(1 for x in nm.splitlines() if ".cfi_jt" in x)}')
raise SystemExit(1 if mism or miss or not cfi else 0)
