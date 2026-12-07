#!/usr/bin/env python3
"""Offline verification for the boot-38 msm_drm.ko module.

Checks:
  * vermagic / name / depends exactly as boot-37;
  * exported symbol names and __crc_* values exactly as boot-37;
  * imported symbol set and __versions CRCs exactly as boot-37;
  * every undefined symbol and version CRC is provided by kernel + ramdisk +
    all-exports;
  * the brightness fallback and DMS pre-switch code is actually compiled in;
  * no debug sections, __cfi_check present.

Writes work/module-verify.json and prints a short summary.
"""
from __future__ import annotations

import io
import json
import struct
import subprocess
from pathlib import Path

from elftools.elf.elffile import ELFFile

IMPL = Path(__file__).resolve().parent
WORK = IMPL / 'work'
OUT = IMPL / 'out/msm_drm.ko'
BOOT37 = WORK / 'boot37-msm_drm-reference.ko'
ROOT = Path('/home/bruce/kernel_build')
BRINGUP = ROOT / 'fx3_device_analysis/bringup-20261207'
KERNEL_OUT = ROOT / '.kernel-sources/e5d9-v8-kernel-out'
EXPORTS = [
    KERNEL_OUT / 'Module.symvers',
    BRINGUP / 'ramdisk-exports.symvers',
    BRINGUP / 'all-exports.symvers',
]
EXPECTED_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
EXPECTED_DEPENDS = 'qcom_iommu_util,mem_buf_dev,pinctrl-msm,qcom-scm,device_info,boot_mode'
BOOT37_SHA = '0b0c6de8ce6ee7d888ad263c866ab8190fff995f7007b7ee6656e86bab8833c8'


def sha(blob: bytes) -> str:
    import hashlib
    return hashlib.sha256(blob).hexdigest()


def need(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit(f'FAIL: {message}')


def read_symvers(paths: list[Path]) -> dict[str, set[int]]:
    result: dict[str, set[int]] = {}
    for path in paths:
        for line in path.read_text().splitlines():
            fields = line.split()
            if len(fields) < 3:
                continue
            result.setdefault(fields[1], set()).add(int(fields[0], 16))
    return result


def elf(blob: bytes) -> dict:
    with io.BytesIO(blob) as stream:
        elf_file = ELFFile(stream)
        modinfo: dict[str, str] = {}
        for entry in elf_file.get_section_by_name('.modinfo').data().split(b'\0'):
            if b'=' in entry:
                key, value = entry.split(b'=', 1)
                modinfo[key.decode(errors='replace')] = value.decode(errors='replace')
        symtab = elf_file.get_section_by_name('.symtab')
        need(symtab is not None, 'no .symtab')
        defined = {s.name for s in symtab.iter_symbols() if s.name and s['st_shndx'] != 'SHN_UNDEF'}
        undefined = {s.name for s in symtab.iter_symbols() if s.name and s['st_shndx'] == 'SHN_UNDEF'}
        export_names = {
            item.decode(errors='replace')
            for item in elf_file.get_section_by_name('__ksymtab_strings').data().split(b'\0')
            if item
        }
        export_crcs: dict[str, int] = {}
        for symbol in symtab.iter_symbols():
            if symbol.name.startswith('__crc_'):
                export_crcs[symbol.name[6:]] = int(symbol['st_value']) & 0xFFFFFFFF
        versions_section = elf_file.get_section_by_name('__versions')
        raw_versions = versions_section.data()
        versions: dict[str, int] = {}
        for offset in range(0, len(raw_versions), 64):
            crc = struct.unpack_from('<Q', raw_versions, offset)[0] & 0xFFFFFFFF
            name = raw_versions[offset + 8 : offset + 64].split(b'\0', 1)[0].decode()
            if name:
                versions[name] = crc
        debug_sections = {
            section.name for section in elf_file.iter_sections() if section.name.startswith('.debug')
        }
        return {
            'modinfo': modinfo,
            'defined': defined,
            'undefined': undefined,
            'export_names': export_names,
            'export_crcs': export_crcs,
            'versions': versions,
            'debug_sections': debug_sections,
        }


def module_symvers(path: Path) -> dict[str, int]:
    result: dict[str, int] = {}
    for line in path.read_text().splitlines():
        fields = line.split()
        if len(fields) < 4 or Path(fields[2]).name != 'msm_drm':
            continue
        result[fields[1]] = int(fields[0], 16)
    return result


def main() -> int:
    need(OUT.is_file(), f'missing {OUT}')
    need(BOOT37.is_file(), f'missing boot-37 reference {BOOT37}')
    new = OUT.read_bytes()
    old = BOOT37.read_bytes()
    need(sha(old) == BOOT37_SHA, 'boot-37 reference hash changed')
    new_info = elf(new)
    old_info = elf(old)
    new_sha = sha(new)

    available = read_symvers(EXPORTS)
    unresolved = sorted(s for s in new_info['undefined'] if s not in available)
    missing_versions = sorted(s for s in new_info['versions'] if s not in available)
    crc_mismatches = sorted(
        (s, new_info['versions'][s], sorted(available[s]))
        for s in new_info['versions']
        if s in available and new_info['versions'][s] not in available[s]
    )

    new_symvers = module_symvers(WORK / 'candidate.Module.symvers')
    symvers_match_module = (
        set(new_symvers) == new_info['export_names']
        and new_symvers == new_info['export_crcs']
    )

    strings = new
    brightness_strings = {
        'qcom_default': count_bytes(strings, b'qcom,mdss-brightness-default-level'),
        'qcom_normal_max': count_bytes(strings, b'qcom,mdss-brightness-normal-max-level'),
        'qcom_fallback_log': count_bytes(strings, b'oplus brightness-default-level undefined, using qcom value'),
        'fallback_log': count_bytes(strings, b'oplus/qcom brightness-default-level undefined'),
    }
    preswitch_strings = {
        'dms_preswitch_log': count_bytes(strings, b'ADFR DMS pre-switch'),
        'send_preswitch_log': count_bytes(strings, b'send pre-switch command'),
        'sync_te_log': count_bytes(strings, b'sync te before pre-switch'),
        'cmd_name': count_bytes(strings, b'qcom,mdss-dsi-adfr-pre-switch-command'),
    }

    gates = {
        'module_present': OUT.is_file(),
        'module_stripped': not new_info['debug_sections'],
        'cfi_check': '__cfi_check' in new_info['defined'],
        'vermagic_matches_boot37': new_info['modinfo'].get('vermagic') == EXPECTED_VERMAGIC,
        'depends_matches_boot37': new_info['modinfo'].get('depends') == EXPECTED_DEPENDS,
        'module_name': new_info['modinfo'].get('name') == 'msm_drm',
        'export_names_match_boot37': new_info['export_names'] == old_info['export_names'],
        'export_crcs_match_boot37': new_info['export_crcs'] == old_info['export_crcs'],
        'version_imports_match_boot37': new_info['versions'] == old_info['versions'],
        'undefined_symbols_match_boot37': new_info['undefined'] == old_info['undefined'],
        'candidate_symvers_match_module': symvers_match_module,
        'zero_unresolved_symbols': not unresolved,
        'zero_crc_mismatches': not crc_mismatches,
        'brightness_qcom_fallbacks_compiled': all(brightness_strings.values()),
        'preswitch_dms_paths_compiled': all(preswitch_strings.values()),
    }
    passed = all(gates.values())
    report = {
        'pass': passed,
        'gates': gates,
        'module': {
            'path': str(OUT),
            'sha256': new_sha,
            'size_bytes': len(new),
            'vermagic': new_info['modinfo'].get('vermagic'),
            'depends': new_info['modinfo'].get('depends'),
            'exports': len(new_info['export_names']),
            'undefined_symbols': len(new_info['undefined']),
            'version_imports': len(new_info['versions']),
            'debug_sections': sorted(new_info['debug_sections']),
        },
        'boot37_reference': {
            'path': str(BOOT37),
            'sha256': sha(old),
            'size_bytes': len(old),
            'exports': len(old_info['export_names']),
            'version_imports': len(old_info['versions']),
        },
        'abi': {
            'export_names_equal': new_info['export_names'] == old_info['export_names'],
            'export_crcs_equal': new_info['export_crcs'] == old_info['export_crcs'],
            'version_imports_equal': new_info['versions'] == old_info['versions'],
            'undefined_symbols_equal': new_info['undefined'] == old_info['undefined'],
        },
        'resolution': {
            'unresolved_symbols': unresolved,
            'missing_versions': missing_versions,
            'crc_mismatches': crc_mismatches,
        },
        'brightness_strings': brightness_strings,
        'preswitch_strings': preswitch_strings,
        'module_symvers': {
            'path': str(WORK / 'candidate.Module.symvers'),
            'entries': len(new_symvers),
            'matches_module_export_table': symvers_match_module,
        },
        'size_delta_vs_boot37': len(new) - len(old),
    }
    (WORK / 'module-verify.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


def count_bytes(blob: bytes, needle: bytes) -> int:
    return blob.count(needle)


if __name__ == '__main__':
    raise SystemExit(main())
