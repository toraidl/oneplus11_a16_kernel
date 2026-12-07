#!/usr/bin/env python3
"""Offline verification of pinctrl-spmi-gpio.ko for OPPO Find X3 (5.15.197-o-g5f6c469e916c-dirty)."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

IMPL = Path(__file__).resolve().parent
ROOT = IMPL.parents[2]
KO = IMPL / 'out/pinctrl-spmi-gpio.ko'
SYMVERS = ROOT / '.kernel-sources/e5d9-v8-kernel-out/Module.symvers'
LLVM_NM = ROOT / 'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-nm'
LLVM_OBJCOPY = ROOT / 'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-objcopy'

EXPECTED_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'


def parse_symvers(path: Path) -> dict[str, int]:
    out = {}
    for line in path.read_text().splitlines():
        parts = line.split('\t')
        if len(parts) >= 2:
            out[parts[1]] = int(parts[0], 16)
    return out


def parse_versions_section(ko: Path) -> dict[str, int]:
    tmp = IMPL / 'work/versions.bin'
    subprocess.run(
        [str(LLVM_OBJCOPY), '--dump-section', f'__versions={tmp}', str(ko), '/dev/null'],
        check=True,
    )
    raw = tmp.read_bytes()
    assert len(raw) % 64 == 0, f'unexpected __versions size {len(raw)}'
    out = {}
    for off in range(0, len(raw), 64):
        crc = struct.unpack_from('<Q', raw, off)[0]
        name = raw[off + 8:off + 64].split(b'\x00', 1)[0].decode('ascii')
        if name:
            out[name] = crc
    return out


def main() -> int:
    symvers = parse_symvers(SYMVERS)
    modinfo_out = subprocess.check_output(['modinfo', str(KO)], text=True)
    vermagic = None
    aliases = []
    for line in modinfo_out.splitlines():
        if line.startswith('vermagic:'):
            vermagic = line.split(':', 1)[1].strip()
        elif line.startswith('alias:'):
            aliases.append(line.split(':', 1)[1].strip())

    nm_out = subprocess.check_output([str(LLVM_NM), str(KO)], text=True)
    defined = set()
    undefined = set()
    for line in nm_out.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] == 'U':
            undefined.add(parts[1])
        elif len(parts) >= 3:
            defined.add(parts[2])

    versions = parse_versions_section(KO)

    unresolved = sorted(s for s in undefined if s not in symvers)
    crc_mismatches = []
    for name, crc in sorted(versions.items()):
        exp = symvers.get(name)
        if exp is None:
            crc_mismatches.append({'symbol': name, 'ko_crc': hex(crc), 'kernel_crc': None})
        elif exp != crc:
            crc_mismatches.append({'symbol': name, 'ko_crc': hex(crc), 'kernel_crc': hex(exp)})

    checks = {
        'vermagic_match': vermagic == EXPECTED_VERMAGIC,
        'cfi_check_present': '__cfi_check' in defined,
        'generic_spmi_gpio_alias': 'of:N*T*Cqcom,spmi-gpio' in aliases,
        'irq_dispose_mapping_imported': 'irq_dispose_mapping' in undefined and 'irq_dispose_mapping' in versions,
        'irq_get_irq_data_imported': 'irq_get_irq_data' in undefined and 'irq_get_irq_data' in versions,
        'unresolved_count': len(unresolved),
        'crc_mismatch_count': len(crc_mismatches),
    }
    passed = (
        checks['vermagic_match']
        and checks['cfi_check_present']
        and checks['generic_spmi_gpio_alias']
        and checks['irq_dispose_mapping_imported']
        and checks['irq_get_irq_data_imported']
        and checks['unresolved_count'] == 0
        and checks['crc_mismatch_count'] == 0
    )

    report = {
        'module': str(KO),
        'size_bytes': KO.stat().st_size,
        'sha256': hashlib.sha256(KO.read_bytes()).hexdigest(),
        'vermagic': vermagic,
        'expected_vermagic': EXPECTED_VERMAGIC,
        'undefined_symbol_count': len(undefined),
        'modversions_count': len(versions),
        'unresolved_symbols': unresolved,
        'crc_mismatches': crc_mismatches,
        'checks': checks,
        'passed': passed,
    }
    (IMPL / 'validation.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
