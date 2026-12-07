#!/usr/bin/env python3
"""Pack and offline-validate boot-integrated-34-kgsl-enforcing.img on top of
boot-33-enforcing.img.

Change set: replace exactly one ramdisk entry,
lib/modules/5.15/msm_kgsl.ko, with the kgsl_devfreq_target() ceil-match build
from bringup-20261207/kgsl-devfreq-fix/out/msm_kgsl.ko.

Everything else (kernel, all other ramdisk entries, DTB, cmdline, bootconfig
footer) must stay byte-identical to boot-33.
"""
import gzip
import hashlib
import json
import struct
import subprocess
from pathlib import Path
import runpy

OUT = Path(__file__).resolve().parent
BRINGUP = OUT.parent
F = BRINGUP.parent

BASE = BRINGUP / 'boot33/boot-integrated-33-enforcing.img'
IMAGE = OUT / 'boot-integrated-34-kgsl-enforcing.img'
NEW_KO = BRINGUP / 'kgsl-devfreq-fix/out/msm_kgsl.ko'
TARGET = b'lib/modules/5.15/msm_kgsl.ko'

BASE_SHA = '39e1407b17d374ac5f5b859133499809b14af7a289ebef6bf11a246346cba86f'
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
KO_SHA = '9a76ee408701edc9147c17e84a2928dadcb598c30de592449470eff264d33603'
KO_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
CAP = 100_663_296
PAGE = 4096

HELPER = runpy.run_path(str(F / 'review-integrated-20261206/impl-probefix3/pack-integrated-probefix3.py'))
boot_parts, need = HELPER['boot_parts'], HELPER['need']
parse_cpio, cpio_record = HELPER['parse_cpio'], HELPER['cpio_record']
split_footer = HELPER['split_footer']


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def pad(blob: bytes, alignment: int) -> bytes:
    return blob + bytes(-len(blob) % alignment)


def modinfo_field(path: Path, field: str) -> str:
    text = subprocess.check_output(['modinfo', '-F', field, str(path)], text=True)
    return text.strip()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = BASE.read_bytes()
    need(sha(baseline) == BASE_SHA, 'boot-33 baseline digest mismatch')
    base = boot_parts(baseline)
    need(sha(base['kernel']) == KERNEL_SHA, 'kernel digest mismatch')
    need(base['_sizes']['second'] == 0 and base['second'] == b'', 'unexpected second stage')
    need(base['_sizes']['recovery_dtbo'] == 0 and base['recovery_dtbo'] == b'', 'unexpected recovery dtbo')

    # Baseline module readback: prove the entry we are about to replace is the
    # known shipping build, so the delta is exactly "stock -> ceil-match fix".
    compressed, footer = split_footer(base['ramdisk'])
    raw = gzip.decompress(compressed)
    entries = parse_cpio(raw)
    old_map = {name: (fields, data) for name, fields, data, _rec in entries}
    need(TARGET in old_map, 'kgsl entry missing from baseline ramdisk')
    old_fields, old_ko = old_map[TARGET]
    need(sha(old_ko) == 'a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b',
         'baseline ramdisk does not carry the expected shipping kgsl build')

    new_ko = NEW_KO.read_bytes()
    need(sha(new_ko) == KO_SHA, 'candidate kgsl digest mismatch')
    need(modinfo_field(NEW_KO, 'vermagic') == KO_VERMAGIC, 'candidate vermagic mismatch')
    need(modinfo_field(NEW_KO, 'name') == 'msm_kgsl', 'candidate module name mismatch')

    rebuilt = []
    replaced = 0
    for name, fields, data, _rec in entries:
        if name == TARGET:
            fields = old_fields
            data = new_ko
            replaced += 1
        rebuilt.append(cpio_record(fields, name, data))
    need(replaced == 1, f'expected 1 replacement, got {replaced}')

    raw_new = b''.join(rebuilt)
    gzip_member = subprocess.check_output(['gzip', '-9', '-n', '-c'], input=raw_new)
    ramdisk_new = gzip_member + footer

    header = bytearray(baseline[:PAGE])
    struct.pack_into('<I', header, 16, len(ramdisk_new))
    out_bytes = bytes(header) + pad(base['kernel'], PAGE) + pad(ramdisk_new, PAGE) + pad(base['dtb'], PAGE)

    final = boot_parts(out_bytes)
    readback_cmd = out_bytes[64:64 + 512].split(b'\x00', 1)[0].decode('ascii')
    final_compressed, final_footer = split_footer(final['ramdisk'])
    need(final_footer == footer, 'bootconfig footer changed')
    final_map = {name: (fields, data) for name, fields, data, _rec in parse_cpio(gzip.decompress(final_compressed))}

    changed = sorted(n for n in set(old_map) | set(final_map)
                     if n not in old_map or n not in final_map or old_map[n][1] != final_map[n][1])

    gates = {
        'baseline_sha': sha(baseline) == BASE_SHA,
        'kernel_identical': final['kernel'] == base['kernel'] and sha(final['kernel']) == KERNEL_SHA,
        'dtb_identical': final['dtb'] == base['dtb'],
        'ramdisk_footer_identical': final_footer == footer,
        'only_msm_kgsl_changed': changed == [TARGET],
        'kgsl_readback_sha': sha(final_map[TARGET][1]) == KO_SHA,
        'kgsl_vermagic': modinfo_field(NEW_KO, 'vermagic') == KO_VERMAGIC,
        'cmdline_enforcing': 'fx3sel.permissive=0' in readback_cmd and 'fx3sel.lazy_label=1' in readback_cmd,
        'size_under_cap': len(out_bytes) <= CAP,
        'ramdisk_growth_ok': len(ramdisk_new) - len(base['ramdisk']) < 2_000_000,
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
        'cpio_entries': len(final_map),
        'cpio_changed_entries': [n.decode() for n in changed],
        'baseline_kgsl_sha256': sha(old_ko),
        'candidate_kgsl_sha256': sha(new_ko),
        'ramdisk_bytes_before': len(base['ramdisk']),
        'ramdisk_bytes_after': len(ramdisk_new),
        'cpio_uncompressed_before': len(raw),
        'cpio_uncompressed_after': len(raw_new),
    }
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
    (OUT / 'SHA256SUMS').write_text(
        f"{sha(out_bytes)}  {IMAGE.name}\n"
        f"{sha((OUT / 'validation.json').read_bytes())}  validation.json\n"
        f"{sha(Path(__file__).read_bytes())}  pack-boot34-kgsl.py\n"
    )
    print(json.dumps(validation, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
