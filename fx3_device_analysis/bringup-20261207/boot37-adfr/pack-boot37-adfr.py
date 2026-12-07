#!/usr/bin/env python3
"""Pack and offline-validate boot-37 (ADFR msm_drm.ko + load-order fix).

Base: boot-36 USB/PD-PHY image (kernel + DTB + bootconfig unchanged).
Only the ramdisk changes:
  * lib/modules/5.15/msm_drm.ko  -> ADFR candidate
  * lib/modules/5.15/modules.load -> boot_mode.ko moved before msm_drm.ko
  * lib/modules/5.15/modules.dep  -> msm_drm.ko gains device_info.ko + boot_mode.ko
Every other cpio record and its metadata is reused byte-for-byte.

The dependency-order problem is the important part: the candidate imports
get_boot_mode() (boot_mode.ko) and register_device_proc() (device_info.ko).
If msm_drm.ko is loaded before boot_mode.ko and modules.dep does not list it,
finit_module fails with an unresolved symbol and there is no display.  This
packer proves the order/dep/CRC contracts offline before an image is written.
"""
from __future__ import annotations

import difflib
import gzip
import hashlib
import io
import json
import shutil
import struct
import subprocess
from pathlib import Path

import runpy
from elftools.elf.elffile import ELFFile

ROOT = Path('/home/bruce/kernel_build')
BRINGUP = ROOT / 'fx3_device_analysis/bringup-20261207'
OUT = BRINGUP / 'boot37-adfr'
WORK = OUT / 'work'

BASE = BRINGUP / 'boot36/boot-integrated-36-usb-pdphy-runtime-phandle.img'
CAND = BRINGUP / 'adfr-oplus-fix/out/msm_drm.ko'
IMAGE = OUT / 'boot-integrated-37-adfr.img'

BASE_SHA = 'e6036ad54c70cde784e83e9815535e0690bd650c171fcda9cfdff98e90052c00'
BASE_SIZE = 90_669_056
CAND_SHA = '0b0c6de8ce6ee7d888ad263c866ab8190fff995f7007b7ee6656e86bab8833c8'
CAND_SIZE = 5_899_008
BASE_MODULE_SHA = 'a3594c901ac2a87b1a7a0116d838e438f1e4fdc3f3219b21636e4239dee5eeac'
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
EXPECTED_VERMAGIC = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
EXPECTED_DEPENDS = 'qcom_iommu_util,mem_buf_dev,pinctrl-msm,qcom-scm,device_info,boot_mode'

CAP = 100_663_296
PAGE = 4096
TARGET_MODULE = b'lib/modules/5.15/msm_drm.ko'
TARGET_LOAD = b'lib/modules/5.15/modules.load'
TARGET_DEP = b'lib/modules/5.15/modules.dep'
CHANGED = {TARGET_MODULE, TARGET_LOAD, TARGET_DEP}

HELPER = runpy.run_path(
    str(ROOT / 'fx3_device_analysis/review-integrated-20261206/impl-probefix3/pack-integrated-probefix3.py')
)
boot_parts = HELPER['boot_parts']
parse_cpio = HELPER['parse_cpio']
cpio_record = HELPER['cpio_record']
split_footer = HELPER['split_footer']
need = HELPER['need']


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def pad(blob: bytes, alignment: int) -> bytes:
    return blob + bytes(-len(blob) % alignment)


def modinfo(blob: bytes) -> dict[str, list[str]]:
    with io.BytesIO(blob) as stream:
        elf = ELFFile(stream)
        section = elf.get_section_by_name('.modinfo')
        need(section is not None, 'module has no .modinfo')
        info: dict[str, list[str]] = {}
        for entry in section.data().split(b'\0'):
            if b'=' in entry:
                key, value = entry.split(b'=', 1)
                info.setdefault(key.decode(errors='replace'), []).append(
                    value.decode(errors='replace')
                )
        return info


def ksymtab_strings(blob: bytes) -> set[str]:
    with io.BytesIO(blob) as stream:
        elf = ELFFile(stream)
        section = elf.get_section_by_name('__ksymtab_strings')
        if section is None:
            return set()
        return {item.decode(errors='replace') for item in section.data().split(b'\0') if item}


def undefined_symbols(blob: bytes) -> set[str]:
    with io.BytesIO(blob) as stream:
        elf = ELFFile(stream)
        section = elf.get_section_by_name('.symtab')
        need(section is not None, 'module has no .symtab')
        return {
            symbol.name
            for symbol in section.iter_symbols()
            if symbol.name and symbol['st_shndx'] == 'SHN_UNDEF'
        }


def version_crcs(blob: bytes) -> dict[str, int]:
    with io.BytesIO(blob) as stream:
        elf = ELFFile(stream)
        section = elf.get_section_by_name('__versions')
        need(section is not None, 'module has no __versions')
        raw = section.data()
        need(len(raw) % 64 == 0, 'unexpected __versions entry size')
        result: dict[str, int] = {}
        for offset in range(0, len(raw), 64):
            crc = struct.unpack_from('<Q', raw, offset)[0] & 0xFFFFFFFF
            name = raw[offset + 8 : offset + 64].split(b'\0', 1)[0].decode()
            if name:
                result[name] = crc
        return result


def export_crc(blob: bytes, symbol: str) -> int | None:
    with io.BytesIO(blob) as stream:
        elf = ELFFile(stream)
        section = elf.get_section_by_name('.symtab')
        need(section is not None, 'provider has no .symtab')
        for item in section.iter_symbols():
            if item.name == f'__crc_{symbol}':
                return int(item['st_value']) & 0xFFFFFFFF
        return None


def header_changed_offsets(base_header: bytes, header: bytes) -> list[int]:
    need(len(base_header) == len(header), 'header length changed')
    return [index for index, (a, b) in enumerate(zip(base_header, header)) if a != b]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)

    baseline = BASE.read_bytes()
    need(len(baseline) == BASE_SIZE, f'base size changed: {len(baseline)}')
    need(sha(baseline) == BASE_SHA, 'base sha mismatch')
    base = boot_parts(baseline)
    need(sha(base['kernel']) == KERNEL_SHA, 'base kernel sha mismatch')
    base_header = baseline[:PAGE]
    base_cmdline = baseline[64 : 64 + 512]
    need(struct.unpack_from('<I', base_header, 16)[0] == len(base['ramdisk']),
         'base header ramdisk size mismatch')

    base_gz, base_footer = split_footer(base['ramdisk'])
    base_raw = gzip.decompress(base_gz)
    base_entries = parse_cpio(base_raw)
    need(len(base_entries) == 175, f'unexpected base cpio entry count {len(base_entries)}')
    by_name = {name: (fields, data, record) for name, fields, data, record in base_entries}
    need(len(by_name) == len(base_entries), 'duplicate cpio names in base')
    for name in (TARGET_MODULE, TARGET_LOAD, TARGET_DEP):
        need(name in by_name, f'missing base cpio entry {name!r}')
    need(b'lib/modules/5.15/boot_mode.ko' in by_name, 'boot_mode.ko missing from base')
    need(b'lib/modules/5.15/device_info.ko' in by_name, 'device_info.ko missing from base')

    old_module = by_name[TARGET_MODULE][1]
    old_load = by_name[TARGET_LOAD][1].decode()
    old_dep = by_name[TARGET_DEP][1].decode()
    need(sha(old_module) == BASE_MODULE_SHA, 'base msm_drm.ko is not the shipping module')

    candidate = CAND.read_bytes()
    need(len(candidate) == CAND_SIZE, f'candidate size changed: {len(candidate)}')
    need(sha(candidate) == CAND_SHA, 'candidate sha mismatch')
    cand_info = modinfo(candidate)
    cand_vermagic = cand_info.get('vermagic', [''])[0]
    cand_depends = cand_info.get('depends', [''])[0]
    need(cand_vermagic == EXPECTED_VERMAGIC, f'candidate vermagic: {cand_vermagic!r}')
    need(cand_depends == EXPECTED_DEPENDS, f'candidate depends: {cand_depends!r}')
    cand_undef = undefined_symbols(candidate)
    need('get_boot_mode' in cand_undef, 'candidate does not import get_boot_mode')
    need('register_device_proc' in cand_undef, 'candidate does not import register_device_proc')
    cand_versions = version_crcs(candidate)

    # ---- modules.load: move boot_mode.ko immediately before msm_drm.ko ----
    old_load_lines = old_load.splitlines()
    need(len(old_load_lines) == 136, f'unexpected modules.load line count {len(old_load_lines)}')
    need(old_load_lines.count('msm_drm.ko') == 1, 'msm_drm.ko not unique in modules.load')
    need(old_load_lines.count('boot_mode.ko') == 1, 'boot_mode.ko not unique in modules.load')
    old_msm_index = old_load_lines.index('msm_drm.ko')
    old_boot_index = old_load_lines.index('boot_mode.ko')
    need(old_msm_index == 75, f'msm_drm.ko line changed: {old_msm_index + 1}')
    need(old_boot_index == 99, f'boot_mode.ko line changed: {old_boot_index + 1}')
    need(old_boot_index > old_msm_index, 'boot_mode.ko is not after msm_drm.ko in base')

    new_load_lines = [line for line in old_load_lines if line != 'boot_mode.ko']
    new_msm_index = new_load_lines.index('msm_drm.ko')
    new_load_lines.insert(new_msm_index, 'boot_mode.ko')
    need(new_load_lines[new_msm_index] == 'boot_mode.ko', 'boot_mode insert failed')
    need(new_load_lines[new_msm_index + 1] == 'msm_drm.ko', 'msm_drm order failed')
    need(len(new_load_lines) == len(old_load_lines), 'modules.load line count changed')
    keep_old = [line for line in old_load_lines if line not in ('msm_drm.ko', 'boot_mode.ko')]
    keep_new = [line for line in new_load_lines if line not in ('msm_drm.ko', 'boot_mode.ko')]
    need(keep_old == keep_new, 'other modules.load entries changed order')
    new_load = '\n'.join(new_load_lines) + '\n'

    # ---- modules.dep: add the two providers to the existing msm_drm line ----
    old_dep_lines = old_dep.splitlines()
    need(len(old_dep_lines) == 136, f'unexpected modules.dep line count {len(old_dep_lines)}')
    dep_indexes = [index for index, line in enumerate(old_dep_lines) if line.startswith('msm_drm.ko:')]
    need(len(dep_indexes) == 1, 'msm_drm.ko line not unique in modules.dep')
    dep_index = dep_indexes[0]
    old_msm_dep_line = old_dep_lines[dep_index]
    old_msm_deps = old_msm_dep_line.split(':', 1)[1].split()
    need('device_info.ko' not in old_msm_deps, 'device_info already in modules.dep')
    need('boot_mode.ko' not in old_msm_deps, 'boot_mode already in modules.dep')
    new_msm_deps = old_msm_deps + ['device_info.ko', 'boot_mode.ko']
    new_msm_dep_line = 'msm_drm.ko: ' + ' '.join(new_msm_deps)
    new_dep_lines = old_dep_lines.copy()
    new_dep_lines[dep_index] = new_msm_dep_line
    need(sum(1 for a, b in zip(old_dep_lines, new_dep_lines) if a != b) == 1,
         'modules.dep changed more than the msm_drm line')
    boot_dep_lines = [line for line in old_dep_lines if line.startswith('boot_mode.ko:')]
    need(len(boot_dep_lines) == 1, 'boot_mode.ko line missing from modules.dep')
    old_boot_dep_line = boot_dep_lines[0]
    new_dep = '\n'.join(new_dep_lines) + '\n'

    # ---- cpio: replace only the three entries, reuse all other records ----
    new_payloads = {
        TARGET_MODULE: candidate,
        TARGET_LOAD: new_load.encode(),
        TARGET_DEP: new_dep.encode(),
    }
    new_records: list[bytes] = []
    changed_records: list[bytes] = []
    for name, fields, data, record in base_entries:
        if name in new_payloads:
            replacement = cpio_record(fields, name, new_payloads[name])
            new_records.append(replacement)
            changed_records.append(name)
            check = fields.copy()
            new_fields = [int(replacement[6 + i * 8 : 14 + i * 8], 16) for i in range(13)]
            check[6] = new_fields[6]
            check[11] = new_fields[11]
            need(new_fields == check, f'cpio metadata changed for {name!r}')
        else:
            new_records.append(record)
    need(set(changed_records) == CHANGED, f'unexpected changed cpio set {changed_records}')
    new_cpio = b''.join(new_records)

    new_gz = subprocess.run(
        ['gzip', '-9', '-n', '-c'], input=new_cpio, check=True, stdout=subprocess.PIPE
    ).stdout
    need(new_gz[:2] == b'\x1f\x8b', 'new ramdisk is not gzip')
    need(gzip.decompress(new_gz) == new_cpio, 'new gzip round-trip failed')
    new_ramdisk = new_gz + base_footer

    # ---- image: same header/kernel/DTB, only ramdisk size/content changed ----
    header = bytearray(base_header)
    struct.pack_into('<I', header, 16, len(new_ramdisk))
    new_header = bytes(header)
    out = (
        new_header
        + pad(base['kernel'], PAGE)
        + pad(new_ramdisk, PAGE)
        + pad(base['second'], PAGE)
        + pad(base['recovery_dtbo'], PAGE)
        + pad(base['dtb'], PAGE)
    )
    need(len(out) <= CAP, f'image exceeds cap: {len(out)}')
    need(sha(out[:PAGE]) == sha(new_header), 'header copy changed')
    offsets = header_changed_offsets(base_header, new_header)
    need(
        bool(offsets)
        and offsets == list(range(offsets[0], offsets[-1] + 1))
        and 16 <= offsets[0] <= offsets[-1] < 20,
        f'unexpected header changes: {offsets}',
    )

    final = boot_parts(out)
    need(final['_end'] == len(out), 'new image extent mismatch')
    need(final['kernel'] == base['kernel'], 'kernel changed')
    need(final['dtb'] == base['dtb'], 'dtb changed')
    need(final['second'] == base['second'], 'second stage changed')
    need(final['recovery_dtbo'] == base['recovery_dtbo'], 'recovery dtbo changed')
    need(final['ramdisk'] == new_ramdisk, 'ramdisk readback mismatch')
    need(out[64 : 64 + 512] == base_cmdline, 'cmdline changed')

    read_gz, read_footer = split_footer(final['ramdisk'])
    need(read_footer == base_footer, 'bootconfig footer changed')
    read_raw = gzip.decompress(read_gz)
    need(read_raw == new_cpio, 'new ramdisk cpio mismatch')
    read_entries = parse_cpio(read_raw)
    need([name for name, _, _, _ in read_entries] == [name for name, _, _, _ in base_entries],
         'cpio entry order changed')
    read_by_name = {name: (fields, data, record) for name, fields, data, record in read_entries}
    for name, fields, data, record in base_entries:
        if name not in CHANGED:
            need(read_by_name[name][2] == record, f'unmodified cpio record changed: {name!r}')
    for name in CHANGED:
        need(read_by_name[name][1] == new_payloads[name], f'cpio payload mismatch: {name!r}')

    packaged_module = read_by_name[TARGET_MODULE][1]
    packaged_load = read_by_name[TARGET_LOAD][1].decode()
    packaged_dep = read_by_name[TARGET_DEP][1].decode()
    packaged_info = modinfo(packaged_module)
    packaged_vermagic = packaged_info.get('vermagic', [''])[0]
    packaged_depends = packaged_info.get('depends', [''])[0]
    packaged_undef = undefined_symbols(packaged_module)
    packaged_versions = version_crcs(packaged_module)

    boot_mode_data = read_by_name[b'lib/modules/5.15/boot_mode.ko'][1]
    device_info_data = read_by_name[b'lib/modules/5.15/device_info.ko'][1]
    boot_exports = ksymtab_strings(boot_mode_data)
    device_exports = ksymtab_strings(device_info_data)
    boot_crc = export_crc(boot_mode_data, 'get_boot_mode')
    device_crc = export_crc(device_info_data, 'register_device_proc')

    packaged_load_lines = packaged_load.splitlines()
    packaged_msm_index = packaged_load_lines.index('msm_drm.ko')
    packaged_boot_index = packaged_load_lines.index('boot_mode.ko')
    packaged_keep = [line for line in packaged_load_lines if line not in ('msm_drm.ko', 'boot_mode.ko')]
    packaged_dep_lines = packaged_dep.splitlines()
    packaged_msm_dep = next(line for line in packaged_dep_lines if line.startswith('msm_drm.ko:'))
    packaged_boot_dep = next(line for line in packaged_dep_lines if line.startswith('boot_mode.ko:'))
    packaged_msm_deps = packaged_msm_dep.split(':', 1)[1].split()
    packaged_dep_changed = sum(
        1 for line_a, line_b in zip(old_dep_lines, packaged_dep_lines) if line_a != line_b
    ) if len(old_dep_lines) == len(packaged_dep_lines) else -1
    load_positions = {name: index for index, name in enumerate(packaged_load_lines)}
    msm_deps_missing = [dep for dep in packaged_msm_deps if dep not in load_positions]
    msm_deps_after = [
        dep
        for dep in packaged_msm_deps
        if dep in load_positions and load_positions[dep] > packaged_msm_index
    ]

    # ---- depmod corroboration (full output diverges for unrelated stale lines) ----
    depmod_root = WORK / 'depmod-root-candidate'
    if depmod_root.exists():
        shutil.rmtree(depmod_root)
    version_dir = depmod_root / 'lib/modules/5.15'
    version_dir.mkdir(parents=True)
    direct_modules = {
        Path(name.decode()).name: data
        for name, _fields, data, _record in base_entries
        if name.decode().startswith('lib/modules/5.15/')
        and name.decode().endswith('.ko')
        and name.decode().count('/') == 3
    }
    for module_name in [line.strip() for line in new_load_lines]:
        need(module_name in direct_modules, f'ramdisk module missing: {module_name}')
        payload = candidate if module_name == 'msm_drm.ko' else direct_modules[module_name]
        (version_dir / module_name).write_bytes(payload)
    depmod_run = subprocess.run(
        ['depmod', '-b', str(depmod_root), '-a', '5.15'], capture_output=True, text=True
    )
    depmod_file = version_dir / 'modules.dep'
    depmod_text = depmod_file.read_text() if depmod_file.is_file() else ''
    depmod_msm_line = next(
        (line for line in depmod_text.splitlines() if line.startswith('msm_drm.ko:')), ''
    )
    depmod_detects_both = 'device_info.ko' in depmod_msm_line and 'boot_mode.ko' in depmod_msm_line
    depmod_diff_modules = []
    if depmod_text:
        old_map = {
            line.split(':', 1)[0]: line.split(':', 1)[1].split() for line in old_dep_lines
        }
        new_map = {
            line.split(':', 1)[0]: line.split(':', 1)[1].split() for line in depmod_text.splitlines()
        }
        depmod_diff_modules = sorted(
            key for key in old_map.keys() & new_map.keys() if old_map[key] != new_map[key]
        )
    depmod_unrelated = [name for name in depmod_diff_modules if name != 'msm_drm.ko']

    gates = {
        'baseline_sha': sha(baseline) == BASE_SHA and len(baseline) == BASE_SIZE,
        'candidate_sha': sha(candidate) == CAND_SHA and len(candidate) == CAND_SIZE,
        'kernel_identical': final['kernel'] == base['kernel'] and sha(final['kernel']) == KERNEL_SHA,
        'dtb_identical': final['dtb'] == base['dtb'],
        'second_identical': final['second'] == base['second'],
        'recovery_dtbo_identical': final['recovery_dtbo'] == base['recovery_dtbo'],
        'cmdline_identical': out[64 : 64 + 512] == base_cmdline,
        'bootconfig_identical': read_footer == base_footer,
        'header_only_ramdisk_size_changed': (
            bool(offsets)
            and offsets == list(range(offsets[0], offsets[-1] + 1))
            and 16 <= offsets[0] <= offsets[-1] < 20
        ),
        'only_three_cpio_entries_changed': (
            set(changed_records) == CHANGED
            and all(read_by_name[n][2] == r for n, _f, _d, r in base_entries if n not in CHANGED)
        ),
        'module_packaged_from_candidate': sha(packaged_module) == CAND_SHA,
        'module_vermagic': packaged_vermagic == EXPECTED_VERMAGIC,
        'module_depends': packaged_depends == EXPECTED_DEPENDS,
        'module_imports_get_boot_mode': 'get_boot_mode' in packaged_undef,
        'module_imports_register_device_proc': 'register_device_proc' in packaged_undef,
        'boot_mode_exports_get_boot_mode': 'get_boot_mode' in boot_exports,
        'device_info_exports_register_device_proc': 'register_device_proc' in device_exports,
        'get_boot_mode_crc_matches': packaged_versions.get('get_boot_mode') == boot_crc,
        'register_device_proc_crc_matches': packaged_versions.get('register_device_proc') == device_crc,
        'modules_load_boot_mode_before_msm_drm': packaged_boot_index < packaged_msm_index,
        'modules_load_other_order_unchanged': packaged_keep == keep_old,
        'modules_load_line_count': len(packaged_load_lines) == len(old_load_lines),
        'modules_dep_msm_drm_has_both': (
            'device_info.ko' in packaged_msm_deps and 'boot_mode.ko' in packaged_msm_deps
        ),
        'modules_dep_preserves_existing': all(dep in packaged_msm_deps for dep in old_msm_deps),
        'modules_dep_boot_mode_line_unchanged': packaged_boot_dep == old_boot_dep_line,
        'modules_dep_only_one_line_changed': packaged_dep_changed == 1,
        'all_msm_drm_dep_modules_before_msm_drm': not msm_deps_missing and not msm_deps_after,
        'ramdisk_gzip_roundtrip': gzip.decompress(read_gz) == new_cpio,
        'image_under_cap': len(out) <= CAP,
        'image_reparses': final['_end'] == len(out),
        'depmod_detects_both_new_deps': depmod_detects_both,
    }
    passed = all(gates.values())

    image_sha = sha(out)
    image_size = len(out)
    headroom = CAP - image_size
    validation = {
        'pass': passed,
        'gates': gates,
        'image': {
            'name': IMAGE.name,
            'sha256': image_sha,
            'size_bytes': image_size,
            'cap_bytes': CAP,
            'headroom_bytes': headroom,
        },
        'base': {
            'path': str(BASE),
            'sha256': sha(baseline),
            'size_bytes': len(baseline),
            'kernel_sha256': sha(base['kernel']),
            'dtb_sha256': sha(base['dtb']),
            'cmdline': base_cmdline.split(b'\0', 1)[0].decode('ascii'),
        },
        'candidate': {
            'path': str(CAND),
            'sha256': sha(candidate),
            'size_bytes': len(candidate),
            'vermagic': cand_vermagic,
            'depends': cand_depends,
        },
        'module': {
            'packaged_sha256': sha(packaged_module),
            'name': packaged_info.get('name', [''])[0],
            'vermagic': packaged_vermagic,
            'depends': packaged_depends,
            'imports_get_boot_mode': 'get_boot_mode' in packaged_undef,
            'imports_register_device_proc': 'register_device_proc' in packaged_undef,
            'get_boot_mode_crc': f'0x{packaged_versions.get("get_boot_mode", 0):08x}',
            'register_device_proc_crc': f'0x{packaged_versions.get("register_device_proc", 0):08x}',
            'boot_mode_export_crc': f'0x{(boot_crc or 0):08x}',
            'device_info_export_crc': f'0x{(device_crc or 0):08x}',
        },
        'load_order': {
            'modules_load_lines': len(packaged_load_lines),
            'boot_mode_index_1based': packaged_boot_index + 1,
            'msm_drm_index_1based': packaged_msm_index + 1,
            'other_entries_unchanged': packaged_keep == keep_old,
            'msm_drm_dep_missing_from_load': msm_deps_missing,
            'msm_drm_deps_after_msm_drm': msm_deps_after,
            'all_msm_drm_deps_before_msm_drm': not msm_deps_missing and not msm_deps_after,
            'from_boot36': {
                'msm_drm_index_1based': old_msm_index + 1,
                'boot_mode_index_1based': old_boot_index + 1,
            },
        },
        'modules_dep': {
            'before': old_msm_dep_line,
            'after': packaged_msm_dep,
            'boot_mode_before': old_boot_dep_line,
            'boot_mode_after': packaged_boot_dep,
            'added': ['device_info.ko', 'boot_mode.ko'],
            'changed_line_count': packaged_dep_changed,
        },
        'depmod': {
            'command': f'depmod -b {depmod_root} -a 5.15',
            'returncode': depmod_run.returncode,
            'stderr': depmod_run.stderr,
            'msm_drm_line': depmod_msm_line,
            'detects_both_new_deps': depmod_detects_both,
            'changed_module_count': len(depmod_diff_modules),
            'unrelated_changed_module_count': len(depmod_unrelated),
            'unrelated_changed_modules_sample': depmod_unrelated[:20],
            'note': (
                'Full depmod output was not used because the boot-36 modules.dep is a '
                'stale snapshot: depmod changed 44 unrelated module lines plus the '
                'intended msm_drm line. The final modules.dep is a one-line hand edit '
                'that preserves every existing msm_drm dependency and appends the two '
                'new providers; the depmod line above independently shows both new '
                'providers are detected.'
            ),
        },
        'rollback': {
            'path': str(BASE),
            'sha256': BASE_SHA,
            'size_bytes': BASE_SIZE,
            'note': 'boot-36 image is the documented rollback; do not overwrite it.',
        },
        'changes': {
            'replaced_cpio_entries': [name.decode() for name in sorted(CHANGED)],
            'modules_load_move': 'boot_mode.ko line 100 -> immediately before msm_drm.ko',
            'kernel_dtb_cmdline_bootconfig': 'byte-identical to boot-36',
        },
    }

    # Persist evidence and the new image only after the offline gates are known.
    (WORK / 'base').mkdir(exist_ok=True)
    (WORK / 'new').mkdir(exist_ok=True)
    (WORK / 'readback').mkdir(exist_ok=True)
    (WORK / 'depmod').mkdir(exist_ok=True)
    (WORK / 'base/old-modules.load').write_text(old_load)
    (WORK / 'base/old-modules.dep').write_text(old_dep)
    (WORK / 'base/old-msm_drm.ko').write_bytes(old_module)
    (WORK / 'base/bootconfig-footer.bin').write_bytes(base_footer)
    (WORK / 'base/base-compressed-ramdisk.gz').write_bytes(base_gz)
    (WORK / 'new/modules.load').write_text(new_load)
    (WORK / 'new/modules.dep').write_text(new_dep)
    (WORK / 'new/msm_drm.ko').write_bytes(candidate)
    (WORK / 'new/cpio.raw').write_bytes(new_cpio)
    (WORK / 'new/ramdisk-compressed.gz').write_bytes(new_gz)
    (WORK / 'readback/msm_drm.ko').write_bytes(packaged_module)
    (WORK / 'readback/modules.load').write_text(packaged_load)
    (WORK / 'readback/modules.dep').write_text(packaged_dep)
    (WORK / 'readback/bootconfig-footer.bin').write_bytes(read_footer)
    (WORK / 'depmod/depmod.modules.dep').write_text(depmod_text)
    (WORK / 'depmod/depmod-msm_drm.line').write_text(depmod_msm_line + '\n')
    (WORK / 'depmod/depmod.stderr').write_text(depmod_run.stderr)
    (WORK / 'depmod/depmod-compare.json').write_text(
        json.dumps(
            {
                'returncode': depmod_run.returncode,
                'msm_drm_line': depmod_msm_line,
                'detects_both_new_deps': depmod_detects_both,
                'changed_module_count': len(depmod_diff_modules),
                'unrelated_changed_module_count': len(depmod_unrelated),
                'unrelated_changed_modules': depmod_unrelated,
            },
            indent=2,
        )
        + '\n'
    )

    load_diff = ''.join(
        difflib.unified_diff(
            old_load.splitlines(keepends=True),
            new_load.splitlines(keepends=True),
            fromfile='a/lib/modules/5.15/modules.load',
            tofile='b/lib/modules/5.15/modules.load',
        )
    )
    dep_diff = ''.join(
        difflib.unified_diff(
            old_dep.splitlines(keepends=True),
            new_dep.splitlines(keepends=True),
            fromfile='a/lib/modules/5.15/modules.dep',
            tofile='b/lib/modules/5.15/modules.dep',
        )
    )
    (OUT / 'modules.load.diff').write_text(load_diff)
    (OUT / 'modules.dep.diff').write_text(dep_diff)

    IMAGE.write_bytes(out)
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')

    log_lines = [
        'boot-37 ADFR offline validation',
        f'base: {BASE}',
        f'base sha256: {sha(baseline)}',
        f'candidate: {CAND}',
        f'candidate sha256: {sha(candidate)}',
        f'image: {IMAGE}',
        f'image sha256: {image_sha}',
        f'image size: {image_size} (cap {CAP}, headroom {headroom})',
        '',
    ]
    for name, value in gates.items():
        log_lines.append(f'{"PASS" if value else "FAIL"} {name}')
    log_lines += [
        '',
        f'module name: {packaged_info.get("name", [""])[0]}',
        f'module vermagic: {packaged_vermagic}',
        f'module depends: {packaged_depends}',
        f'module imports get_boot_mode: {"get_boot_mode" in packaged_undef}',
        f'module imports register_device_proc: {"register_device_proc" in packaged_undef}',
        f'get_boot_mode CRC: 0x{packaged_versions.get("get_boot_mode", 0):08x} '
        f'(provider 0x{(boot_crc or 0):08x})',
        f'register_device_proc CRC: 0x{packaged_versions.get("register_device_proc", 0):08x} '
        f'(provider 0x{(device_crc or 0):08x})',
        f'modules.load boot_mode line: {packaged_boot_index + 1}',
        f'modules.load msm_drm line: {packaged_msm_index + 1}',
        f'msm_drm dep modules missing from modules.load: {msm_deps_missing}',
        f'msm_drm dep modules after msm_drm: {msm_deps_after}',
        f'modules.dep before: {old_msm_dep_line}',
        f'modules.dep after:  {packaged_msm_dep}',
        f'depmod msm_drm: {depmod_msm_line}',
        f'depmod changed modules: {len(depmod_diff_modules)} '
        f'({len(depmod_unrelated)} unrelated + msm_drm)',
        f'rollback: {BASE} {BASE_SHA}',
        '',
        'RESULT: ' + ('PASS' if passed else 'FAIL'),
    ]
    (OUT / 'offline-validation.log').write_text('\n'.join(log_lines) + '\n')
    print('\n'.join(log_lines))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
