#!/usr/bin/env python3
"""Build and validate the narrow i2c@884000 GPI-DMA DTB repair offline.

The base DTB is extracted from the pinned KGSL candidate boot image, not copied
from another delivery.  Only the controller's dmas and dma-names properties are
removed; the stock DTBO is applied unchanged for effective-tree validation.
"""
import difflib
import hashlib
import json
import re
import struct
import subprocess
from pathlib import Path

OUT = Path('/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix')
W = OUT / 'work'
BASE_IMG = Path('/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img')
DTBO = Path('/home/bruce/kernel_build/fx3_device_analysis/dtbo/dtbo.0')
DTC = Path('/tmp/e5d9-v8-kernel-out/scripts/dtc/dtc')
FDTOVERLAY = Path('/tmp/e5d9-v8-kernel-out/scripts/dtc/fdtoverlay')
CONFIG = Path('/home/bruce/kernel_build/.kernel-sources/e5-src/.config')
PAGE = 4096
BASE_IMG_SHA = '31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2'
BASE_DTB_SHA = '3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2'
DMA = 'dmas = <0x2c6 0x00 0x01 0x03 0x40 0x00 0x2c6 0x01 0x01 0x03 0x40 0x00>;'
DMAN = 'dma-names = "tx\\0rx";'
REQUIRED_CHILDREN = {
    'tfa98xx@34',
    'tfa98xx@35',
    'fsa4480@42',
    'nq@64',
    'qcom,smb1390@10',
    'qcom,smb1390_slave@18',
}


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha_path(path):
    return sha_bytes(path.read_bytes())


def run(cmd, log):
    with open(log, 'w') as fh:
        subprocess.run([str(x) for x in cmd], check=True, stdout=fh, stderr=subprocess.STDOUT)


def sections(image):
    if image[:8] != b'ANDROID!':
        raise ValueError('missing ANDROID! magic')
    page = struct.unpack_from('<I', image, 36)[0]
    version = struct.unpack_from('<I', image, 40)[0]
    header_size = struct.unpack_from('<I', image, 1644)[0]
    if (page, version, header_size) != (PAGE, 2, 1660):
        raise ValueError(f'unexpected boot header page={page} version={version} header={header_size}')
    sizes = {name: struct.unpack_from('<I', image, off)[0] for name, off in (
        ('kernel', 8), ('ramdisk', 16), ('second', 24), ('recovery_dtbo', 1632), ('dtb', 1648))}
    out = {'_sizes': sizes}
    off = PAGE
    for name in ('kernel', 'ramdisk', 'second', 'recovery_dtbo', 'dtb'):
        size = sizes[name]
        out[name] = image[off:off + size]
        off += (size + PAGE - 1) // PAGE * PAGE
    out['_end'] = off
    return out


def node_span(lines, node_name):
    starts = [i for i, line in enumerate(lines) if line.strip() == f'{node_name} {{']
    if len(starts) != 1:
        raise ValueError(f'expected exactly one {node_name} node, found {len(starts)}')
    start = starts[0]
    for end in range(start + 1, len(lines)):
        if lines[end].rstrip('\n') == '\t\t};':
            return start, end
    raise ValueError(f'no controller closing brace found for {node_name}')


def node_block(dts_path, node_name='i2c@884000'):
    lines = dts_path.read_text().splitlines(True)
    start, end = node_span(lines, node_name)
    return lines, start, end, lines[start:end + 1]


def direct_children(block):
    children = []
    for line in block:
        if line.startswith('\t\t\t') and not line.startswith('\t\t\t\t') and line.strip().endswith('{'):
            children.append(line.strip()[:-2])
    return children


def delta_lines(before_text, after_text):
    before = before_text.splitlines()
    after = after_text.splitlines()
    matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
    ops = [op for op in matcher.get_opcodes() if op[0] != 'equal']
    deleted = []
    inserted = []
    replaced = []
    for tag, a0, a1, b0, b1 in ops:
        if tag == 'delete':
            deleted.extend(before[a0:a1])
        elif tag == 'insert':
            inserted.extend(after[b0:b1])
        elif tag == 'replace':
            replaced.append({'before': before[a0:a1], 'after': after[b0:b1]})
    return ops, deleted, inserted, replaced


def unified_diff(before_path, after_path, before_text, after_text, out_path):
    diff = ''.join(difflib.unified_diff(
        before_text.splitlines(True), after_text.splitlines(True),
        fromfile=str(before_path), tofile=str(after_path), n=5))
    out_path.write_text(diff)
    return diff


def validate_two_property_delta(before_text, after_text, label):
    ops, deleted, inserted, replaced = delta_lines(before_text, after_text)
    expected_deleted = [
        '\t\t\t' + DMA,
        '\t\t\t' + DMAN,
    ]
    if inserted or replaced or deleted != expected_deleted:
        raise ValueError(f'{label}: delta is not exactly the two i2c@884000 DMA property deletions: ops={ops!r}')
    return {
        'non_equal_opcode_count': len(ops),
        'deleted': deleted,
        'inserted': inserted,
        'replaced': replaced,
    }


def validate_effective_node(dts_path):
    lines, start, end, block = node_block(dts_path)
    text = ''.join(block)
    children = direct_children(block)
    required_lines = [
        '\t\t\tcompatible = "qcom,i2c-geni";',
        '\t\t\tclock-names = "se-clk\\0m-ahb\\0s-ahb";',
        '\t\t\tclocks = <0x16 0x79 0x16 0x87 0x16 0x88>;',
        '\t\t\tpinctrl-names = "default\\0sleep";',
        '\t\t\tpinctrl-0 = <0x2c9>;',
        '\t\t\tpinctrl-1 = <0x2ca>;',
        '\t\t\tqcom,wrapper-core = <0x2c3>;',
        '\t\t\tstatus = "ok";',
    ]
    missing_lines = [x.strip() for x in required_lines if x not in [y.rstrip('\n') for y in block]]
    direct_dma_props = [line.strip() for line in block if re.match(r'^\t\t\tdma(?:s|-names)\s*=', line)]
    missing_children = sorted(REQUIRED_CHILDREN - set(children))
    if missing_lines or direct_dma_props or missing_children:
        raise ValueError(
            f'effective node validation failed: missing_lines={missing_lines} '
            f'direct_dma_props={direct_dma_props} missing_children={missing_children}')
    return {
        'node': '/soc/i2c@884000',
        'status': 'ok',
        'direct_dmas_or_dma_names_present': bool(direct_dma_props),
        'children': children,
        'required_children': sorted(REQUIRED_CHILDREN),
        'all_required_children_present': not missing_children,
        'clocks_preserved': True,
        'pinctrl_preserved': True,
        'wrapper_core_preserved': True,
        'compatible_preserved': True,
        'line_span_1_based': [start + 1, end + 1],
    }


def main():
    W.mkdir(parents=True, exist_ok=True)
    for path in (BASE_IMG, DTBO, DTC, FDTOVERLAY, CONFIG):
        if not path.is_file():
            raise SystemExit(f'missing required input/tool: {path}')
    config_text = CONFIG.read_text(errors='replace')
    gpi_unset = ('CONFIG_QCOM_GPI_DMA' not in config_text or
                 '# CONFIG_QCOM_GPI_DMA is not set' in config_text)

    image = BASE_IMG.read_bytes()
    if sha_bytes(image) != BASE_IMG_SHA:
        raise SystemExit('pinned KGSL candidate image hash mismatch')
    parts = sections(image)
    if sha_bytes(parts['dtb']) != BASE_DTB_SHA:
        raise SystemExit('pinned KGSL candidate DTB hash mismatch')

    base_dtb = W / 'kgsl-base.dtb'
    base_dts = W / 'kgsl-base.dts'
    base_recompiled = W / 'kgsl-base-recompiled.dtb'
    patched_dts = W / 'ampbus-raw.dts'
    patched_dtb = W / 'ampbus-raw.dtb'
    roundtrip_dts = W / 'ampbus-roundtrip.dts'
    base_effective_dtb = W / 'base-effective.dtb'
    base_effective_dts = W / 'base-effective.dts'
    effective_dtb = W / 'ampbus-effective.dtb'
    effective_dts = W / 'ampbus-effective.dts'

    base_dtb.write_bytes(parts['dtb'])
    run([DTC, '-I', 'dtb', '-O', 'dts', '-o', base_dts, base_dtb], W / 'dtc-base-decompile.log')
    base_text = base_dts.read_text()

    lines, start, end, _ = node_block(base_dts)
    controller_lines = lines[start:end]
    if sum(x.strip() == DMA for x in controller_lines) != 1:
        raise SystemExit('expected exactly one dmas property in raw i2c@884000')
    if sum(x.strip() == DMAN for x in controller_lines) != 1:
        raise SystemExit('expected exactly one dma-names property in raw i2c@884000')
    patched_lines = lines[:start] + [x for x in controller_lines if x.strip() not in (DMA, DMAN)] + lines[end:]
    patched_text = ''.join(patched_lines)
    patched_dts.write_text(patched_text)

    run([DTC, '-I', 'dts', '-O', 'dtb', '-o', base_recompiled, base_dts], W / 'dtc-base-recompile.log')
    if base_recompiled.read_bytes() != parts['dtb']:
        raise SystemExit('unmodified base DTS does not recompile byte-identically to the image DTB')

    run([DTC, '-I', 'dts', '-O', 'dtb', '-o', patched_dtb, patched_dts], W / 'dtc-ampbus-compile.log')
    run([DTC, '-I', 'dtb', '-O', 'dts', '-o', roundtrip_dts, patched_dtb], W / 'dtc-ampbus-roundtrip.log')
    roundtrip_text = roundtrip_dts.read_text()
    if roundtrip_text != patched_text:
        raise SystemExit('patched DTB roundtrip DTS mismatch')

    raw_delta = validate_two_property_delta(base_text, roundtrip_text, 'raw DTB roundtrip')
    raw_diff = unified_diff(base_dts, roundtrip_dts, base_text, roundtrip_text, W / 'ampbus-dtb.diff')

    run([FDTOVERLAY, '-i', base_dtb, '-o', base_effective_dtb, DTBO], W / 'fdtoverlay-base.log')
    run([FDTOVERLAY, '-i', patched_dtb, '-o', effective_dtb, DTBO], W / 'fdtoverlay-ampbus.log')
    run([DTC, '-I', 'dtb', '-O', 'dts', '-o', base_effective_dts, base_effective_dtb], W / 'dtc-base-effective-decompile.log')
    run([DTC, '-I', 'dtb', '-O', 'dts', '-o', effective_dts, effective_dtb], W / 'dtc-ampbus-effective-decompile.log')
    base_effective_text = base_effective_dts.read_text()
    effective_text = effective_dts.read_text()
    effective_delta = validate_two_property_delta(base_effective_text, effective_text, 'effective stock-DTBO tree')
    effective_diff = unified_diff(base_effective_dts, effective_dts, base_effective_text, effective_text, W / 'ampbus-effective.diff')
    effective_node = validate_effective_node(effective_dts)

    result = {
        'result': 'PASS',
        'device_access': 'none; offline extraction, compile, overlay and decompile only',
        'base_image': str(BASE_IMG),
        'base_image_sha256': BASE_IMG_SHA,
        'base_dtb_sha256': sha_path(base_dtb),
        'base_dtb_size': base_dtb.stat().st_size,
        'config_qcom_gpi_dma_absent_or_unset': gpi_unset,
        'tools': {'dtc': str(DTC), 'fdtoverlay': str(FDTOVERLAY), 'stock_dtbo': str(DTBO), 'stock_dtbo_sha256': sha_path(DTBO)},
        'removed_properties': {
            'node': '/soc/i2c@884000',
            'dmas': DMA,
            'dma_names': DMAN,
            'dma_supplier_phandle': '0x2c6 (/soc/qcom,gpi-dma@800000 in the stock tree)',
        },
        'artifacts': {
            'base_dts': {'path': str(base_dts), 'sha256': sha_path(base_dts), 'size': base_dts.stat().st_size},
            'patched_dts': {'path': str(patched_dts), 'sha256': sha_path(patched_dts), 'size': patched_dts.stat().st_size},
            'patched_dtb': {'path': str(patched_dtb), 'sha256': sha_path(patched_dtb), 'size': patched_dtb.stat().st_size},
            'roundtrip_dts': {'path': str(roundtrip_dts), 'sha256': sha_path(roundtrip_dts), 'size': roundtrip_dts.stat().st_size},
            'base_effective_dtb': {'path': str(base_effective_dtb), 'sha256': sha_path(base_effective_dtb), 'size': base_effective_dtb.stat().st_size},
            'ampbus_effective_dtb': {'path': str(effective_dtb), 'sha256': sha_path(effective_dtb), 'size': effective_dtb.stat().st_size},
            'ampbus_effective_dts': {'path': str(effective_dts), 'sha256': sha_path(effective_dts), 'size': effective_dts.stat().st_size},
            'raw_diff': {'path': str(W / 'ampbus-dtb.diff'), 'sha256': sha_path(W / 'ampbus-dtb.diff')},
            'effective_diff': {'path': str(W / 'ampbus-effective.diff'), 'sha256': sha_path(W / 'ampbus-effective.diff')},
        },
        'checks': {
            'base_image_sha256_pinned': True,
            'base_dtb_extracted_from_image': True,
            'unmodified_base_recompiles_byte_identical': True,
            'patched_roundtrip_dts_exact': True,
            'raw_delta_exactly_two_property_deletions': raw_delta,
            'stock_dtbo_unmodified_input': True,
            'effective_delta_exactly_two_property_deletions': effective_delta,
            'effective_i2c884000_validated': effective_node,
            'patched_dtb_smaller_than_base': patched_dtb.stat().st_size < base_dtb.stat().st_size,
            'dtb_size_reduction': base_dtb.stat().st_size - patched_dtb.stat().st_size,
        },
        'diffs': {
            'raw_unified_diff': raw_diff,
            'effective_unified_diff': effective_diff,
        },
    }
    (OUT / 'dtb-validation.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps({
        'result': 'PASS',
        'patched_dtb': str(patched_dtb),
        'patched_dtb_sha256': sha_path(patched_dtb),
        'patched_dtb_size': patched_dtb.stat().st_size,
        'effective_dtb_sha256': sha_path(effective_dtb),
        'dtb_size_reduction': base_dtb.stat().st_size - patched_dtb.stat().st_size,
    }, indent=2))


if __name__ == '__main__':
    main()
