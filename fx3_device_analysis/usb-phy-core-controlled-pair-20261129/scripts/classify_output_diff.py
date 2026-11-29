#!/usr/bin/env python3
"""Classify every baseline-vs-patched changed output for the controlled pair.

Reads evidence/baseline-vs-patched-controlled-diff.json (produced by
compare_controlled_builds.py) and writes evidence/output-diff-classification.json
with one entry per changed output: classification, whether it is explained, and
the concrete evidence used.

No build or device operation is performed.
"""
import json
import sys
from pathlib import Path

TASK = Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129')
EV = TASK / 'evidence'

# class -> (explained, one-line reason)
CLASSES = {
    'intended-patched-compilation-unit': (
        True, 'the single reviewed source change (drivers/usb/phy/phy.c) compiled into its own object'),
    'aggregate-archive-containing-phy.o': (
        True, 'ar archive whose member set includes the changed phy.o; archive bytes change only through that member'),
    'final-link-output': (
        True, 'product of the final LTO link; changes only through phy.o, its new read-only data and derived BTF'),
    'generated-kallsyms-or-link-intermediate': (
        True, 'kbuild/link generated intermediate rebuilt from the changed vmlinux (address and kallsyms name-table shifts)'),
    'generated-btf-link-output': (
        True, 'BTF carriage object; delta is the 3 additive anonymous BTF types emitted for the patch'),
    'generated-module-container-metadata': (
        False, 'module .ko container metadata: module code/data/modinfo/__versions and imports are unchanged, '
               'but the recorded baseline container size/hash is not reproducible from the preserved baseline inputs'),
}

RULES = {
    'drivers/usb/phy/phy.o': 'intended-patched-compilation-unit',
    'drivers/built-in.a': 'aggregate-archive-containing-phy.o',
    'drivers/usb/built-in.a': 'aggregate-archive-containing-phy.o',
    'drivers/usb/phy/built-in.a': 'aggregate-archive-containing-phy.o',
    'arch/arm64/boot/Image': 'final-link-output',
    'vmlinux': 'final-link-output',
    'vmlinux.o': 'final-link-output',
    'System.map': 'final-link-output',
    '.tmp_System.map': 'final-link-output',
    '.btf.vmlinux.bin.o': 'generated-btf-link-output',
    '.tmp_vmlinux.btf': 'generated-kallsyms-or-link-intermediate',
    '.tmp_vmlinux.kallsyms1': 'generated-kallsyms-or-link-intermediate',
    '.tmp_vmlinux.kallsyms1.S': 'generated-kallsyms-or-link-intermediate',
    '.tmp_vmlinux.kallsyms1.o': 'generated-kallsyms-or-link-intermediate',
    '.tmp_vmlinux.kallsyms2': 'generated-kallsyms-or-link-intermediate',
    '.tmp_vmlinux.kallsyms2.S': 'generated-kallsyms-or-link-intermediate',
    '.tmp_vmlinux.kallsyms2.o': 'generated-kallsyms-or-link-intermediate',
    'drivers/block/zram/zram.ko': 'generated-module-container-metadata',
    'mm/zsmalloc.ko': 'generated-module-container-metadata',
}

EVIDENCE = {
    'drivers/usb/phy/phy.o': [
        'input diff: only modified input is drivers/usb/phy/phy.c '
        '(ec12426e... -> c5a0cd48...)',
        'phy.o 205028 -> 207280 bytes; usb_add_extcon +260 bytes in bloat-o-meter',
    ],
    'arch/arm64/boot/Image': [
        'objcopy of vmlinux; Image size unchanged at 41875968; sha 40cf3d9b... -> 5e97d120...',
        'kernel bloat-o-meter: add/remove 3/5, grow/shrink 3/4, up/down 484/-332',
    ],
    'vmlinux': [
        'section sizes: only .BTF +72, .debug_* metadata, .symtab -48, .strtab -40 differ; no code section size delta',
    ],
    'vmlinux.o': [
        '.text.usb_add_extcon +260, .text.__cfi_check -16, new .rodata.usb_add_extcon.charger_cables, '
        '.rodata.str1.1 +18, .rela.text.usb_add_extcon +264, .rela.rodata.usb_add_extcon.charger_cables (+336 rela.debug_info etc. metadata)',
    ],
    'System.map': [
        'unique symbol-name delta: +usb_add_extcon.charger_cables (patch static data) and LLD CortexA53 '
        'erratum thunk pseudo-symbols whose names embed their address (4 -> 3); 120272 common symbols only changed address',
    ],
    '.tmp_vmlinux.kallsyms1.o': ['assembled kallsyms data; kallsyms_names table -40 bytes from symbol-name changes'],
    '.tmp_vmlinux.kallsyms2.o': ['assembled kallsyms data; kallsyms_names table -40 bytes from symbol-name changes'],
    '.btf.vmlinux.bin.o': ['vmlinux BTF: 91522 -> 91525 types; exactly 3 additive anonymous types '
                           '(STRUCT size=16 vlen=2 inserted at id 29999, plus ARRAY nr_elems=4 and CONST); no signature removals'],
    'drivers/block/zram/zram.ko': [
        'zram.o and zram.lto.o hashes identical baseline vs patched',
        '.text, .rodata, .modinfo, __versions byte-identical to the frozen reference .ko',
        'module BTF: 53 types, all raw signatures identical, every type id shifted by exactly +3 (the 3 added base types)',
        '.symtab delta is only $d.N debug symbol offsets; 94 imports match patched Module.symvers (0 mismatches)',
        'not included in either boot package',
        'CAVEAT: recorded baseline size/hash (665896/8e33c622...) is 40 bytes smaller than the value reproduced from the '
        'preserved baseline inputs with the exact pahole invocation that reproduces both the frozen and patched .ko '
        'byte-for-byte (665936/10686b8d...); baseline .ko bytes were not preserved, so this metadata delta is not '
        'section-attributable',
    ],
    'mm/zsmalloc.ko': [
        'zsmalloc.o and zsmalloc.lto.o hashes identical baseline vs patched',
        '.text, .rodata, .modinfo, __versions byte-identical to the frozen reference .ko',
        'module BTF: 58 types, all raw signatures identical, every type id shifted by exactly +3 (the 3 added base types)',
        '.symtab delta is only $d.N debug symbol offsets; 57 imports match patched Module.symvers (0 mismatches)',
        'not included in either boot package',
        'CAVEAT: recorded baseline size/hash (707912/1961853e...) is 40 bytes smaller than the reproduced value '
        '(707952/a32de4b0...); same limitation as zram.ko',
    ],
}


def main() -> int:
    diff = json.loads((EV / 'baseline-vs-patched-controlled-diff.json').read_text())
    rows = []
    unexplained = []
    for item in diff['changed_outputs']:
        path = item['path']
        cls = RULES.get(path, 'UNCLASSIFIED')
        explained, reason = CLASSES.get(cls, (False, 'no rule'))
        if cls == 'UNCLASSIFIED' or not explained:
            unexplained.append(path)
        rows.append({
            'path': path,
            'classification': cls,
            'explained': explained,
            'reason': reason,
            'baseline_sha256': item['baseline_sha256'],
            'patched_sha256': item['patched_sha256'],
            'baseline_size': item['baseline_size'],
            'patched_size': item['patched_size'],
            'evidence': EVIDENCE.get(path, []),
        })
    result = {
        'source': str(EV / 'baseline-vs-patched-controlled-diff.json'),
        'changed_output_count': len(rows),
        'counts_by_class': {c: sum(1 for r in rows if r['classification'] == c) for c in sorted({r['classification'] for r in rows})},
        'unclassified_or_unexplained': unexplained,
        'input_delta': diff['modified_inputs'],
        'critical_artifacts_unchanged': [k for k, v in diff['critical_artifacts'].items() if v['identical']],
        'classification': rows,
    }
    (EV / 'output-diff-classification.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'changed': len(rows), 'unexplained': unexplained,
                      'counts': result['counts_by_class']}, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
