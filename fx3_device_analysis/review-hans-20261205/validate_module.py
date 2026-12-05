#!/usr/bin/env python3
"""Offline validation of the rebuilt oplus_hans.ko against the target kernel ABI.

Checks:
  * target Module.symvers identity (SHA-256 pin)
  * exact vermagic
  * module name / description / license via modinfo
  * generic-netlink family string "oplus_hans" present in the binary
  * every __versions CRC against the target Module.symvers (module_layout
    special-cased, it is the kernel's own struct-module ABI stamp)
  * every undefined symbol resolved by vmlinux exports; symbols supplied by
    other modules are listed explicitly (expected: none)
  * no CRC conflict with the module cohort shipped in the base boot image
"""
import hashlib
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
MODULE = D / 'out/oplus_hans.ko'
TARGET_OUT = Path('/tmp/e5d9-v8-kernel-out')
BASE_IMG = Path('/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/'
                'kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img')
EXPECTED_SYMVERS_SHA = 'b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f'
EXPECTED_VERMAGIC = ('5.15.197-o-g5f6c469e916c-dirty SMP preempt '
                     'mod_unload modversions aarch64')
EXPECTED_NAME = 'oplus_hans'
EXPECTED_FAMILY = 'oplus_hans'
EXPECTED_LICENSE = 'GPL v2'
PAGE = 4096


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def modinfo(field=None):
    cmd = ['modinfo', str(MODULE)]
    if field:
        cmd = ['modinfo', '-F', field, str(MODULE)]
    return run(*cmd).strip()


def dump_modversions(path):
    out = {}
    for line in run('modprobe', '--dump-modversions', str(path)).splitlines():
        parts = line.split('\t')
        if len(parts) == 2:
            out[parts[1]] = parts[0].lower()
    return out


def read_symvers(path):
    exports = {}
    for line in path.read_text().splitlines():
        f = line.split('\t')
        if len(f) >= 4:
            exports[f[1]] = {'crc': f[0].lower(), 'module': f[2], 'export': f[3]}
    return exports


def base_image_modules(image):
    """Return {cpio name: bytes} for every *.ko inside the base boot ramdisk."""
    b = image.read_bytes()
    ramdisk_size = struct.unpack_from('<I', b, 16)[0]
    kernel_size = struct.unpack_from('<I', b, 8)[0]
    off = PAGE + (kernel_size + PAGE - 1) // PAGE * PAGE
    rd = b[off:off + ramdisk_size]
    magic = b'#BOOTCONFIG\n'
    if not rd.endswith(magic):
        raise ValueError('base ramdisk bootconfig footer missing')
    footer_pos = len(rd) - len(magic) - 8
    size = struct.unpack_from('<I', rd, footer_pos)[0]
    import gzip
    raw = gzip.decompress(rd[:footer_pos - size])
    out, pos = {}, 0
    while True:
        fields = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        name = raw[pos + 110:pos + 110 + fields[11] - 1].decode()
        content = (pos + 110 + fields[11] + 3) & ~3
        data = raw[content:content + fields[6]]
        if name.endswith('.ko'):
            out[name] = data
        pos = (content + fields[6] + 3) & ~3
        if name == 'TRAILER!!!':
            return out


def main():
    checks = {}
    detail = {}

    # --- target ABI identity -------------------------------------------------
    symvers_path = TARGET_OUT / 'Module.symvers'
    symvers_sha = sha256(symvers_path.read_bytes())
    exports = read_symvers(symvers_path)
    checks['target_symvers_sha256_pinned'] = symvers_sha == EXPECTED_SYMVERS_SHA

    # --- module identity -----------------------------------------------------
    ko = MODULE.read_bytes()
    kernel_release = (TARGET_OUT / 'include/config/kernel.release').read_text().strip()
    vermagic = modinfo('vermagic')
    checks['vermagic_exact'] = vermagic == EXPECTED_VERMAGIC
    checks['kernel_release_matches_vermagic_base'] = kernel_release in vermagic
    checks['module_name_exact'] = modinfo('name') == EXPECTED_NAME
    checks['module_license_gpl_v2'] = modinfo('license') == EXPECTED_LICENSE
    description = modinfo('description')
    checks['module_description_present'] = bool(description)
    checks['module_depends_empty'] = modinfo('depends') == ''

    strings = run('strings', '-a', str(MODULE)).splitlines()
    checks['genl_family_string_present'] = EXPECTED_FAMILY in strings
    checks['genl_family_string_exact_standalone'] = any(
        s == EXPECTED_FAMILY for s in strings)

    # --- __versions CRC audit ------------------------------------------------
    versions = dump_modversions(MODULE)
    crc_mismatch, crc_unknown, crc_ok, other_module_syms = [], [], [], []
    for sym, crc in sorted(versions.items()):
        exp = exports.get(sym)
        if sym == 'module_layout':
            if crc == exports.get('module_layout', {}).get('crc'):
                crc_ok.append(sym)
            else:
                crc_mismatch.append({'symbol': sym, 'module': crc,
                                     'target': exports.get(sym, {}).get('crc')})
            continue
        if exp is None:
            crc_unknown.append(sym)
            continue
        if exp['module'] != 'vmlinux':
            other_module_syms.append({'symbol': sym, 'module': exp['module']})
        if crc == exp['crc']:
            crc_ok.append(sym)
        else:
            crc_mismatch.append({'symbol': sym, 'module': crc, 'target': exp['crc']})
    checks['modversions_crc_all_match'] = not crc_mismatch and not crc_unknown
    checks['module_layout_crc_match'] = 'module_layout' in crc_ok

    # --- unresolved symbol audit --------------------------------------------
    unresolved = []
    for line in run('nm', '-u', str(MODULE)).splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] == 'U':
            unresolved.append(parts[1])
    missing = sorted(s for s in unresolved if s not in exports)
    unresolved_other = sorted(s for s in unresolved
                              if s in exports and exports[s]['module'] != 'vmlinux')
    checks['no_unresolved_kernel_symbols'] = not missing
    checks['no_symbols_from_other_modules'] = not unresolved_other

    # --- ABI identity with the kernel Image inside the boot candidate -------
    # review-ksu-20261205/build-v3.2.2/out-ksu is the build output that produced
    # the Image embedded in the base boot image (6f1c834c...). Its
    # vmlinux.symvers must be byte-identical to the target output's, otherwise
    # the module was built against a different kernel ABI.
    boot_abi = Path('/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/'
                    'build-v3.2.2/out-ksu')
    boot_image = Path('/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/'
                      'impl/Image-ksu-v3.2.2')
    boot_symvers = boot_abi / 'vmlinux.symvers'
    checks['boot_image_kernel_sha_pinned'] = (
        boot_image.is_file() and
        sha256(boot_image.read_bytes()) ==
        '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5')
    checks['boot_kernel_vmlinux_symvers_identical_to_target'] = (
        boot_symvers.is_file() and
        boot_symvers.read_bytes() == (TARGET_OUT / 'vmlinux.symvers').read_bytes())
    if boot_symvers.is_file():
        boot_exports = read_symvers(boot_symvers)
        boot_crc_mismatch = [s for s, c in versions.items()
                             if s in boot_exports and boot_exports[s]['crc'] != c]
        checks['modversions_crc_match_boot_kernel'] = not boot_crc_mismatch
        detail['boot_kernel_crc_mismatch'] = boot_crc_mismatch
    else:
        checks['modversions_crc_match_boot_kernel'] = False

    # --- cohort CRC consistency ---------------------------------------------
    cohort = base_image_modules(BASE_IMG)
    cohort_versions = {}
    tmpdir = D / 'build/cohort'
    tmpdir.mkdir(parents=True, exist_ok=True)
    for name, data in cohort.items():
        p = tmpdir / name.replace('/', '__')
        p.write_bytes(data)
        for sym, crc in dump_modversions(p).items():
            cohort_versions.setdefault(sym, set()).add(crc)
    conflicts = [{'symbol': s, 'module': c, 'cohort': sorted(cohort_versions[s])}
                 for s, c in versions.items()
                 if s in cohort_versions and c not in cohort_versions[s]]
    checks['no_crc_conflict_with_shipped_cohort'] = not conflicts

    # --- ELF sanity ----------------------------------------------------------
    hdr = ko[:64]
    checks['elf64_aarch64_relocatable'] = (
        hdr[:4] == b'\x7fELF' and hdr[4] == 2 and hdr[5] == 1 and
        struct.unpack_from('<H', hdr, 18)[0] == 183)
    checks['module_nonempty'] = len(ko) > 0

    result = {
        'result': 'PASS' if all(checks.values()) else 'FAIL',
        'module': str(MODULE),
        'module_sha256': sha256(ko),
        'module_size': len(ko),
        'target_kernel': {
            'source': '/home/bruce/kernel_build/.kernel-sources/e5-src',
            'output': str(TARGET_OUT),
            'kernel_release': kernel_release,
            'module_symvers_sha256': symvers_sha,
            'module_symvers_sha256_expected': EXPECTED_SYMVERS_SHA,
            'module_symvers_symbols': len(exports),
        },
        'modinfo': {
            'name': modinfo('name'),
            'description': description,
            'license': modinfo('license'),
            'author': modinfo('author'),
            'vermagic': vermagic,
            'depends': modinfo('depends'),
            'scmversion': modinfo('scmversion'),
        },
        'genl': {
            'family': EXPECTED_FAMILY,
            'family_version': 1,
            'attr_msg_enum_max': 1,
            'cmd_genl': 1,
        },
        'modversions': {
            'count': len(versions),
            'matched': len(crc_ok),
            'mismatched': crc_mismatch,
            'unknown_to_target': crc_unknown,
            'symbols_from_other_modules': other_module_syms,
            'entries': dict(sorted(versions.items())),
        },
        'undefined_symbols': {
            'count': len(unresolved),
            'missing_from_target': missing,
            'resolved_by_other_modules': unresolved_other,
            'all': sorted(unresolved),
        },
        'boot_image_abi': {
            'image': str(boot_image),
            'image_sha256': '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5',
            'kernel_build_output': str(boot_abi),
            'vmlinux_symvers_sha256': sha256(boot_symvers.read_bytes())
            if boot_symvers.is_file() else None,
            'vmlinux_symvers_identical_to_target': checks[
                'boot_kernel_vmlinux_symvers_identical_to_target'],
            'crc_mismatch': detail.get('boot_kernel_crc_mismatch', []),
        },
        'cohort': {
            'modules_in_base_image': len(cohort),
            'versioned_symbols_in_cohort': len(cohort_versions),
            'crc_conflicts': conflicts,
        },
        'checks': checks,
    }
    (D / 'validation.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'result': result['result'],
                      'checks': checks,
                      'module_sha256': result['module_sha256'],
                      'module_size': result['module_size']}, indent=2, sort_keys=True))
    return 0 if result['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
