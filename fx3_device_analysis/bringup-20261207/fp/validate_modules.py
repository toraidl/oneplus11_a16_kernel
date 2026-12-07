#!/usr/bin/env python3
import subprocess
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207')
K = Path('/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/vmlinux.symvers')
SYM = ROOT / 'all-exports.symvers'
FP_SYM = ROOT / 'fp/oplus_fp_common/Module.symvers'
LLVM_NM = '/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-nm'

def load_symvers(paths):
    out = {}
    for path in paths:
        for line in path.read_text().splitlines():
            cols = line.split()
            if len(cols) >= 2:
                out.setdefault(cols[1], set()).add(cols[0].lower())
    return out

BASE = load_symvers([K, SYM])
GOODIX = load_symvers([K, SYM, FP_SYM])
mods = [
    ('sensors_ssc', ROOT / 'sensors/sensors_ssc.ko', BASE),
    ('oplus_fp_common', ROOT / 'fp/oplus_fp_common.ko', BASE),
    ('goodix_optical_fp', ROOT / 'fp/goodix_optical_fp.ko', GOODIX),
]
failed = False
for name, ko, refs in mods:
    raw = subprocess.check_output(['modprobe', '--dump-modversions', str(ko)], text=True)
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
    nm = subprocess.run([LLVM_NM, str(ko)], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout
    cfi = '__cfi_check' in nm
    modinfo = subprocess.check_output(['modinfo', str(ko)], text=True)
    vermagic = next((x.split(':', 1)[1].strip() for x in modinfo.splitlines() if x.startswith('vermagic:')), '')
    print(f'{name}: ok={ok} mism={mism} miss={miss} cfi_check={"yes" if cfi else "no"} vermagic={vermagic}')
    if details:
        print('\n'.join('  ' + x for x in details))
    if mism or miss or not cfi:
        failed = True
raise SystemExit(1 if failed else 0)
