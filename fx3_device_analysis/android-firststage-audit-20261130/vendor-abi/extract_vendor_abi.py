#!/usr/bin/env python3
# Static vendor-module ABI extraction/comparison helper.
# Reads frozen inputs and writes only beneath this script's output directory.
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timezone

BASE = Path('/home/bruce/kernel_build')
AUDIT = BASE / 'fx3_device_analysis/android-firststage-audit-20261130'
INPUTS = BASE / 'fx3_device_analysis/android-firststage-inputs-20261130'
MODDIR = INPUTS / 'vendor/lib/modules'
OUT = AUDIT / 'vendor-abi'
RAW = OUT / 'raw'
SYMvers = BASE / 'fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/Module.symvers'
KERNEL_DIR = BASE / 'fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel'
DIST_CONFIG = INPUTS / 'configs/dist-kernel.config'
TARGET_CONFIG = KERNEL_DIR / '.config'
SYSTEM_MAP = KERNEL_DIR / 'System.map'
UTSRELEASE = KERNEL_DIR / 'include/generated/utsrelease.h'
MAKEFILE = KERNEL_DIR / 'Makefile'
INPUT_SHA = AUDIT / 'input-sha256.txt'
PROVENANCE = AUDIT / 'provenance.json'

GPL_COMPATIBLE = {
    'GPL', 'GPL v2', 'GPL and additional rights', 'Dual BSD/GPL',
    'Dual MIT/GPL', 'Dual MPL/GPL'
}

CRITICAL_CONFIG_KEYS = [
    'CONFIG_MODULE_FORCE_LOAD', 'CONFIG_MODVERSIONS', 'CONFIG_MODULE_SIG',
    'CONFIG_MODULE_SIG_FORCE', 'CONFIG_MODULE_ALLOW_MISSING_NAMESPACE_IMPORTS',
    'CONFIG_TRIM_UNUSED_KSYMS', 'CONFIG_FW_LOADER', 'CONFIG_FW_LOADER_USER_HELPER',
    'CONFIG_SCSI_UFSHCD', 'CONFIG_SCSI_UFSHCD_PLATFORM', 'CONFIG_SCSI_UFS_QCOM',
    'CONFIG_SCSI_UFS_CRYPTO', 'CONFIG_SCSI_UFS_HPB', 'CONFIG_MMC_SDHCI_MSM',
    'CONFIG_I2C', 'CONFIG_I2C_QCOM_GENI', 'CONFIG_SPI', 'CONFIG_SPI_QCOM_GENI',
    'CONFIG_SPMI', 'CONFIG_SPMI_MSM_PMIC_ARB', 'CONFIG_PINCTRL',
    'CONFIG_PINCTRL_MSM', 'CONFIG_PINCTRL_QCOM_SPMI_PMIC', 'CONFIG_REGULATOR',
    'CONFIG_REGULATOR_QCOM_SPMI', 'CONFIG_MFD_SPMI_PMIC', 'CONFIG_COMMON_CLK',
    'CONFIG_COMMON_CLK_QCOM', 'CONFIG_QCOM_RPMH', 'CONFIG_QCOM_GENI_SE',
    'CONFIG_USB_DWC3', 'CONFIG_USB_DWC3_DUAL_ROLE', 'CONFIG_USB_DWC3_QCOM',
    'CONFIG_USB_XHCI_HCD', 'CONFIG_USB_XHCI_PLATFORM', 'CONFIG_PHY_QCOM_QMP',
    'CONFIG_PHY_QCOM_QUSB2', 'CONFIG_QCOM_SCM', 'CONFIG_ARM_SMMU_QCOM',
    'CONFIG_MODULE_SIG_KEY', 'CONFIG_MODULE_SIG_SHA1', 'CONFIG_MODULE_SIG_SHA512',
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def run_capture(argv, outfile: Path):
    p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, errors='replace', check=False)
    data = p.stdout
    if p.stderr:
        data += ('\n[stderr]\n' if data else '[stderr]\n') + p.stderr
    outfile.write_text(data, encoding='utf-8')
    return p


def read_text(path: Path) -> str:
    return path.read_text(encoding='utf-8', errors='replace')


def parse_modinfo(text: str):
    fields = {}
    for line in text.splitlines():
        if line.startswith('\t') or line.startswith(' ') or not line.strip():
            continue
        if ':' not in line:
            continue
        key, val = line.split(':', 1)
        key = key.strip()
        val = val.strip()
        fields.setdefault(key, []).append(val)
    return fields


def norm_crc(v):
    if isinstance(v, str):
        v = int(v, 16)
    return '0x%08x' % (v & 0xffffffff)


def parse_modversions(text: str):
    rows = []
    errors = []
    for line in text.splitlines():
        if not line.strip() or line.startswith('[stderr]'):
            continue
        m = re.match(r'^(0x[0-9a-fA-F]+)\s+(\S+)\s*$', line)
        if m:
            rows.append({'crc': norm_crc(m.group(1)), 'symbol': m.group(2)})
        elif not line.startswith('modprobe:'):
            errors.append(line)
        else:
            errors.append(line)
    return rows, errors


def parse_nm_undefined(text: str):
    syms = []
    for line in text.splitlines():
        m = re.match(r'^\s*U\s+(\S+)\s*$', line)
        if m:
            syms.append(m.group(1))
    return sorted(set(syms))


def parse_sections(text: str):
    sections = {}
    # Example: [10] __ksymtab         PROGBITS ...
    for line in text.splitlines():
        m = re.match(r'^\s*\[\s*(\d+)\]\s+(\S+)\s+(\S+)\s+', line)
        if m:
            sections[m.group(1)] = {'name': m.group(2), 'type': m.group(3)}
    return sections


def parse_readelf_symbols(text: str, sections):
    crcs = {}
    exports = {}
    # Example: 17: 0000000000000008 0 NOTYPE LOCAL DEFAULT 10 __ksymtab_x
    for line in text.splitlines():
        m = re.match(r'^\s*\d+:\s+([0-9a-fA-F]+)\s+\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*$', line)
        if not m:
            continue
        value, typ, bind, vis, ndx, name = m.groups()
        if name.startswith('__crc_'):
            crcs[name[len('__crc_'):]] = norm_crc(value)
        elif (name.startswith('__ksymtab_') and ndx != 'UND'
              and typ != 'SECTION' and name not in {'__ksymtab_strings', '__ksymtab_gpl'}):
            sym = name[len('__ksymtab_'):]
            sec = sections.get(ndx, {}).get('name', 'UNKNOWN_NDX_' + ndx)
            exports[sym] = {
                'section': sec,
                'export_type': 'EXPORT_SYMBOL_GPL' if sec == '__ksymtab_gpl' else 'EXPORT_SYMBOL',
                'symbol_table_bind': bind,
            }
    # Attach CRC only where the names match; retain diagnostics for mismatches.
    out = {}
    for sym, meta in exports.items():
        row = dict(meta)
        row['crc'] = crcs.get(sym)
        out[sym] = row
    orphan_crcs = sorted(set(crcs) - set(exports))
    missing_crcs = sorted(set(exports) - set(crcs))
    return out, orphan_crcs, missing_crcs


def parse_symvers(path: Path):
    rows = {}
    duplicates = []
    with path.open('r', encoding='utf-8', errors='replace') as f:
        for lineno, line in enumerate(f, 1):
            line = line.rstrip('\n')
            parts = line.split('\t')
            if len(parts) < 4:
                continue
            while len(parts) < 5:
                parts.append('')
            crc, sym, provider, export_type, ns = parts[:5]
            row = {
                'crc': norm_crc(crc), 'symbol': sym, 'provider': provider,
                'export_type': export_type, 'namespace': ns, 'line': lineno,
            }
            if sym in rows:
                duplicates.append({'symbol': sym, 'first': rows[sym], 'duplicate': row})
            else:
                rows[sym] = row
    return rows, duplicates


def parse_system_map(path: Path):
    data = {}
    if not path.exists():
        return data
    with path.open('r', encoding='utf-8', errors='replace') as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) >= 3:
                addr, typ, sym = parts[0], parts[1], parts[2]
                data.setdefault(sym, []).append({'address': addr, 'type': typ})
    return data


def parse_modules_load(path: Path):
    rows = []
    if path.exists():
        for lineno, line in enumerate(read_text(path).splitlines(), 1):
            s = line.strip()
            if s and not s.startswith('#'):
                rows.append({'order': lineno, 'module_file': s,
                             'module_key': re.sub(r'\.ko$', '', s).replace('-', '_')})
    return rows


def parse_modules_dep(path: Path):
    deps = {}
    if path.exists():
        for line in read_text(path).splitlines():
            if ':' not in line:
                continue
            left, right = line.split(':', 1)
            mod = os.path.basename(left.strip())
            depfiles = [os.path.basename(x) for x in right.strip().split() if x.strip()]
            deps[mod] = depfiles
    return deps


def parse_vendor_file_list(path: Path):
    ranks = {}
    if path.exists():
        for lineno, line in enumerate(read_text(path).splitlines(), 1):
            s = line.strip()
            if s.startswith('/vendor/lib/modules/'):
                ranks[os.path.basename(s)] = lineno
    return ranks


def first_field(fields, key, default=''):
    vals = fields.get(key, [])
    return vals[0] if vals else default


def unique(vals):
    seen = []
    for v in vals:
        if v not in seen:
            seen.append(v)
    return seen


def license_gpl_compatible(licenses):
    return any(x in GPL_COMPATIBLE for x in licenses)


def classify_module(filename: str, load_order_map):
    # First-stage priority is functional, not a claim that these modules are needed to boot.
    if filename.startswith('qca_cld3_'):
        return ('P2-connectivity-late-userspace', 'Wi-Fi/Connectivity; not first-stage storage critical')
    if filename.startswith('rmnet_'):
        return ('P2-modem-network-late-userspace', 'rmnet/network acceleration; not first-stage storage critical')
    if filename.startswith('audio_'):
        return ('P3-multimedia-audio-late-userspace', 'audio/multimedia; not first-stage storage critical')
    if filename in {'mpq-adapter.ko', 'mpq-dmx-hw-plugin.ko'}:
        return ('P4-broadcast-media-optional', 'MPQ/DMX optional media path')
    if filename in {'gspca_main.ko'}:
        return ('P4-camera-usb-optional', 'USB camera framework; optional for Android boot')
    if filename in {'lcd.ko'}:
        return ('P4-display-legacy-optional', 'legacy LCD abstraction; optional unless display driver uses it')
    if filename in {'llcc_perfmon.ko', 'rdbg.ko'}:
        return ('P4-diagnostics-optional', 'diagnostics/performance monitoring')
    return ('P4-unclassified-optional', 'unclassified vendor module')


def main():
    RAW.mkdir(parents=True, exist_ok=True)

    input_hashes = {}
    if INPUT_SHA.exists():
        for line in read_text(INPUT_SHA).splitlines():
            parts = line.split()
            if len(parts) >= 2:
                input_hashes[parts[1]] = parts[0]

    symvers, symvers_dups = parse_symvers(SYMvers)
    system_map = parse_system_map(SYSTEM_MAP)
    modules_load = parse_modules_load(MODDIR / 'modules.load')
    load_order = {r['module_file']: r['order'] for r in modules_load}
    modules_dep = parse_modules_dep(MODDIR / 'modules.dep')
    vendor_file_rank = parse_vendor_file_list(INPUTS / 'meta/vendor-file-list.txt')

    # Hash/config identity evidence.
    evidence = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'paths': {
            'inputs': str(INPUTS), 'module_dir': str(MODDIR),
            'module_symvers': str(SYMvers), 'kernel_dir': str(KERNEL_DIR),
            'dist_config': str(DIST_CONFIG), 'target_config': str(TARGET_CONFIG),
            'system_map': str(SYSTEM_MAP), 'input_sha256': str(INPUT_SHA),
            'provenance': str(PROVENANCE),
        },
        'hashes': {
            'module_symvers_sha256': sha256_file(SYMvers) if SYMvers.exists() else None,
            'dist_config_sha256': sha256_file(DIST_CONFIG) if DIST_CONFIG.exists() else None,
            'target_config_sha256': sha256_file(TARGET_CONFIG) if TARGET_CONFIG.exists() else None,
            'system_map_sha256': sha256_file(SYSTEM_MAP) if SYSTEM_MAP.exists() else None,
            'input_sha256_manifest_sha256': sha256_file(INPUT_SHA) if INPUT_SHA.exists() else None,
        },
        'symvers_symbol_count': len(symvers),
        'symvers_duplicate_symbols': symvers_dups,
    }

    # Kernel release/version evidence.
    uts = read_text(UTSRELEASE) if UTSRELEASE.exists() else ''
    m = re.search(r'#define\s+UTS_RELEASE\s+"([^"]+)"', uts)
    evidence['target_uts_release'] = m.group(1) if m else 'UNKNOWN'
    makefile_lines = read_text(MAKEFILE).splitlines() if MAKEFILE.exists() else []
    version = {}
    for key in ['VERSION', 'PATCHLEVEL', 'SUBLEVEL', 'EXTRAVERSION']:
        for line in makefile_lines[:20]:
            mm = re.match(r'^' + key + r'\s*=\s*(.*)$', line)
            if mm:
                version[key] = mm.group(1).strip()
    evidence['target_makefile_version'] = version

    # Extract exact relevant config lines (line-numbered).
    config_evidence = {}
    for cfg_label, cfg_path in [('dist_config', DIST_CONFIG), ('target_config', TARGET_CONFIG)]:
        entries = []
        if cfg_path.exists():
            for lineno, line in enumerate(read_text(cfg_path).splitlines(), 1):
                stripped = line.strip()
                hit = False
                for key in CRITICAL_CONFIG_KEYS:
                    if stripped.startswith(key + '=') or stripped == '# ' + key + ' is not set':
                        hit = True
                        break
                if hit:
                    entries.append({'line': lineno, 'text': line})
        config_evidence[cfg_label] = entries
    evidence['critical_config'] = config_evidence

    modules = []
    files = sorted(MODDIR.glob('*.ko'))
    for idx, path in enumerate(files, 1):
        base = path.name
        stem = base[:-3] if base.endswith('.ko') else path.stem
        rawbase = RAW / stem
        p_modinfo = run_capture(['modinfo', str(path)], Path(str(rawbase) + '.modinfo.txt'))
        p_modver = run_capture(['modprobe', '--dump-modversions', str(path)], Path(str(rawbase) + '.modversions.txt'))
        p_nmu = run_capture(['nm', '-u', str(path)], Path(str(rawbase) + '.nm-u.txt'))
        p_nma = run_capture(['nm', '-a', str(path)], Path(str(rawbase) + '.nm-a.txt'))
        p_sec = run_capture(['readelf', '-SW', str(path)], Path(str(rawbase) + '.sections.txt'))
        p_sym = run_capture(['readelf', '-sW', str(path)], Path(str(rawbase) + '.symbols.txt'))
        p_hdr = run_capture(['readelf', '-hW', str(path)], Path(str(rawbase) + '.elf-header.txt'))

        modinfo_text = read_text(Path(str(rawbase) + '.modinfo.txt'))
        modver_text = read_text(Path(str(rawbase) + '.modversions.txt'))
        nmu_text = read_text(Path(str(rawbase) + '.nm-u.txt'))
        sec_text = read_text(Path(str(rawbase) + '.sections.txt'))
        sym_text = read_text(Path(str(rawbase) + '.symbols.txt'))
        hdr_text = read_text(Path(str(rawbase) + '.elf-header.txt'))

        fields = parse_modinfo(modinfo_text)
        imports, import_parse_errors = parse_modversions(modver_text)
        undefined = parse_nm_undefined(nmu_text)
        sections = parse_sections(sec_text)
        exports, orphan_crcs, missing_crcs = parse_readelf_symbols(sym_text, sections)

        elf = {}
        for line in hdr_text.splitlines():
            if ':' in line:
                k, v = line.split(':', 1)
                k = k.strip()
                if k in {'Class', 'Data', 'Type', 'Machine', 'Version'}:
                    elf[k] = v.strip()

        frozen_rel = 'vendor/lib/modules/' + base
        actual_sha = sha256_file(path)
        row = {
            'file': base,
            'path': str(path),
            'size_bytes': path.stat().st_size,
            'sha256': actual_sha,
            'frozen_sha256': input_hashes.get(frozen_rel),
            'frozen_sha256_match': bool(input_hashes.get(frozen_rel) == actual_sha),
            'load_order': load_order.get(base),
            'vendor_file_rank': vendor_file_rank.get(base),
            'elf': elf,
            'name': first_field(fields, 'name', stem.replace('-', '_')),
            'vermagic': first_field(fields, 'vermagic'),
            'licenses': unique(fields.get('license', [])),
            'intree': first_field(fields, 'intree'),
            'depends_modinfo': first_field(fields, 'depends'),
            'depends_modules_dep': modules_dep.get(base, []),
            'firmware': unique(fields.get('firmware', [])),
            'import_ns': unique(fields.get('import_ns', [])),
            'signer': first_field(fields, 'signer'),
            'sig_hashalgo': first_field(fields, 'sig_hashalgo'),
            'imports': imports,
            'import_count': len(imports),
            'import_parse_errors': import_parse_errors,
            'undefined_symbols': undefined,
            'undefined_count': len(undefined),
            'exports': exports,
            'export_count': len(exports),
            'export_orphan_crc_symbols': orphan_crcs,
            'export_missing_crc_symbols': missing_crcs,
            'tool_returncodes': {
                'modinfo': p_modinfo.returncode,
                'modprobe_dump_modversions': p_modver.returncode,
                'nm_u': p_nmu.returncode,
                'nm_a': p_nma.returncode,
                'readelf_sections': p_sec.returncode,
                'readelf_symbols': p_sym.returncode,
                'readelf_header': p_hdr.returncode,
            },
            'raw_evidence': {
                'modinfo': str(Path(str(rawbase) + '.modinfo.txt')),
                'modversions': str(Path(str(rawbase) + '.modversions.txt')),
                'nm_u': str(Path(str(rawbase) + '.nm-u.txt')),
                'nm_a': str(Path(str(rawbase) + '.nm-a.txt')),
                'sections': str(Path(str(rawbase) + '.sections.txt')),
                'symbols': str(Path(str(rawbase) + '.symbols.txt')),
                'elf_header': str(Path(str(rawbase) + '.elf-header.txt')),
            },
        }
        modules.append(row)

    # Vendor export index. Duplicate providers are possible in principle; preserve all.
    vendor_exports = {}
    for mod in modules:
        for sym, ex in mod['exports'].items():
            vendor_exports.setdefault(sym, []).append({
                'module_file': mod['file'], 'module_name': mod['name'],
                'crc': ex.get('crc'), 'export_type': ex.get('export_type'),
                'section': ex.get('section'),
            })

    target_release = evidence.get('target_uts_release', 'UNKNOWN')
    target_vermagic = target_release + ' SMP preempt mod_unload modversions aarch64'
    evidence['expected_target_vermagic_inferred'] = target_vermagic
    target_module_layout = symvers.get('module_layout', {}).get('crc')

    # Compare imports.
    summary_totals = {
        'modules': len(modules),
        'imports_total': 0,
        'kernel_match': 0,
        'kernel_crc_mismatch': 0,
        'kernel_missing_vendor_match': 0,
        'kernel_missing_vendor_crc_mismatch': 0,
        'missing_everywhere': 0,
        'namespace_blocked': 0,
        'gpl_incompatible_kernel_imports': 0,
    }

    for mod in modules:
        summary_totals['imports_total'] += len(mod['imports'])
        licenses = mod['licenses']
        gplok = license_gpl_compatible(licenses)
        cmp_rows = []
        counts = {
            'kernel_match': 0,
            'kernel_crc_mismatch': 0,
            'kernel_missing_vendor_match': 0,
            'kernel_missing_vendor_crc_mismatch': 0,
            'missing_everywhere': 0,
            'namespace_blocked': 0,
            'gpl_incompatible': 0,
            'module_layout_match': None,
        }
        for imp in mod['imports']:
            sym = imp['symbol']
            row = {'symbol': sym, 'import_crc': imp['crc']}
            if sym == 'module_layout':
                row['resolution'] = 'kernel_module_layout'
                row['target_crc'] = target_module_layout
                row['crc_match'] = (imp['crc'] == target_module_layout)
                counts['module_layout_match'] = row['crc_match']
                cmp_rows.append(row)
                continue

            if sym in symvers:
                ks = symvers[sym]
                row.update({
                    'resolution': 'kernel',
                    'target_crc': ks['crc'], 'target_provider': ks['provider'],
                    'target_export_type': ks['export_type'], 'target_namespace': ks['namespace'],
                    'target_symvers_line': ks['line'],
                    'crc_match': imp['crc'] == ks['crc'],
                })
                if row['crc_match']:
                    row['status'] = 'KERNEL_CRC_MATCH'
                    counts['kernel_match'] += 1
                    summary_totals['kernel_match'] += 1
                else:
                    row['status'] = 'KERNEL_CRC_MISMATCH'
                    counts['kernel_crc_mismatch'] += 1
                    summary_totals['kernel_crc_mismatch'] += 1
                if ks['namespace'] and ks['namespace'] not in mod['import_ns']:
                    row['namespace_block'] = True
                    counts['namespace_blocked'] += 1
                    summary_totals['namespace_blocked'] += 1
                else:
                    row['namespace_block'] = False
                if ks['export_type'] == 'EXPORT_SYMBOL_GPL' and not gplok:
                    row['gpl_license_block'] = True
                    counts['gpl_incompatible'] += 1
                    summary_totals['gpl_incompatible_kernel_imports'] += 1
                else:
                    row['gpl_license_block'] = False
            elif sym in vendor_exports:
                providers = vendor_exports[sym]
                row.update({'resolution': 'vendor_module', 'providers': providers})
                exact = [p for p in providers if p.get('crc') == imp['crc']]
                if exact:
                    row['status'] = 'VENDOR_CRC_MATCH'
                    row['selected_provider'] = exact[0]
                    counts['kernel_missing_vendor_match'] += 1
                    summary_totals['kernel_missing_vendor_match'] += 1
                else:
                    row['status'] = 'VENDOR_CRC_MISMATCH'
                    counts['kernel_missing_vendor_crc_mismatch'] += 1
                    summary_totals['kernel_missing_vendor_crc_mismatch'] += 1
            else:
                row['resolution'] = 'unresolved'
                row['status'] = 'MISSING_EVERYWHERE'
                # Diagnostic only: presence in System.map does not mean exportability.
                sm = system_map.get(sym, [])
                row['system_map_types'] = sorted({x['type'] for x in sm})
                row['system_map_present'] = bool(sm)
                row['system_map_ksymtab_present'] = ('__ksymtab_' + sym) in system_map
                counts['missing_everywhere'] += 1
                summary_totals['missing_everywhere'] += 1
            cmp_rows.append(row)

        mod['import_comparison'] = cmp_rows
        mod['comparison_counts'] = counts
        ccls, cdesc = classify_module(mod['file'], load_order)
        mod['firststage_criticality'] = ccls
        mod['firststage_criticality_note'] = cdesc
        mod['gpl_compatible_license'] = gplok

        # Theoretical symbol ABI disregards vermagic/module_layout, because those are separate early gates.
        if counts['kernel_crc_mismatch'] or counts['kernel_missing_vendor_crc_mismatch']:
            sym_status = 'CRC_MISMATCH_PRESENT'
        elif counts['missing_everywhere']:
            sym_status = 'MISSING_SYMBOLS_PRESENT'
        elif counts['namespace_blocked']:
            sym_status = 'NAMESPACE_BLOCK_PRESENT'
        elif counts['gpl_incompatible']:
            sym_status = 'GPL_LICENSE_BLOCK_PRESENT'
        else:
            sym_status = 'SYMBOLS_SATISFIED_BY_KERNEL_OR_VENDOR'
        if counts['missing_everywhere'] and (counts['kernel_crc_mismatch'] or counts['kernel_missing_vendor_crc_mismatch']):
            sym_status = 'MISSING_AND_CRC_MISMATCH_PRESENT'
        mod['symbol_abi_status'] = sym_status
        mod['vermagic_matches_target_inferred'] = (mod['vermagic'] == target_vermagic)
        mod['module_layout_matches_target'] = counts['module_layout_match']
        if not mod['vermagic_matches_target_inferred']:
            mod['static_load_verdict'] = 'NOT_LOADABLE_VERMAGIC_MISMATCH'
        elif mod['module_layout_matches_target'] is False:
            mod['static_load_verdict'] = 'NOT_LOADABLE_MODULE_LAYOUT_CRC_MISMATCH'
        elif sym_status != 'SYMBOLS_SATISFIED_BY_KERNEL_OR_VENDOR':
            mod['static_load_verdict'] = 'NOT_LOADABLE_SYMBOL_ABI_' + sym_status
        else:
            mod['static_load_verdict'] = 'STATIC_ABI_SATISFIED_NOT_BOOT_VERIFIED'

    result = {
        'schema': 'fx3-vendor-abi-matrix/1',
        'evidence': evidence,
        'modules_load_order': modules_load,
        'target_module_layout_crc': target_module_layout,
        'summary_totals': summary_totals,
        'vendor_export_symbol_count': len(vendor_exports),
        'vendor_export_index': vendor_exports,
        'modules': modules,
        'input_count_note': 'frozen manifest/table contains 45 files under vendor/lib/modules; 41 are .ko and 4 are modules metadata files',
    }

    (OUT / 'vendor-modules-extracted.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

    # Compact TSV matrix.
    header = [
        'module', 'load_order', 'vendor_file_rank', 'sha256', 'size_bytes', 'license',
        'vermagic', 'vermagic_target_match', 'module_layout_import_crc',
        'module_layout_target_crc', 'module_layout_match', 'depends_modinfo',
        'depends_modules_dep', 'imports_total', 'kernel_crc_match', 'kernel_crc_mismatch',
        'vendor_crc_match', 'vendor_crc_mismatch', 'missing_everywhere',
        'namespace_blocked', 'gpl_incompatible', 'symbol_abi_status',
        'static_load_verdict', 'firststage_criticality', 'required_for_firststage_boot',
        'primary_minimal_fix', 'raw_modversions_evidence'
    ]
    lines = ['\t'.join(header)]
    for mod in sorted(modules, key=lambda x: (x['load_order'] if x['load_order'] is not None else 999, x['file'])):
        ml_crc = ''
        for imp in mod['imports']:
            if imp['symbol'] == 'module_layout':
                ml_crc = imp['crc']
                break
        c = mod['comparison_counts']
        if mod['static_load_verdict'] == 'NOT_LOADABLE_VERMAGIC_MISMATCH':
            fix = 'use source-level rebuild against pinned 5.15 kernel/Module.symvers; do not strip/override vermagic'
        elif 'MISSING' in mod['symbol_abi_status']:
            fix = 'port/rebuild module and enable or export required symbols; inspect missing list in JSON'
        elif 'CRC_MISMATCH' in mod['symbol_abi_status']:
            fix = 'rebuild against target 5.15 headers/Module.symvers so import CRCs regenerate'
        else:
            fix = 'rebuild/sign module for exact target release; then runtime-test separately'
        required = 'NO'
        # None of the frozen .ko files is a first-stage storage/platform driver.
        vals = [
            mod['file'], str(mod['load_order'] or ''), str(mod['vendor_file_rank'] or ''),
            mod['sha256'], str(mod['size_bytes']), ';'.join(mod['licenses']), mod['vermagic'],
            'YES' if mod['vermagic_matches_target_inferred'] else 'NO', ml_crc,
            target_module_layout or 'UNKNOWN',
            {True: 'YES', False: 'NO', None: 'UNKNOWN'}[mod['module_layout_matches_target']],
            mod['depends_modinfo'], ','.join(mod['depends_modules_dep']), str(mod['import_count']),
            str(c['kernel_match']), str(c['kernel_crc_mismatch']),
            str(c['kernel_missing_vendor_match']), str(c['kernel_missing_vendor_crc_mismatch']),
            str(c['missing_everywhere']), str(c['namespace_blocked']), str(c['gpl_incompatible']),
            mod['symbol_abi_status'], mod['static_load_verdict'], mod['firststage_criticality'], required,
            fix, mod['raw_evidence']['modversions'],
        ]
        lines.append('\t'.join(v.replace('\t', ' ').replace('\n', ' ') for v in vals))
    (OUT / 'module-matrix.tsv').write_text('\n'.join(lines) + '\n', encoding='utf-8')

    # Copy only concise text evidence into output; do not copy input binaries/trees.
    concise = {
        'module_matrix_tsv_sha256': sha256_file(OUT / 'module-matrix.tsv'),
        'vendor_modules_extracted_json_sha256': sha256_file(OUT / 'vendor-modules-extracted.json'),
    }
    (OUT / 'extraction-summary.json').write_text(json.dumps({
        'status': 'ok',
        'module_ko_count': len(files),
        'vendor_lib_modules_file_count': len(list(MODDIR.iterdir())) if MODDIR.exists() else 0,
        'target_release': target_release,
        'target_module_layout_crc': target_module_layout,
        'summary_totals': summary_totals,
        'artifact_hashes': concise,
    }, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'status': 'ok', 'modules': len(files), 'out': str(OUT), 'summary_totals': summary_totals}, ensure_ascii=False))


if __name__ == '__main__':
    sys.exit(main())
