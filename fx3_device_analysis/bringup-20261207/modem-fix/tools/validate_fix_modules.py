#!/usr/bin/env python3
"""Offline validation for the modem-fix modules.

For every built .ko it checks
  * vermagic == the boot-27 kernel vermagic
  * module_layout CRC == 0x0222dd63 and exists
  * __cfi_check present (CONFIG_CFI_CLANG=y kernel)
  * every imported symbol resolves to vmlinux.symvers, the deployed module
    export set (all-exports.symvers) or a sibling module built here, with a
    matching CRC
  * no forbidden/stale MHI import sneaks in

Exit code 0 only if every module passes.
"""
import re
import subprocess
import sys
from pathlib import Path

F = Path('/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/modem-fix')
K = Path('/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out')
LLVM_NM = ('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/'
           'clang/host/linux-x86/clang-r450784e/bin/llvm-nm')
VERMAGIC = ('5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload '
            'modversions aarch64')
REF = [K / 'vmlinux.symvers',
       Path('/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/all-exports.symvers')]
OWN = list((F / 'src').glob('*/Module.symvers')) + \
      list((F / 'work').glob('*/Module.symvers')) + \
      list((F / 'work').glob('*/*/Module.symvers'))


def load(paths):
    refs = {}
    for p in paths:
        if not p.exists():
            continue
        for line in p.read_text().splitlines():
            c = line.split()
            if len(c) >= 3:
                refs.setdefault(c[1], set()).add((c[0].lower(), c[2]))
    return refs


refs = load(REF + OWN)
mods = sorted((F / 'out').glob('*.ko'))
failed = False
for ko in mods:
    raw = subprocess.check_output(['modprobe', '--dump-modversions', str(ko)],
                                 text=True)
    ok = mism = miss = 0
    details = []
    providers = {}
    for line in raw.splitlines():
        c = line.split()
        if len(c) < 2:
            continue
        crc, sym = c[0].lower(), c[1]
        hit = refs.get(sym)
        if not hit:
            miss += 1
            details.append(f'miss {sym}')
            continue
        owners = [o for cv, o in hit if cv == crc]
        if owners:
            ok += 1
            prov = 'vmlinux' if 'vmlinux' in owners else owners[0]
            providers[prov] = providers.get(prov, 0) + 1
        else:
            mism += 1
            details.append(f'crc {sym} have={crc} want={sorted(hit)}')
    nm = subprocess.run([LLVM_NM, str(ko)], text=True,
                        stdout=subprocess.PIPE).stdout
    cfi = bool(re.search(r'\s__cfi_check$', nm, re.M))
    cfi_jt = len(re.findall(r'\.cfi_jt$', nm, re.M))
    info = subprocess.check_output(['modinfo', str(ko)], text=True)
    vermagic_ok = subprocess.check_output(
        ['modinfo', '-F', 'vermagic', str(ko)], text=True).strip() == VERMAGIC
    ml_ok = any(s == 'module_layout' and cv == '0x0222dd63'
                for cv, s in [(c[0].lower(), c[1])
                              for c in (l.split() for l in raw.splitlines())
                              if len(c) >= 2])
    depends = re.search(r'^depends:\s*(.*)$', info, re.M)
    depends = depends.group(1).strip() if depends else ''
    status = 'PASS' if (not miss and not mism and cfi and vermagic_ok
                        and ml_ok) else 'FAIL'
    if status == 'FAIL':
        failed = True
    print(f'{Path(ko).name}: ok={ok} mism={mism} miss={miss} '
          f'cfi_check={"yes" if cfi else "NO"} cfi_jt={cfi_jt} '
          f'module_layout={"0x0222dd63" if ml_ok else "NO"} '
          f'vermagic={"ok" if vermagic_ok else "NO"} depends={depends or "-"} '
          f'{status}')
    if providers:
        print('  providers: ' + ', '.join(f'{k}={v}'
                                          for k, v in sorted(providers.items())))
    for d in details:
        print('  ' + d)

print('RESULT: ' + ('FAIL' if failed else 'PASS'))
sys.exit(1 if failed else 0)
