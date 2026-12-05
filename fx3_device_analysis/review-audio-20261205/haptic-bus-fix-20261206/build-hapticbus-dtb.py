#!/usr/bin/env python3
"""Remove the dangling GPI-DMA properties from i2c@a8c000 in the audio DTB.

Base: the validated audio candidate image (amp-bus DTB + TFA firmware).
Only `dmas` and `dma-names` are removed from /soc/i2c@a8c000; every other
property and node is preserved.  The stock DTBO is applied unchanged to prove
the effective tree used at boot has the same two-property delta and keeps the
aw8697 client at 0x5a.
"""
import difflib
import hashlib
import json
import re
import struct
import subprocess
from pathlib import Path

OUT = Path('/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/haptic-bus-fix-20261206')
W = OUT / 'work'
BASE_IMG = Path('/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/tfa-fix-20261205/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-fw.img')
DTBO = Path('/home/bruce/kernel_build/fx3_device_analysis/dtbo/dtbo.0')
DTC = Path('/home/bruce/kernel_build/.kernel-sources/e5-src/scripts/dtc/dtc')
FDTOVERLAY = Path('/home/bruce/kernel_build/.kernel-sources/e5-src/scripts/dtc/fdtoverlay')
CONFIG = Path('/home/bruce/kernel_build/.kernel-sources/e5-src/.config')
PAGE = 4096
BASE_IMG_SHA = '694e954164bcbef32529470646e50b410693167898c5c6ce9c507a713b7a4d2d'
BASE_DTB_SHA = '711e4c2aa3a3de8d9ece60ae0740a384f3b2185e3e9eff1af0521375a360189e'
NODE = 'i2c@a8c000'
DMA = 'dmas = <0x2a8 0x00 0x03 0x03 0x40 0x00 0x2a8 0x01 0x03 0x03 0x40 0x00>;'
DMAN = 'dma-names = "tx\\0rx";'
REQUIRED_LINES = [
    '\t\t\tcompatible = "qcom,i2c-geni";',
    '\t\t\treg = <0xa8c000 0x4000>;',
    '\t\t\tclock-names = "se-clk\\0m-ahb\\0s-ahb";',
    '\t\t\tclocks = <0x16 0x6f 0x16 0x85 0x16 0x86>;',
    '\t\t\tpinctrl-names = "default\\0sleep";',
    '\t\t\tpinctrl-0 = <0x2af>;',
    '\t\t\tpinctrl-1 = <0x2b0>;',
    '\t\t\tqcom,wrapper-core = <0x2a7>;',
    '\t\t\tstatus = "ok";',
]
CHILD = 'aw8697_haptic@5A'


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


def node_block(dts_path, node_name):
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
    deleted, inserted, replaced = [], [], []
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
        fromfile=str(before_path), tofile=str(after_path), n=6))
    out_path.write_text(diff)
    return diff


def validate_two_property_delta(before_text, after_text, label):
    ops, deleted, inserted, replaced = delta_lines(before_text, after_text)
    expected_deleted = ['\t\t\t' + DMA, '\t\t\t' + DMAN]
    if inserted or replaced or deleted != expected_deleted:
        raise ValueError(f'{label}: delta is not exactly the two {NODE} DMA property deletions: ops={ops!r}')
    return {
        'non_equal_opcode_count': len(ops),
        'deleted': deleted,
        'inserted': inserted,
        'replaced': replaced,
    }


def validate_effective_node(dts_path):
    lines, start, end, block = node_block(dts_path, NODE)
    children = direct_children(block)
    direct_dma_props = [line.strip() for line in block if re.match(r'^\t\t\tdma(?:s|-names)\s*=', line)]
    missing_lines = [x.strip() for x in REQUIRED_LINES if x not in [y.rstrip('\n') for y in block]]
    if missing_lines or direct_dma_props:
        raise ValueError(f'effective node validation failed: missing_lines={missing_lines} direct_dma_props={direct_dma_props}')
    if CHILD not in children:
        raise ValueError(f'effective node missing child {CHILD}')
    child_block = []
    in_child = False
    for line in block:
        if line.strip() == f'{CHILD} {{':
            in_child = True
        if in_child:
            child_block.append(line.rstrip('\n'))
            if line.strip() == '};':
                break
    child_text = '\n'.join(child_block)
    for expected in ('compatible = "awinic,aw8697_haptic";', 'reg = <0x5a>;',
                     'irq-gpio = <0x65 0x2f 0x00>;', 'reset-gpio = <0x65 0x48 0x00>;',
                     'qcom,device_id = <0x341>;', 'status = "ok";'):
        if expected not in child_text:
            raise ValueError(f'effective {CHILD} missing {expected!r}')
    return {
        'node': '/soc/' + NODE,
        'status': 'ok',
        'direct_dmas_or_dma_names_present': bool(direct_dma_props),
        'children': children,
        'aw8697_child_present': True,
        'clocks_preserved': True,
        'pinctrl_preserved': True,
        'wrapper_core_preserved': True,
        'compatible_preserved': True,
        'line_span_1_based': [start + 1, end + 1],
    }


def validate_ampbus_node(dts_path, label):
    lines, start, end, block = node_block(dts_path, 'i2c@884000')
    direct_dma_props = [line.strip() for line in block if re.match(r'^\t\t\tdma(?:s|-names)\s*=', line)]
    if direct_dma_props:
        raise ValueError(f'{label}: i2c@884000 still has direct DMA properties {direct_dma_props}')
    return {'node': '/soc/i2c@884000', 'direct_dmas_or_dma_names_present': False}


def main():
    W.mkdir(parents=True, exist_ok=True)
    for path in (BASE_IMG, DTBO, DTC, FDTOVERLAY, CONFIG):
        if not path.is_file():
            raise SystemExit(f'missing required input/tool: {path}')
    config_text = CONFIG.read_text(errors='replace')
    gpi_unset = 'CONFIG_QCOM_GPI_DMA' not in config_text or '# CONFIG_QCOM_GPI_DMA is not set' in config_text

    image = BASE_IMG.read_bytes()
    if sha_bytes(image) != BASE_IMG_SHA:
        raise SystemExit('pinned audio candidate image hash mismatch')
    parts = sections(image)
    if sha_bytes(parts['dtb']) != BASE_DTB_SHA:
        raise SystemExit('pinned audio candidate DTB hash mismatch')

    base_dtb = W / 'audio-base.dtb'
    base_dts = W / 'audio-base.dts'
    base_recompiled = W / 'audio-base-recompiled.dtb'
    patched_dts = W / 'hapticbus-raw.dts'
    patched_dtb = W / 'hapticbus-raw.dtb'
    roundtrip_dts = W / 'hapticbus-roundtrip.dts'
    base_effective_dtb = W / 'audio-effective.dtb'
    base_effective_dts = W / 'audio-effective.dts'
    effective_dtb = W / 'hapticbus-effective.dtb'
    effective_dts = W / 'hapticbus-effective.dts'

    base_dtb.write_bytes(parts['dtb'])
    run([DTC, '-I', 'dtb', '-O', 'dts', '-o', base_dts, base_dtb], W / 'dtc-base-decompile.log')
    base_text = base_dts.read_text()

    lines, start, end, _ = node_block(base_dts, NODE)
    controller_lines = lines[start:end]
    if sum(x.strip() == DMA for x in controller_lines) != 1:
        raise SystemExit(f'expected exactly one dmas property in raw {NODE}')
    if sum(x.strip() == DMAN for x in controller_lines) != 1:
        raise SystemExit(f'expected exactly one dma-names property in raw {NODE}')
    patched_lines = lines[:start] + [x for x in controller_lines if x.strip() not in (DMA, DMAN)] + lines[end:]
    patched_text = ''.join(patched_lines)
    patched_dts.write_text(patched_text)

    run([DTC, '-I', 'dts', '-O', 'dtb', '-o', base_recompiled, base_dts], W / 'dtc-base-recompile.log')
    if base_recompiled.read_bytes() != parts['dtb']:
        raise SystemExit('unmodified base DTS does not recompile byte-identically to the image DTB')

    run([DTC, '-I', 'dts', '-O', 'dtb', '-o', patched_dtb, patched_dts], W / 'dtc-hapticbus-compile.log')
    run([DTC, '-I', 'dtb', '-O', 'dts', '-o', roundtrip_dts, patched_dtb], W / 'dtc-hapticbus-roundtrip.log')
    roundtrip_text = roundtrip_dts.read_text()
    if roundtrip_text != patched_text:
        raise SystemExit('patched DTB roundtrip DTS mismatch')

    raw_delta = validate_two_property_delta(base_text, roundtrip_text, 'raw DTB roundtrip')
    raw_diff = unified_diff(base_dts, roundtrip_dts, base_text, roundtrip_text, W / 'hapticbus-dtb.diff')
    raw_ampbus = validate_ampbus_node(roundtrip_dts, 'raw hapticbus DTB')

    run([FDTOVERLAY, '-i', base_dtb, '-o', base_effective_dtb, DTBO], W / 'fdtoverlay-base.log')
    run([FDTOVERLAY, '-i', patched_dtb, '-o', effective_dtb, DTBO], W / 'fdtoverlay-hapticbus.log')
    run([DTC, '-I', 'dtb', '-O', 'dts', '-o', base_effective_dts, base_effective_dtb], W / 'dtc-base-effective-decompile.log')
    run([DTC, '-I', 'dtb', '-O', 'dts', '-o', effective_dts, effective_dtb], W / 'dtc-hapticbus-effective-decompile.log')
    base_effective_text = base_effective_dts.read_text()
    effective_text = effective_dts.read_text()
    effective_delta = validate_two_property_delta(base_effective_text, effective_text, 'effective stock-DTBO tree')
    effective_diff = unified_diff(base_effective_dts, effective_dts, base_effective_text, effective_text, W / 'hapticbus-effective.diff')
    effective_node = validate_effective_node(effective_dts)
    effective_ampbus = validate_ampbus_node(effective_dts, 'effective stock-DTBO tree')
    raw_ampbus2 = validate_ampbus_node(base_dts, 'raw audio base DTB')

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
            'node': '/soc/' + NODE,
            'dmas': DMA,
            'dma_names': DMAN,
            'dma_supplier_phandle': '0x2a8 (/soc/qcom,gpi-dma@a00000, gpi_dma1, in the stock tree)',
            'why': 'CONFIG_QCOM_GPI_DMA is unset, so the gpi-dma supplier never probes and the i2c adapter stays in devices_deferred',
        },
        'artifacts': {
            'base_dts': {'path': str(base_dts), 'sha256': sha_path(base_dts), 'size': base_dts.stat().st_size},
            'patched_dts': {'path': str(patched_dts), 'sha256': sha_path(patched_dts), 'size': patched_dts.stat().st_size},
            'patched_dtb': {'path': str(patched_dtb), 'sha256': sha_path(patched_dtb), 'size': patched_dtb.stat().st_size},
            'roundtrip_dts': {'path': str(roundtrip_dts), 'sha256': sha_path(roundtrip_dts), 'size': roundtrip_dts.stat().st_size},
            'base_effective_dtb': {'path': str(base_effective_dtb), 'sha256': sha_path(base_effective_dtb), 'size': base_effective_dtb.stat().st_size},
            'hapticbus_effective_dtb': {'path': str(effective_dtb), 'sha256': sha_path(effective_dtb), 'size': effective_dtb.stat().st_size},
            'hapticbus_effective_dts': {'path': str(effective_dts), 'sha256': sha_path(effective_dts), 'size': effective_dts.stat().st_size},
            'raw_diff': {'path': str(W / 'hapticbus-dtb.diff'), 'sha256': sha_path(W / 'hapticbus-dtb.diff')},
            'effective_diff': {'path': str(W / 'hapticbus-effective.diff'), 'sha256': sha_path(W / 'hapticbus-effective.diff')},
        },
        'checks': {
            'base_image_sha256_pinned': True,
            'base_dtb_extracted_from_image': True,
            'unmodified_base_recompiles_byte_identical': True,
            'patched_roundtrip_dts_exact': True,
            'raw_delta_exactly_two_property_deletions': raw_delta,
            'stock_dtbo_unmodified_input': True,
            'effective_delta_exactly_two_property_deletions': effective_delta,
            'effective_i2c_a8c000_validated': effective_node,
            'effective_i2c_884000_ampbus_fix_preserved': effective_ampbus,
            'raw_i2c_884000_ampbus_fix_preserved': raw_ampbus2,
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
