#!/usr/bin/env python3
"""Regenerate the read-only evidence extracts used by read report.md.

No device access, no build, no writes outside this directory.
"""
from pathlib import Path
import hashlib
import subprocess

BASE = Path('/home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input/mask-baseline')
DTS = BASE / 'candidate-effective-base-plus-stock-dtbo.dts'
OUT = Path(__file__).resolve().parent


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def lines(path, a, b):
    src = Path(path).read_text(errors='replace').splitlines()
    return '\n'.join('%5d %s' % (n, src[n - 1]) for n in range(a, b + 1))


parts = []
parts.append('# EUD node and provider lines in the frozen effective tree')
parts.append('# dts sha256: %s' % sha(DTS))
parts.append('# effective dtb sha256: %s' % sha(BASE / 'candidate-effective-base-plus-stock-dtbo.dtb'))
parts.append('# packed base dtb sha256: %s' % sha(BASE / 'dtb-v3e.dtb'))
parts.append('')
parts.append('## /soc/qcom,msm-eud@ff0000  (lines 7570-7583)')
parts.append(lines(DTS, 7570, 7583))
parts.append('')
parts.append('## PDC interrupt provider  (lines 3674-3682)')
parts.append(lines(DTS, 3674, 3682))
parts.append('')
parts.append('## GCC clock/reset provider  (lines 3711-3723)')
parts.append(lines(DTS, 3711, 3723))
parts.append('')
parts.append('## ssusb@a600000 extcon consumer  (lines 17853-17854)')
parts.append(lines(DTS, 17853, 17854))
parts.append('')
parts.append('## hsphy@88e3000  (lines 17902-17905)')
parts.append(lines(DTS, 17902, 17905))
parts.append('')
parts.append('## "scm" string count in the frozen inputs')
for p in [DTS, BASE / 'candidate-effective-base-plus-stock-dtbo.dtb',
          BASE / 'dtb-v3e.dtb', Path('/home/bruce/kernel_build/fx3_device_analysis/boot-unpack/dtb')]:
    b = Path(p).read_bytes()
    parts.append('%-95s bytes=%-9d scm_occurrences=%d' % (p, len(b), b.lower().count(b'scm')))
parts.append('')
parts.append('## /firmware child list in the effective dts')
s = DTS.read_text(errors='replace')
i = s.find('\tfirmware {')
parts.append(s[i:i + 260].rstrip())
parts.append('')

(OUT / 'dt-eud-node.txt').write_text('\n'.join(parts) + '\n')

# Runtime strings from the validated SMB5 capture (read-only).
cap = Path('/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/'
           'usbfix-hsphy-smb5-reviewed-20261129/ffs-capture.bin')
raw = cap.read_bytes()
needles = [
    b'gcc-sm8250 100000.qcom,gcc: Registered GCC clocks',
    b'/modules/qcom-scm.ko',
    b'FX3DIAG: gcc BOUND',
    b'FX3DIAG: HSPHY-WAIT result=BOUND',
    b'FX3DIAG: pdc-BOUND',
    b'FX3DIAG: a600000.ssusb not-bound',
    b'FX3DIAG: UDC absent',
    b'FX3DIAG: driver msm-dwc3 NOT-registered',
    b'FX3DIAG: driver dwc3 registered',
    b'FX3DIAG: deferred-list status=DATA',
    b'soc:regulator-dbb1',
]
out = ['# strings extracted from the validated SMB5 capture (capture sha256 below)',
       '# capture: %s' % cap,
       '# sha256: %s' % sha(cap)]
text = subprocess.run(['strings', '-a', '-n', '5', str(cap)], capture_output=True).stdout.decode(errors='replace')
for line in text.splitlines():
    if any(n.decode() in line for n in needles):
        out.append(line)
(OUT / 'runtime-strings.txt').write_text('\n'.join(out) + '\n')
print('wrote dt-eud-node.txt and runtime-strings.txt')
