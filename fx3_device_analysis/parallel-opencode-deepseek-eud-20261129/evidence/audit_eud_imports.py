#!/usr/bin/env python3
"""Read-only import/CRC audit for the exact dist eud.ko.

Reuses the same Module.symvers and Image hashes frozen by the
hsphy-dpdm-smb5-20261129 candidate, but writes only inside this directory.
"""
import hashlib
import json
import subprocess
from pathlib import Path

BASE = Path('/home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input')
OUT = Path(__file__).resolve().parent
EXPECTED_IMAGE = "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d"
EXPECTED_KERNEL_SYMVERS = "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f"
EXPECTED_PEER_SYMVERS = "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def parse_symvers(p):
    out = {}
    for line in p.read_text(errors="replace").splitlines():
        f = line.split("\t")
        if len(f) < 3 or not f[0].startswith("0x"):
            continue
        out[f[1]] = int(f[0], 16)
    return out


def main():
    kernel_bytes = (BASE / 'abi/kernel-Module.symvers').read_bytes()
    peer_bytes = (BASE / 'abi/peer-Module.symvers').read_bytes()
    assert sha(kernel_bytes) == EXPECTED_KERNEL_SYMVERS
    assert sha(peer_bytes) == EXPECTED_PEER_SYMVERS
    image = (BASE / 'mask-baseline/kernel.Image').read_bytes()
    assert sha(image) == EXPECTED_IMAGE

    kernel = parse_symvers(BASE / 'abi/kernel-Module.symvers')
    peer = parse_symvers(BASE / 'abi/peer-Module.symvers')

    rows = []
    for name in ['eud.ko', 'qcom-scm.ko']:
        src = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist') / name
        blob = src.read_bytes()
        tmp = OUT / ('.modversions-' + name)
        tmp.write_bytes(blob)
        r = subprocess.run(['modprobe', '--show-modversions', str(tmp)],
                           capture_output=True, text=True, check=False)
        tmp.unlink()
        if r.returncode:
            raise SystemExit(r.stderr)
        imports = []
        for line in r.stdout.splitlines():
            f = line.split()
            if len(f) >= 2 and f[0].startswith("0x"):
                imports.append((f[1], int(f[0], 16)))
        mismatch, untracked, kern, per = [], [], 0, 0
        for sym, crc in imports:
            if sym in kernel:
                src_name, target = 'kernel', kernel[sym]
                kern += 1
            elif sym in peer:
                src_name, target = 'peer', peer[sym]
                per += 1
            else:
                untracked.append(sym)
                continue
            if crc != target:
                mismatch.append({'symbol': sym, 'source': src_name,
                                 'module_crc': hex(crc), 'target_crc': hex(target)})
        rows.append({
            'module': name,
            'sha256': sha(blob),
            'size': len(blob),
            'imports': len(imports),
            'kernel_imports': kern,
            'peer_imports': per,
            'mismatches': mismatch,
            'untracked': untracked,
            'has_module_layout': any(s == 'module_layout' for s, _ in imports),
        })
    out = {
        'kernel_image_sha256': EXPECTED_IMAGE,
        'kernel_symvers_sha256': EXPECTED_KERNEL_SYMVERS,
        'peer_symvers_sha256': EXPECTED_PEER_SYMVERS,
        'modules': rows,
        'all_import_crcs_match': all(not r['mismatches'] and not r['untracked'] and r['has_module_layout'] for r in rows),
    }
    (OUT / 'eud-abi-audit.json').write_text(json.dumps(out, indent=2, sort_keys=True) + '\n')
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
