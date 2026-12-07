#!/usr/bin/env python3
"""FX3 A1 offline module validation: modversions CRCs, CFI, vermagic, imports."""
import re
import subprocess
from pathlib import Path

A = Path('/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/modem/a1-build')
K = Path('/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/vmlinux.symvers')
SYM = Path('/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/all-exports.symvers')
OWN = A / 'qcom_esoc/Module.symvers'
LLVM_NM = ('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/'
           'host/linux-x86/clang-r450784e/bin/llvm-nm')
VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
FORBIDDEN_IMPORTS = {'qpnp_pon_modem_pwr_off'}          # must stay soft-resolved
FORBIDDEN_DEPENDS = {'mhi', 'cnss2', 'q6_dlkm', 'qrtr-mhi', 'qrtr_mhi'}


def load_symvers(paths):
    out = {}
    for path in paths:
        for line in path.read_text().splitlines():
            cols = line.split()
            if len(cols) >= 3:
                out.setdefault(cols[1], set()).add((cols[0].lower(), cols[2]))
    return out


REFS = load_symvers([K, SYM, OWN])
mods = [A / 'out/qcom_esoc.ko', A / 'out/fx3_esoc_subsys_shim.ko']
failed = False
for ko in mods:
    raw = subprocess.check_output(['modprobe', '--dump-modversions', str(ko)], text=True)
    ok = mism = miss = 0
    details, providers = [], {}
    for line in raw.splitlines():
        cols = line.split()
        if len(cols) < 2:
            continue
        crc, sym = cols[0].lower(), cols[1]
        refs = REFS.get(sym)
        if not refs:
            miss += 1
            details.append(f'miss {sym} {crc}')
            continue
        hit = [o for c, o in refs if c == crc]
        if hit:
            ok += 1
            prov = 'vmlinux' if 'vmlinux' in hit else hit[0]
            providers[prov] = providers.get(prov, 0) + 1
        else:
            mism += 1
            details.append(f'mism {sym} have={crc} want={sorted(refs)}')
        if sym in FORBIDDEN_IMPORTS:
            details.append(f'forbidden import {sym}')
            failed = True
    nm = subprocess.run([LLVM_NM, str(ko)], text=True, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT).stdout
    cfi_check = bool(re.search(r'\s__cfi_check$', nm, re.M))
    cfi_jt = len(re.findall(r'\.cfi_jt$', nm, re.M))
    info = subprocess.check_output(['modinfo', str(ko)], text=True)
    field = lambda k: [x.split(':', 1)[1].strip() for x in info.splitlines() if x.startswith(k + ':')]
    vermagic = (field('vermagic') or [''])[0]
    depends = set(filter(None, (field('depends') or [''])[0].split(',')))
    layout = re.search(r'^0x0222dd63\s+module_layout$', raw, re.M) is not None
    print(f'{ko.name}: ok={ok} mism={mism} miss={miss} cfi_check={"yes" if cfi_check else "no"} '
          f'cfi_jt_entries={cfi_jt} module_layout=0x0222dd63:{"yes" if layout else "NO"} '
          f'vermagic_ok={vermagic == VERMAGIC} depends={",".join(sorted(depends)) or "-"}')
    print(f'  providers: {", ".join(f"{k}={v}" for k, v in sorted(providers.items()))}')
    for d in details:
        print('  ' + d)
    if (mism or miss or not cfi_check or not layout or vermagic != VERMAGIC
            or depends & FORBIDDEN_DEPENDS):
        failed = True
print('RESULT:', 'FAIL' if failed else 'PASS')
raise SystemExit(1 if failed else 0)
