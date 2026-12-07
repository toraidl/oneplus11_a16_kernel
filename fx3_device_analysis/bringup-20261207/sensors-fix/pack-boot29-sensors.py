#!/usr/bin/env python3
"""Pack and validate boot-integrated-29-sensors.img.

Change set (single item):
  base DTB /soc/qcom,msm_fastrpc gains the boolean property
  'qcom,fastrpc-slpi-sensors-pdr'.

Everything else - kernel Image, ramdisk (incl. all 5.15 modules and the
bootconfig footer), boot header fields other than the DTB size, the DTB
contents outside that one property, and the boot command line - must stay
bit-for-bit identical to the base image.

Inputs are pinned by SHA-256; the output is verified by readback and by a
property-level diff of both the raw DTB and the DTBO-merged (effective)
DT.  No device access happens here.

Usage:
    ./pack-boot29-sensors.py                # base = boot-28-enforcing
    ./pack-boot29-sensors.py --base 27      # base = boot-27-enforcing
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
HERE = Path(__file__).resolve().parent
BRINGUP = HERE.parent

DTC = ROOT / 'fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/scripts/dtc/dtc'
OVERLAY = ROOT / 'fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/scripts/dtc/fdtoverlay'
DTBO = ROOT / 'fx3_device_analysis/dtbo/dtbo.0'

BASES = {
    '28': (
        BRINGUP / 'boot28/boot-integrated-28-enforcing.img',
        '802db247a7b23a16d6d40e386b0aad2a139d076d7ba402e0514ef45619b3857d',
        90_685_440,
    ),
    '27': (
        BRINGUP / 'enforcing-fix/boot-integrated-27-enforcing.img',
        '5068085ca161e21550077a8543cfab6aca0424485df492491b868ba6680f984e',
        90_791_936,
    ),
}

IMAGE_NAME = 'boot-integrated-29-sensors.img'
CAP = 100_663_296
PAGE = 4096

NODE = 'qcom,msm_fastrpc'
PATH_IN_DTS = '/soc/qcom,msm_fastrpc'
NEW_PROP = 'qcom,fastrpc-slpi-sensors-pdr'
ANCHOR_PROP = 'qcom,fastrpc-adsp-sensors-pdr'

WORK = HERE / 'work'
OUT = HERE / 'out'


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def need(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit(f'FAIL: {message}')


def run(args: list) -> str:
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout + proc.stderr)
        raise SystemExit(f'FAIL: command failed: {" ".join(map(str, args))}')
    return proc.stdout


def boot_parts(image: bytes) -> dict:
    need(image[:8] == b'ANDROID!', 'Android boot magic missing')
    page = struct.unpack_from('<I', image, 36)[0]
    version = struct.unpack_from('<I', image, 40)[0]
    header = struct.unpack_from('<I', image, 1644)[0]
    need((page, version, header) == (PAGE, 2, 1660),
         f'unexpected boot header: {(page, version, header)}')
    fields = {'kernel': 8, 'ramdisk': 16, 'second': 24,
              'recovery_dtbo': 1632, 'dtb': 1648}
    sizes = {name: struct.unpack_from('<I', image, off)[0]
             for name, off in fields.items()}
    pos = PAGE
    parts = {'_sizes': sizes}
    for name in ('kernel', 'ramdisk', 'second', 'recovery_dtbo', 'dtb'):
        size = sizes[name]
        parts[name] = image[pos:pos + size]
        pos += (size + PAGE - 1) & ~(PAGE - 1)
    need(pos == len(image), f'boot image extent mismatch: {pos} != {len(image)}')
    return parts


def pad(blob: bytes, alignment: int = PAGE) -> bytes:
    return blob + bytes(-len(blob) % alignment)


def decompile(dtb: Path, dts: Path) -> str:
    run([str(DTC), '-s', '-I', 'dtb', '-O', 'dts', '-o', str(dts), str(dtb)])
    return dts.read_text()


def merge_dtbo(dtb: Path, out: Path) -> None:
    run([str(OVERLAY), '-i', str(dtb), '-o', str(out), str(DTBO)])


def differing_lines(before: str, after: str):
    delta = list(difflib.unified_diff(
        before.splitlines(True), after.splitlines(True),
        fromfile='before', tofile='after', n=2))
    added = [ln[1:] for ln in delta if ln.startswith('+') and not ln.startswith('+++')]
    removed = [ln[1:] for ln in delta if ln.startswith('-') and not ln.startswith('---')]
    return added, removed, delta


# --------------------------------------------------------------------------
# DTB patch
# --------------------------------------------------------------------------
def patch_dts(old_dts: str) -> tuple[str, str]:
    lines = old_dts.splitlines(keepends=True)

    node_starts = [i for i, ln in enumerate(lines)
                   if ln.rstrip('\n').lstrip('\t') == f'{NODE} {{']
    need(len(node_starts) == 1, f'expected exactly one {NODE} node, saw {len(node_starts)}')
    start = node_starts[0]

    # Property list ends at the first line that closes this node.
    depth = 0
    end = None
    for i in range(start, len(lines)):
        depth += lines[i].count('{') - lines[i].count('}')
        if depth == 0:
            end = i
            break
    need(end is not None, f'unbalanced braces after {NODE}')

    body = lines[start + 1:end]
    need(not any(ln.strip().startswith(NEW_PROP) for ln in body),
         f'{NEW_PROP} already present in {PATH_IN_DTS}')

    anchors = [i for i, ln in enumerate(body)
               if ln.strip() == f'{ANCHOR_PROP};']
    need(len(anchors) == 1, f'expected one {ANCHOR_PROP} anchor, saw {len(anchors)}')
    a = anchors[0]
    indent = body[a][:len(body[a]) - len(body[a].lstrip('\t'))]
    body.insert(a + 1, f'{indent}{NEW_PROP};\n')

    new = ''.join(lines[:start + 1] + body + lines[end:])
    return new, indent


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', choices=sorted(BASES), default='28')
    args = ap.parse_args()

    base_path, base_sha, base_size = BASES[args.base]
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    for tool in (DTC, OVERLAY, DTBO, base_path):
        need(Path(tool).exists(), f'missing input: {tool}')

    baseline = base_path.read_bytes()
    need(len(baseline) == base_size, f'base size mismatch: {len(baseline)}')
    need(sha(baseline) == base_sha, 'base image digest mismatch')
    base = boot_parts(baseline)
    need(not base['second'] and not base['recovery_dtbo'],
         'unexpected second/recovery_dtbo section')

    # ---- raw DTB: decompile, patch, recompile ----
    base_dtb = WORK / f'base-{args.base}.dtb'
    base_dtb.write_bytes(bytes(base['dtb']))
    base_dts_path = WORK / f'base-{args.base}.dts'
    base_dts = decompile(base_dtb, base_dts_path)

    new_dts, indent = patch_dts(base_dts)
    new_dts_path = WORK / 'patched.dts'
    new_dts_path.write_text(new_dts)
    patched_dtb = WORK / 'patched.dtb'
    run([str(DTC), '-@', '-I', 'dts', '-O', 'dtb', '-o', str(patched_dtb), str(new_dts_path)])
    patched_blob = patched_dtb.read_bytes()
    need(patched_blob[:4] == b'\xd0\x0d\xfe\xed', 'patched DTB magic missing')
    need(struct.unpack_from('>I', patched_blob, 4)[0] == len(patched_blob),
         'patched DTB totalsize mismatch')

    # Confirm the patch is a single property addition in the raw DTB.
    raw_back = WORK / 'patched-readback.dts'
    patched_dts = decompile(patched_dtb, raw_back)
    added, removed, raw_delta = differing_lines(base_dts, patched_dts)
    want_line = f'{indent}{NEW_PROP};\n'
    need(removed == [], f'raw DTB patch removed lines: {removed!r}')
    need(added == [want_line], f'raw DTB patch added {added!r}, expected [{want_line!r}]')

    # The added property must sit directly inside the msm_fastrpc node.
    patched_lines = patched_dts.splitlines(keepends=True)
    pos = patched_lines.index(want_line)
    owner = next(ln.strip() for ln in reversed(patched_lines[:pos])
                 if ln.strip().endswith('{'))
    need(owner == f'{NODE} {{', f'property landed in {owner!r}, not {NODE}')

    # ---- effective DTB (base + stock DTBO) ----
    base_eff = WORK / 'base-effective.dtb'
    new_eff = WORK / 'patched-effective.dtb'
    merge_dtbo(base_dtb, base_eff)
    merge_dtbo(patched_dtb, new_eff)
    base_eff_dts = decompile(base_eff, WORK / 'base-effective.dts')
    new_eff_dts = decompile(new_eff, WORK / 'patched-effective.dts')
    eff_added, eff_removed, _ = differing_lines(base_eff_dts, new_eff_dts)
    need(eff_removed == [], f'effective DTB patch removed lines: {eff_removed!r}')
    need(eff_added == [want_line], f'effective DTB added {eff_added!r}, expected [{want_line!r}]')

    # ---- assemble the boot image ----
    header = bytearray(baseline[:PAGE])
    struct.pack_into('<I', header, 16, len(base['ramdisk']))
    struct.pack_into('<I', header, 1648, len(patched_blob))
    image = bytes(header) + pad(bytes(base['kernel'])) + pad(bytes(base['ramdisk'])) \
        + pad(patched_blob)

    need(len(image) <= CAP, f'image exceeds partition cap: {len(image)} > {CAP}')

    # ---- readback ----
    final = boot_parts(image)
    need(bytes(final['kernel']) == bytes(base['kernel']), 'kernel changed')
    need(bytes(final['ramdisk']) == bytes(base['ramdisk']), 'ramdisk changed')
    need(bytes(final['dtb']) == patched_blob, 'dtb readback mismatch')
    need(image[:PAGE] != baseline[:PAGE], 'header not updated (dtb size)')
    guard = bytearray(baseline[:PAGE])
    struct.pack_into('<I', guard, 16, len(base['ramdisk']))
    struct.pack_into('<I', guard, 1648, len(patched_blob))
    need(bytes(guard) == image[:PAGE], 'header delta larger than the two size fields')

    final_eff = WORK / 'final-effective.dtb'
    (WORK / 'final.dtb').write_bytes(bytes(final['dtb']))
    merge_dtbo(WORK / 'final.dtb', final_eff)
    final_eff_dts = decompile(final_eff, WORK / 'final-effective.dts')
    f_added, f_removed, _ = differing_lines(base_eff_dts, final_eff_dts)
    need(f_removed == [] and f_added == [want_line],
         f'final effective DT diff unexpected: +{f_added!r} -{f_removed!r}')

    # ---- write outputs ----
    image_path = OUT / IMAGE_NAME
    image_path.write_bytes(image)
    diff_path = OUT / 'DT-PATCH.diff'
    diff_path.write_text(''.join(raw_delta))

    validation = {
        'pass': True,
        'base_image': str(base_path.relative_to(ROOT)),
        'base_sha256': base_sha,
        'base_size_bytes': len(baseline),
        'image': str(image_path.relative_to(HERE)),
        'image_sha256': sha(image),
        'image_size_bytes': len(image),
        'headroom_bytes': CAP - len(image),
        'dtb': {
            'path': PATH_IN_DTS,
            'added_property': NEW_PROP,
            'property_is_boolean': True,
            'anchor_property': ANCHOR_PROP,
            'kept_property': ANCHOR_PROP,
            'base_dtb_size': len(bytes(base['dtb'])),
            'new_dtb_size': len(patched_blob),
            'raw_diff': {'added': [line.rstrip('\n') for line in added],
                         'removed': [line.rstrip('\n') for line in removed]},
            'effective_diff': {'added': [line.rstrip('\n') for line in eff_added],
                               'removed': [line.rstrip('\n') for line in eff_removed]},
        },
        'unchanged': {
            'kernel_sha256': sha(bytes(base['kernel'])),
            'ramdisk_sha256': sha(bytes(base['ramdisk'])),
            'cmdline_sha256': sha(image[64:64 + 512].split(b'\x00', 1)[0]),
            'cmdline': image[64:64 + 512].split(b'\x00', 1)[0].decode(),
        },
    }
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')

    sums = [
        (sha(image), image_path.relative_to(HERE)),
        (sha((OUT / 'validation.json').read_bytes()), (OUT / 'validation.json').relative_to(HERE)),
        (sha(diff_path.read_bytes()), diff_path.relative_to(HERE)),
        (sha(Path(__file__).read_bytes()), Path(__file__).name),
        (sha((HERE / 'dt/qcom-fastrpc-slpi-sensors-pdr.dtsi').read_bytes()), 'dt/qcom-fastrpc-slpi-sensors-pdr.dtsi'),
    ]
    for extra in ('SENSORS_FIX_REPORT.md', 'SENSORS_FIX_REPORT-boot19-superseded.md',
                  'live-test-boot29.sh'):
        path = HERE / extra
        if path.exists():
            sums.append((sha(path.read_bytes()), extra))
    (HERE / 'SHA256SUMS').write_text(
        ''.join(f'{digest}  {name}\n' for digest, name in sums))

    print(json.dumps(validation, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
