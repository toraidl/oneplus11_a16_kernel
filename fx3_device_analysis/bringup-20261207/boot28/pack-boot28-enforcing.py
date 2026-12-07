#!/usr/bin/env python3
"""Pack and offline-validate boot-integrated-28-enforcing.img on top of boot-27-enforcing.img:
  - Replaces ONLY lib/modules/5.15/pinctrl-spmi-gpio.ko with volkey-irq-fix/out/pinctrl-spmi-gpio.ko
    (disposes legacy 4.19 pre-mapped parent IRQs in pmic_arb->domain->revmap_tree before
    gpiochip_add_data() so PM8150 GPIO6/7 volume key IRQs 402/403 deliver cleanly).
  - Keeps kernel, DTB, cmdline (fx3sel.permissive=0), bootconfig footer, and all other ramdisk
    entries bit-for-bit identical to boot-27-enforcing.img.
"""
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess

OUT = Path(__file__).resolve().parent
BRINGUP = OUT.parent
F = BRINGUP.parent
BASE = BRINGUP / 'enforcing-fix/boot-integrated-27-enforcing.img'
IMAGE = OUT / 'boot-integrated-28-enforcing.img'

BASE_SHA = '5068085ca161e21550077a8543cfab6aca0424485df492491b868ba6680f984e'
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
NEW_KO = BRINGUP / 'volkey-irq-fix/out/pinctrl-spmi-gpio.ko'
NEW_KO_SHA = '23b18b4cfcbae406b994b5092840ceb7fe394178fbbf8d82f642c051e34136a9'
TARGET_ENTRY = b'lib/modules/5.15/pinctrl-spmi-gpio.ko'
CAP = 100_663_296
PAGE = 4096

HELPER = runpy.run_path(str(F / 'review-integrated-20261206/impl-probefix3/pack-integrated-probefix3.py'))
boot_parts, split_footer, parse_cpio, cpio_record, need = (
    HELPER[k] for k in ('boot_parts', 'split_footer', 'parse_cpio', 'cpio_record', 'need')
)


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def pad(blob: bytes, alignment: int) -> bytes:
    return blob + bytes(-len(blob) % alignment)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = BASE.read_bytes()
    need(sha(baseline) == BASE_SHA, 'boot-27-enforcing baseline digest mismatch')
    base = boot_parts(baseline)
    need(sha(base['kernel']) == KERNEL_SHA, 'kernel digest mismatch')

    new_blob = NEW_KO.read_bytes()
    need(sha(new_blob) == NEW_KO_SHA, 'pinctrl-spmi-gpio.ko digest mismatch')

    gz_part, footer = split_footer(base['ramdisk'])
    entries = parse_cpio(gzip.decompress(gz_part))

    replaced = False
    out_cpio = bytearray()
    for name, fields, data, record in entries:
        if name == TARGET_ENTRY:
            out_cpio.extend(cpio_record(fields, name, new_blob))
            replaced = True
        else:
            out_cpio.extend(record)
    need(replaced, f'missing {TARGET_ENTRY!r} in boot-27 ramdisk')

    ramdisk = pad(subprocess.check_output(['gzip', '-9', '-n', '-c'], input=bytes(out_cpio)), 4) + footer
    header = bytearray(baseline[:PAGE])
    struct.pack_into('<I', header, 16, len(ramdisk))
    out_bytes = bytes(header) + pad(base['kernel'], PAGE) + pad(ramdisk, PAGE) + pad(base['dtb'], PAGE)

    # Readback verification
    final = boot_parts(out_bytes)
    f_gz, f_footer = split_footer(final['ramdisk'])
    f_entries = parse_cpio(gzip.decompress(f_gz))
    f_map = {n: d for n, _, d, _ in f_entries}
    b_map = {n: d for n, _, d, _ in entries}
    readback_cmd = out_bytes[64:64 + 512].split(b'\x00', 1)[0].decode('ascii')
    diff_keys = sorted(k for k in set(f_map) | set(b_map) if f_map.get(k) != b_map.get(k))

    gates = {
        'baseline_sha': sha(baseline) == BASE_SHA,
        'kernel_identical': sha(final['kernel']) == KERNEL_SHA and final['kernel'] == base['kernel'],
        'dtb_identical': final['dtb'] == base['dtb'],
        'bootconfig_footer_identical': f_footer == footer,
        'cmdline_enforcing': 'fx3sel.permissive=0' in readback_cmd and 'fx3sel.lazy_label=1' in readback_cmd,
        'only_pinctrl_spmi_gpio_changed': diff_keys == [TARGET_ENTRY],
        'new_ko_sha_exact': sha(f_map[TARGET_ENTRY]) == NEW_KO_SHA,
        'new_ko_has_dispose_log': b'legacy pre-mapped parent IRQ' in f_map[TARGET_ENTRY],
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
        'replaced_entry': TARGET_ENTRY.decode(),
        'replaced_sha256': sha(f_map[TARGET_ENTRY]),
    }
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
    (OUT / 'SHA256SUMS').write_text(
        f"{sha(out_bytes)}  {IMAGE.name}\n"
        f"{sha((OUT / 'validation.json').read_bytes())}  validation.json\n"
        f"{sha(Path(__file__).read_bytes())}  pack-boot28-enforcing.py\n"
    )
    print(json.dumps(validation, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
