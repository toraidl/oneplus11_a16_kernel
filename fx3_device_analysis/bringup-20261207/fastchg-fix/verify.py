#!/usr/bin/env python3
"""Offline verification of fx3_fastchg.ko and optional usbpd.ko for OPPO Find X3."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

IMPL = Path(__file__).resolve().parent
ROOT = IMPL.parents[2]
KERNEL_SYMVERS = ROOT / '.kernel-sources/e5d9-v8-kernel-out/Module.symvers'
ALL_EXPORTS = ROOT / 'fx3_device_analysis/bringup-20261207/all-exports.symvers'
LLVM_NM = ROOT / 'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-nm'
LLVM_OBJCOPY = ROOT / 'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-objcopy'

EXPECTED_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'


def parse_symvers(path: Path) -> dict[str, int]:
    out = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        parts = line.split('\t')
        if len(parts) >= 2:
            out[parts[1]] = int(parts[0], 16)
    return out


def parse_versions_section(ko: Path, tmp: Path) -> dict[str, int]:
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


def verify_ko(ko: Path, symvers: dict[str, int], required_aliases: list[str],
              export_symvers_path: Path | None = None,
              expected_exports: dict[str, int] | None = None) -> dict:
    modinfo_out = subprocess.check_output(['modinfo', str(ko)], text=True)
    vermagic = None
    aliases = []
    for line in modinfo_out.splitlines():
        if line.startswith('vermagic:'):
            vermagic = line.split(':', 1)[1].strip()
        elif line.startswith('alias:'):
            aliases.append(line.split(':', 1)[1].strip())

    nm_out = subprocess.check_output([str(LLVM_NM), str(ko)], text=True)
    defined = set()
    undefined = set()
    for line in nm_out.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] == 'U':
            undefined.add(parts[1])
        elif len(parts) >= 3:
            defined.add(parts[2])

    versions = parse_versions_section(ko, IMPL / f'work/{ko.stem}-versions.bin')
    unresolved = sorted(s for s in undefined if s not in symvers)
    crc_mismatches = []
    for name, crc in sorted(versions.items()):
        exp = symvers.get(name)
        if exp is None:
            crc_mismatches.append({'symbol': name, 'ko_crc': hex(crc), 'provider_crc': None})
        elif exp != crc:
            crc_mismatches.append({'symbol': name, 'ko_crc': hex(crc), 'provider_crc': hex(exp)})

    export_crc_mismatches = []
    if export_symvers_path and expected_exports:
        built_exports = parse_symvers(export_symvers_path)
        for name, exp_crc in sorted(expected_exports.items()):
            got = built_exports.get(name)
            if got != exp_crc:
                export_crc_mismatches.append({
                    'symbol': name,
                    'built_crc': hex(got) if got is not None else None,
                    'expected_crc': hex(exp_crc),
                })

    missing_aliases = [a for a in required_aliases if a not in aliases]
    checks = {
        'vermagic_match': vermagic == EXPECTED_VERMAGIC,
        'cfi_check_present': '__cfi_check' in defined,
        'required_aliases_present': len(missing_aliases) == 0,
        'unresolved_count': len(unresolved),
        'crc_mismatch_count': len(crc_mismatches),
        'export_crc_mismatch_count': len(export_crc_mismatches),
    }
    passed = (
        checks['vermagic_match']
        and checks['cfi_check_present']
        and checks['required_aliases_present']
        and checks['unresolved_count'] == 0
        and checks['crc_mismatch_count'] == 0
        and checks['export_crc_mismatch_count'] == 0
    )
    return {
        'module': str(ko),
        'size_bytes': ko.stat().st_size,
        'sha256': hashlib.sha256(ko.read_bytes()).hexdigest(),
        'vermagic': vermagic,
        'expected_vermagic': EXPECTED_VERMAGIC,
        'aliases': aliases,
        'missing_aliases': missing_aliases,
        'undefined_symbol_count': len(undefined),
        'modversions_count': len(versions),
        'unresolved_symbols': unresolved,
        'crc_mismatches': crc_mismatches,
        'export_crc_mismatches': export_crc_mismatches,
        'checks': checks,
        'passed': passed,
    }


def main() -> int:
    symvers = parse_symvers(KERNEL_SYMVERS)
    peer_symvers = parse_symvers(ALL_EXPORTS)
    for k, v in peer_symvers.items():
        symvers.setdefault(k, v)

    fx3_res = verify_ko(
        IMPL / 'out/fx3_fastchg.ko',
        symvers,
        [
            'of:N*T*Coplus,mp2650-charger',
            'of:N*T*Coplus,da9313-divider',
            'of:N*T*Coplus,rk826-fastcg',
        ],
    )

    usbpd_expected = {
        k: peer_symvers[k]
        for k in ('usbpd_create', 'usbpd_destroy', 'devm_usbpd_get_by_phandle',
                  'usbpd_register_svid', 'usbpd_unregister_svid',
                  'usbpd_get_plug_orientation', 'usbpd_send_svdm',
                  'usbpd_send_vdm', 'usbpd_vdm_in_suspend')
        if k in peer_symvers
    }
    usbpd_res = verify_ko(
        IMPL / 'out/usbpd.ko',
        symvers,
        [],
        export_symvers_path=IMPL / 'usbpd-src/Module.symvers',
        expected_exports=usbpd_expected,
    )

    report = {
        'passed': fx3_res['passed'] and usbpd_res['passed'],
        'modules': {
            'fx3_fastchg': fx3_res,
            'usbpd': usbpd_res,
        },
    }
    (IMPL / 'validation.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
