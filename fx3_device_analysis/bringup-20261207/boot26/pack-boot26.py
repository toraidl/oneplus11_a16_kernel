#!/usr/bin/env python3
"""Pack and offline-validate boot-integrated-26-enforcing.img (boot-25r2 with fx3sel.permissive=0 for SELinux Enforcing)."""
import hashlib
import json
from pathlib import Path
import runpy

OUT = Path(__file__).resolve().parent
BRINGUP = OUT.parent
F = BRINGUP.parent
BASE = BRINGUP / 'boot25/boot-integrated-25-allinone.img'
IMAGE = OUT / 'boot-integrated-26-enforcing.img'

BASE_SHA = '12df6d2e9f385f1b321226993fb2db7e8e3d5089aa8592d97bf771e58ce98121'
CAP = 100_663_296
PAGE = 4096

HELPER = runpy.run_path(str(F / 'review-integrated-20261206/impl-probefix3/pack-integrated-probefix3.py'))
boot_parts, need = HELPER['boot_parts'], HELPER['need']


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = BASE.read_bytes()
    need(sha(baseline) == BASE_SHA, 'boot-25r2 baseline digest mismatch')

    out_buf = bytearray(baseline)
    raw_cmd = bytes(out_buf[64:64 + 512])
    need(b'fx3sel.permissive=1' in raw_cmd, 'fx3sel.permissive=1 not found in cmdline')
    new_raw = raw_cmd.replace(b'fx3sel.permissive=1', b'fx3sel.permissive=0', 1)
    need(len(new_raw) == 512, 'cmdline length changed')
    out_buf[64:64 + 512] = new_raw

    out_bytes = bytes(out_buf)
    base_p = boot_parts(baseline)
    final_p = boot_parts(out_bytes)
    readback_cmd = out_bytes[64:64 + 512].split(b'\x00', 1)[0].decode('ascii')

    gates = {
        'baseline_sha': sha(baseline) == BASE_SHA,
        'kernel_identical': final_p['kernel'] == base_p['kernel'],
        'ramdisk_identical': final_p['ramdisk'] == base_p['ramdisk'],
        'dtb_identical': final_p['dtb'] == base_p['dtb'],
        'permissive_disabled': 'fx3sel.permissive=0' in readback_cmd and 'fx3sel.permissive=1' not in readback_cmd,
        'lazy_label_preserved': 'fx3sel.lazy_label=1' in readback_cmd,
        'size_identical': len(out_bytes) == len(baseline),
        'size_under_cap': len(out_bytes) <= CAP,
    }
    passed = all(gates.values())
    need(passed, f'gates failed: {gates}')

    IMAGE.write_bytes(out_bytes)
    validation = {
        'pass': passed,
        'gates': gates,
        'image': IMAGE.name,
        'size_bytes': len(out_bytes),
        'headroom_bytes': CAP - len(out_bytes),
        'sha256': sha(out_bytes),
        'cmdline': readback_cmd,
    }
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
    (OUT / 'SHA256SUMS').write_text(
        f"{sha(out_bytes)}  {IMAGE.name}\n"
        f"{sha((OUT / 'validation.json').read_bytes())}  validation.json\n"
        f"{sha(Path(__file__).read_bytes())}  pack-boot26.py\n"
    )
    print(json.dumps(validation, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
