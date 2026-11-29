#!/usr/bin/env python3
"""Compare captured .cmd kbuild records (baseline/patched) against frozen cmd evidence.

Read-only on the frozen evidence directory. Produces evidence/frozen-cmd-comparison.json
plus the human-readable evidence/frozen-cmd-comparison.txt.

Artifact names in capture dirs replace '/' with '_' (and '._' with '__'), so the
correct captured names are e.g. drivers_of_.kexec.o.cmd, drivers_usb_phy_.phy.o.cmd.
"""
import hashlib, json, sys
from pathlib import Path

TASK = Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129')
FROZEN = Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/frozen/cmd-evidence')
EV = TASK / 'evidence'

FILES = [
    'arch_arm64_boot_.Image.cmd',
    'drivers_of_.kexec.o.cmd',
    'drivers_usb_phy_.phy.o.cmd',
    'init_.version.o.cmd',
    'kernel_.module.o.cmd',
    'mm_.cont_pte_hugepage.o.cmd',
]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    rows = []
    for name in FILES:
        frozen = FROZEN / name
        row = {'artifact': name, 'frozen_sha256': sha(frozen) if frozen.is_file() else None,
               'frozen_size': frozen.stat().st_size if frozen.is_file() else None}
        for phase in ('baseline', 'patched'):
            p = TASK / 'builds' / f'{phase}-artifacts' / name
            if not p.is_file():
                row[f'{phase}_present'] = False
                continue
            row[f'{phase}_present'] = True
            row[f'{phase}_sha256'] = sha(p)
            row[f'{phase}_identical'] = p.read_bytes() == frozen.read_bytes()
        rows.append(row)
    ok = all(r.get('baseline_identical') and r.get('patched_identical') for r in rows)
    result = {'compared_against': str(FROZEN), 'all_identical': ok, 'rows': rows}
    (EV / 'frozen-cmd-comparison.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    lines = []
    for r in rows:
        lines.append(f"{r['artifact']} baseline_{'identical' if r.get('baseline_identical') else 'DIFFERENT'}")
        lines.append(f" patched_{'identical' if r.get('patched_identical') else 'DIFFERENT'}")
    (EV / 'frozen-cmd-comparison.txt').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'all_identical': ok, 'files': len(rows)}))
    return 0 if ok else 2


if __name__ == '__main__':
    sys.exit(main())
