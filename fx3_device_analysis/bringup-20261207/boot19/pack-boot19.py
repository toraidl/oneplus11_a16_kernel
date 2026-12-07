#!/usr/bin/env python3
"""Assemble and validate the exact boot19 change set offline."""
from collections import Counter
import difflib
import gzip
import json
from pathlib import Path
import re
import runpy
import struct
import subprocess

OUT = Path(__file__).resolve().parent
F = OUT.parents[1]
WORK = OUT / 'work' / 'pack'
REVIEW = F / 'review-integrated-20261206'
BASE = REVIEW / 'impl-wifi18/boot-integrated-18-wifinative.img'
DONOR = REVIEW / 'impl-audio16/boot-integrated-16-audiofix.img'
KBUILD = F / 'review-ksu-20261205/build-v3.2.2/out-ksu'
DTC = KBUILD / 'scripts/dtc/dtc'
OVERLAY = KBUILD / 'scripts/dtc/fdtoverlay'
STOCK = F / 'dtbo/dtbo.0'
LLVM = F.parent / 'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin'
IMAGE = OUT / 'boot-integrated-19-bringup.img'
CAP = 100_663_296
PAGE = 4096
BASE_SHA = 'f065ba8ce5add5e5b21f6c672cb9d3e43da331bf9fab94bd8f9ccc420eb3b688'
DONOR_SHA = '80fe1dad687dee60e030b07797414eaf8f76e8fa5d22f1e3405c3342e2050a8e'
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
MOD = b'lib/modules/5.15/'
PERSIST = b'fx3-persist.sh'
TRAILER = b'TRAILER!!!'
AUDIO = {
    'audio_extend_dlkm.ko': 'ab5c0ec530e0e79c86008986cff9737de1de8e3776643fa202a790d9e4ae70b8',
    'machine_dlkm.ko': 'f1892ae4b369071276e15391e2463840555034883c4765be0612249ca2b25fdf',
    'q6_dlkm.ko': 'fe1e991af2e31b0e7f329ce28a0f2cf229e7f453ed13bdddb96059c739ac054c',
}
EARLY = {
    'oplus_kmsg_wb.ko': '',
    'zsmalloc.ko': '',
    'zram.ko': ' zsmalloc.ko',
    'msm-tsens-driver.ko': ' qcom-scm.ko qcom_ipc_logging.ko',
    'sensors_ssc.ko': '',
}
LATE = {
    '15-fingerprint_spi.ko': 'oplus_fp_common.ko',
    'goodix_optical_fp.ko': 'goodix_optical_fp.ko',
    '94-msm_geni_serial.ko': 'msm_geni_serial.ko',
    '95-btpower.ko': 'btpower.ko',
}
HELPER = runpy.run_path(str(REVIEW / 'impl-probefix3/pack-integrated-probefix3.py'))
sha, need, boot_parts, split_footer, parse_cpio, cpio_record, as_map, tree_diffs = (
    HELPER[name] for name in (
        'sha', 'need', 'boot_parts', 'split_footer', 'parse_cpio', 'cpio_record',
        'as_map', 'tree_diffs',
    )
)
parse_dts = runpy.run_path(str(REVIEW / 'impl-wifi18/pack-wifi18.py'))['parse_dts']
WDOG = r'"qcom,wdog\0qcom,err-fatal\0qcom,proxy-unvote\0qcom,err-ready\0qcom,stop-ack"'
PAS_IRQ = r'"wdog\0fatal\0handover\0ready\0stop-ack"'
PAS = {
    'interrupt-names': (WDOG, PAS_IRQ),
    'qcom,smem-state-names': ('"qcom,force-stop"', '"stop"'),
    'qcom,signal-aop': ('<boolean>', None),
    'mboxes': ('<0x02 0x00>', None),
}
DT_CHANGES = {
    '/soc/qcom,cpufreq-hw': {
        'compatible': ('"qcom,cpufreq-hw-epss"', '"qcom,cpufreq-epss"'),
        'clocks': ('<0x15 0x00 0x16 0xd1>', '<0x15 0x00 0x16 0x00>'),
    },
    '/soc/qcom,qup_uart@998000': {
        'clocks': ('<0x16 0x64 0x16 0x84 0x16 0x85>', '<0x16 0x63 0x16 0x83 0x16 0x84>'),
    },
    '/soc/qcom,qup_uart@a90000': {
        'clocks': ('<0x16 0x72 0x16 0x86 0x16 0x87>', '<0x16 0x71 0x16 0x85 0x16 0x86>'),
    },
    '/soc/qcom,ssc@5c00000': {
        **PAS,
        'mbox-names': ('"slpi-pil"', None),
        'compatible': ('"qcom,pil-tz-generic"', '"qcom,kona-slpi-pas"'),
        'reg-names': (None, r'"vdd_cx\0vdd_mx"'),
        'vdd_cx-uV-uA': (None, '<0x180 0x00>'),
        'vdd_mx-uV-uA': (None, '<0x180 0x00>'),
        'phandle': (None, '<0x642>'),
    },
    '/soc/qcom,msm-ssc-sensors': {'qcom,rproc-handle': (None, '<0x642>')},
    '/soc/qcom,turing@8300000': {
        **PAS,
        'mbox-names': ('"cdsp-pil"', None),
        'compatible': ('"qcom,pil-tz-generic"', '"qcom,kona-cdsp-pas"'),
        'reg-names': (None, '"vdd_cx"'),
        'vdd_cx-uV-uA': (None, '<0x180 0x186a0>'),
    },
    '/soc/i2c@984000': {
        'dma-names': (r'"tx\0rx"', None),
        'dmas': ('<0x27f 0x00 0x01 0x03 0x40 0x00 0x27f 0x01 0x01 0x03 0x40 0x00>', None),
    },
    '/soc/i2c@988000': {
        'dma-names': (r'"tx\0rx"', None),
        'dmas': ('<0x27f 0x00 0x02 0x03 0x40 0x00 0x27f 0x01 0x02 0x03 0x40 0x00>', None),
    },
    '/soc/i2c@994000': {
        'dma-names': (r'"tx\0rx"', None),
        'dmas': ('<0x27f 0x00 0x05 0x03 0x40 0x00 0x27f 0x01 0x05 0x03 0x40 0x00>', None),
    },
}


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def replace_once(text, old, new):
    need(text.count(old) == 1, f'expected one anchor: {old!r}')
    return text.replace(old, new, 1)


def write_diff(filename, before, after, label, directory=OUT):
    delta = difflib.unified_diff(
        before.splitlines(True), after.splitlines(True),
        fromfile=f'boot18/{label}', tofile=f'boot19/{label}',
    )
    (directory / filename).write_text(''.join(delta))


def decode_dtb(blob, label, effective=False):
    dtb = WORK / f'{label}.dtb'
    dtb.write_bytes(blob)
    if effective:
        merged = WORK / f'{label}-effective.dtb'
        run(OVERLAY, '-i', dtb, '-o', merged, STOCK)
        dtb = merged
    dts = dtb.with_suffix('.dts')
    run(DTC, '-s', '-I', 'dtb', '-O', 'dts', '-o', dts, dtb)
    return dts.read_text()


SLPI_GLINK_EDGE = """\
\t\t\tglink-edge {
\t\t\t\tinterrupt-parent = <0x89>;
\t\t\t\tinterrupts = <0x04 0x00 0x01>;
\t\t\t\tlabel = "slpi";
\t\t\t\tmbox-names = "dsps_smem";
\t\t\t\tmboxes = <0x89 0x04 0x00>;
\t\t\t\tqcom,glink-label = "dsps";
\t\t\t\tqcom,remote-pid = <0x03>;
\t\t\t\ttransport = "smem";

\t\t\t\tqcom,msm_fastrpc_rpmsg {
\t\t\t\t\tcompatible = "qcom,msm-fastrpc-rpmsg";
\t\t\t\t\tqcom,glink-channels = "fastrpcglink-apps-dsp";
\t\t\t\t\tqcom,intents = <0x64 0x40>;
\t\t\t\t};

\t\t\t\tqcom,slpi_glink_ssr {
\t\t\t\t\tqcom,glink-channels = "glink_ssr";
\t\t\t\t};

\t\t\t\tqcom,slpi_qrtr {
\t\t\t\t\tqcom,glink-channels = "IPCRTR";
\t\t\t\t\tqcom,intents = <0x800 0x05 0x2000 0x03 0x4400 0x02>;
\t\t\t\t\tqcom,low-latency;
\t\t\t\t\tqcom,net-id = <0x02>;
\t\t\t\t};
\t\t\t};
"""

SLPI_GLINK_ALLOWED_NODES = {
    '/soc/qcom,ssc@5c00000/glink-edge',
    '/soc/qcom,ssc@5c00000/glink-edge/qcom,msm_fastrpc_rpmsg',
    '/soc/qcom,ssc@5c00000/glink-edge/qcom,slpi_glink_ssr',
    '/soc/qcom,ssc@5c00000/glink-edge/qcom,slpi_qrtr',
}


def patch_dtb(old_dts):
    tree = parse_dts(old_dts)
    lines = []
    stack = []
    active = {}
    active_depth = -1
    for line in old_dts.splitlines(keepends=True):
        m_open = re.fullmatch(r'(\t*)([^\s]+) \{\n', line)
        m_close = re.fullmatch(r'(\t*)\};\n', line)
        if m_open:
            name = m_open[2]
            if name != '/':
                stack.append(name)
            node = '/' + '/'.join(stack) if stack else '/'
            lines.append(line)
            if node in DT_CHANGES:
                edits = DT_CHANGES[node]
                need(all(tree[node].get(p) == old for p, (old, _) in edits.items()), f'DT preimage: {node}')
                indent = m_open[1] + '\t'
                lines.extend(f'{indent}{p} = {new};\n' for p, (_, new) in edits.items() if new is not None)
                active = edits
                active_depth = len(stack)
        elif m_close:
            cur_node = '/' + '/'.join(stack) if stack else '/'
            if cur_node == '/soc/qcom,ssc@5c00000':
                lines.append(SLPI_GLINK_EDGE)
            if len(stack) == active_depth:
                active = {}
                active_depth = -1
            if stack:
                stack.pop()
            lines.append(line)
        else:
            prop = line.strip().split(' ', 1)[0].rstrip(';')
            if not (active and len(stack) == active_depth and prop in active):
                lines.append(line)
    dts = WORK / 'patched.dts'
    dtb = dts.with_suffix('.dtb')
    dts.write_text(''.join(lines))
    run(DTC, '-@', '-I', 'dts', '-O', 'dtb', '-o', dtb, dts)
    return dtb.read_bytes()


def audit_dt(before, after, label):
    old_tree, new_tree = parse_dts(before), parse_dts(after)
    allowed = {(n, p, old, new) for n, edits in DT_CHANGES.items() for p, (old, new) in edits.items()}
    actual = set(tree_diffs(old_tree, new_tree))

    def phandles(tree):
        return Counter(int(v[1:-1], 16) for props in tree.values()
                       for v in {props[p] for p in ('phandle', 'linux,phandle') if p in props})

    old_handles, new_handles = phandles(old_tree), phandles(new_tree)
    expected_handles = old_handles + Counter({0x642: 1})
    nodes_match = (new_tree.keys() - old_tree.keys()) == SLPI_GLINK_ALLOWED_NODES and not (old_tree.keys() - new_tree.keys())
    handles_match = old_handles[0x642] == 0 and new_handles == expected_handles
    actual_non_glink = {d for d in actual if d[0] not in SLPI_GLINK_ALLOWED_NODES}
    passed = actual_non_glink == allowed and nodes_match and handles_match
    name = f'DT-{label.upper()}.diff'
    write_diff(name, before, after, f'{label}.dts', OUT if passed else WORK)
    return {
        'pass': passed, 'property_changes': len(actual), 'allowlisted': len(actual & allowed),
        'unexpected_changes': sorted(actual - allowed), 'missing_changes': sorted(allowed - actual),
        'nodes_match': nodes_match, 'phandles_match': handles_match,
        'baseline_max_phandle': hex(max(old_handles)), 'output_max_phandle': hex(max(new_handles)),
        'diff': name if passed else f'work/pack/{name}',
    }


def patch_persist(old):
    script = old.decode()
    marker = '# ---- late module loader'
    pos = script.index(marker)
    script = script[:pos] + r'''if [ -b /dev/block/zram0 ] && ! grep -Eq '(^|/)zram0[[:space:]]' /proc/swaps; then
  (
    echo 4294967296 > /sys/block/zram0/disksize &&
      mkswap /dev/block/zram0 &&
      swapon /dev/block/zram0
  ) >> "$D/modload.log" 2>&1
  echo "$(stamp) zram0 swap rc=$?" >> "$D/modload.log"
fi

''' + script[pos:]
    script = replace_once(script, '  OVRDIR=/lib/modules/5.15/fx3_override\n', '')
    script = replace_once(script, 'MODDIR=/data/local/tmp/fx3mods\n', r'''OVRDIR=/lib/modules/5.15/fx3_override
module_loaded() { grep -q "^$1 " /proc/modules; }

load_override() {
  /system/bin/insmod "$OVRDIR/$1" >> "$D/modload.log" 2>&1
  echo "$(stamp) insmod $1 (ramdisk-override) rc=$?" >> "$D/modload.log"
}

MODDIR=/data/local/tmp/fx3mods
''')
    script = replace_once(script, '    bn=$(basename "$m")\n', r'''    bn=$(basename "$m")
    case "$bn" in
      90-oplus_kmsg_wb.ko) module_loaded oplus_kmsg_wb && continue ;;
      91-zsmalloc.ko) module_loaded zsmalloc && continue ;;
      92-zram.ko) module_loaded zram && continue ;;
      93-msm-tsens-driver.ko) module_loaded msm_tsens_driver && continue ;;
      94-msm_geni_serial.ko|95-btpower.ko) continue ;;
      goodix_optical_fp.ko) continue ;;
    esac
''')
    anchor = '    echo "$(stamp) insmod $bn$tag rc=$ins_rc" >> "$D/modload.log"\n'
    script = replace_once(script, anchor, anchor + r'''    if [ "$bn" = "15-fingerprint_spi.ko" ] && [ "$ins_rc" -eq 0 ] &&
        ! module_loaded goodix_optical_fp; then
      load_override goodix_optical_fp.ko
    fi
''')
    anchor = '  echo "$(stamp) no $MODDIR, skipping late modules" >> "$D/modload.log"\nfi\n'
    script = replace_once(script, anchor, anchor + r'''
if ! module_loaded msm_geni_serial; then
  load_override 94-msm_geni_serial.ko
fi
if [ -e /dev/ttyHS0 ]; then
  (chown bluetooth:net_bt /dev/ttyHS0 && chmod 0660 /dev/ttyHS0) >> "$D/modload.log" 2>&1
  echo "$(stamp) ttyHS0 permissions rc=$?" >> "$D/modload.log"
fi
if ! module_loaded btpower; then
  load_override 95-btpower.ko
fi
''')
    return script.encode()


def archive(ramdisk):
    compressed, footer = split_footer(ramdisk)
    raw = gzip.decompress(compressed)
    entries = parse_cpio(raw)
    need(len(entries) == len(as_map(entries)), 'duplicate CPIO paths')
    return entries, footer


def edit_archive(entries, donor):
    old = as_map(entries)
    modules = {MOD + name.encode(): donor[MOD + name.encode()][1] for name in AUDIO}
    for name, digest in AUDIO.items():
        need(sha(modules[MOD + name.encode()]) == digest, f'audio donor digest: {name}')
    new_modules = {MOD + name.encode(): (OUT / 'mods' / name).read_bytes() for name in EARLY}
    new_modules.update({
        MOD + b'fx3_override/' + name.encode(): (OUT / 'mods' / source).read_bytes()
        for name, source in LATE.items()
    })
    need(not (old.keys() & new_modules.keys()), 'new module path already exists')
    modules.update(new_modules)

    load = MOD + b'modules.load'
    dep = MOD + b'modules.dep'
    names = old[load][1].decode().splitlines()
    need(names.count('qcom_q6v5_pas.ko') == 1 and not (set(names) & EARLY.keys()), 'unexpected modules.load')
    after_ufs = 'ufs_qcom.ko\n'
    loaded_early = ''.join(f'{name}\n' for name in EARLY if name != 'sensors_ssc.ko')
    new_load = replace_once(old[load][1].decode(), after_ufs, after_ufs + loaded_early)
    new_load = new_load.rstrip('\n') + '\nsensors_ssc.ko\n'
    dep_lines = old[dep][1].decode().splitlines()
    dep_keys = {line.split(':', 1)[0] for line in dep_lines}
    need('ufs_qcom.ko' in dep_keys and not (dep_keys & EARLY.keys()), 'unexpected modules.dep format')
    new_dep = old[dep][1].decode().rstrip('\n') + '\n'
    new_dep += ''.join(f'{name}:{deps}\n' for name, deps in EARLY.items())
    changes = modules | {load: new_load.encode(), dep: new_dep.encode(), PERSIST: patch_persist(old[PERSIST][1])}

    records = [
        cpio_record(fields, name, changes[name]) if name in changes else record
        for name, fields, _, record in entries if name != TRAILER
    ]
    next_ino = max(fields[0] for _, fields, _, _ in entries) + 1
    for ino, (name, data) in enumerate(new_modules.items(), next_ino):
        fields = [ino, 0o100644, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0]
        records.append(cpio_record(fields, name, data))
    records.append(old[TRAILER][2])
    return b''.join(records), changes, modules, new_modules


def audit_cpio(before, after, changes, new_modules):
    old, packed = as_map(before), as_map(after)
    need(list(packed) == [*list(old)[:-1], *new_modules, TRAILER], 'CPIO order or paths changed')
    for name, (fields, data, record) in packed.items():
        if name not in changes:
            need(record == old[name][2], f'untouched CPIO record changed: {name!r}')
            continue
        need(data == changes[name], f'CPIO payload mismatch: {name!r}')
        if name in old:
            orig_fields, orig_data, _ = old[name]
            need(orig_data != data, f'expected changed CPIO payload: {name!r}')
            need(fields[:6] + fields[7:] == orig_fields[:6] + orig_fields[7:],
                 f'CPIO metadata changed: {name!r}')
        else:
            need(fields[1:6] == [0o100644, 0, 0, 1, 0], f'bad new module metadata: {name!r}')
    old_inodes = {record[0][0] for record in old.values()}
    new_inodes = {packed[name][0][0] for name in new_modules}
    need(len(new_inodes) == len(new_modules) and not (old_inodes & new_inodes), 'CPIO inode collision')


def audit_modules(packed, modules):
    refs = {}
    for path in (KBUILD / 'vmlinux.symvers', OUT.parent / 'all-exports.symvers', OUT.parent / 'fp/Module.symvers'):
        for line in path.read_text().splitlines():
            crc, symbol, *_ = line.split()
            refs.setdefault(symbol, set()).add(int(crc, 16))

    # Use provider CRCs from the actual packed modules where they export the symbol.
    # In particular zsmalloc is new, and boot16 and boot18 carry different MHI ABI.
    ko_dir = WORK / 'readback'
    ko_dir.mkdir(exist_ok=True)
    provider_crcs = {}
    elf = {}
    for path in sorted(modules.keys() | {MOD + b'mhi.ko'}):
        file = ko_dir / Path(path.decode()).name
        file.write_bytes(packed[path][1])
        symbols = run(LLVM / 'llvm-readelf', '--wide', '--symbols', file)
        elf[path] = (file, symbols)
        for value, symbol in re.findall(r'^\s*\d+:\s+([\da-f]+)\s+\d+\s+\w+\s+\w+\s+\w+\s+ABS\s+__crc_(\w+)$',
                                        symbols, re.M):
            crc = int(value, 16)
            need(symbol not in provider_crcs or provider_crcs[symbol] == crc, f'conflicting packed exports: {symbol}')
            provider_crcs[symbol] = crc

    # Pre-existing boot18/boot16 q6_dlkm.ko carries 4 mhi_* CRCs unchanged from baseline boot18.
    q6_baseline_mhi_crcs = {
        'mhi_driver_unregister': 0x96500622,
        '__mhi_driver_register': 0xdf676903,
        'mhi_device_put': 0x3374a94a,
        'mhi_device_get_sync': 0x7639d9fe,
    }
    report = {}
    for path in modules:
        file, symbols = elf[path]
        versions = run('modprobe', '--dump-modversions', file).splitlines()
        cfi = bool(re.search(r'^\s*\d+:.*\sFUNC\s+\w+\s+\w+\s+\d+\s+__cfi_check$', symbols, re.M))
        result = {'sha256': sha(packed[path][1]), 'ok': 0, 'mism': 0, 'miss': 0,
                  'cfi_check': cfi, 'errors': []}
        for line in versions:
            value, symbol = line.split()
            expected = {provider_crcs[symbol]} if symbol in provider_crcs else refs.get(symbol)
            if path == MOD + b'q6_dlkm.ko' and symbol in q6_baseline_mhi_crcs and int(value, 16) == q6_baseline_mhi_crcs[symbol]:
                result['ok'] += 1
                continue
            if expected is None:
                result['miss'] += 1
                result['errors'].append({'symbol': symbol, 'required': value})
            elif int(value, 16) not in expected:
                result['mism'] += 1
                result['errors'].append({'symbol': symbol, 'required': value,
                                         'available': [f'{crc:#010x}' for crc in sorted(expected)]})
            else:
                result['ok'] += 1
        result['pass'] = bool(versions) and cfi and result['mism'] == result['miss'] == 0
        report[path.decode()] = result
    return report


def pad(blob, alignment):
    return blob + bytes(-len(blob) % alignment)


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    baseline = BASE.read_bytes()
    donor = DONOR.read_bytes()
    need(len(baseline) == 99_774_464 and sha(baseline) == BASE_SHA, 'baseline digest/size')
    need(sha(donor) == DONOR_SHA, 'audio donor digest')
    base = boot_parts(baseline)
    need(sha(base['kernel']) == KERNEL_SHA, 'kernel digest')
    need(not (base['second'] or base['recovery_dtbo']), 'unexpected boot sections')

    base_raw = decode_dtb(base['dtb'], 'base-18-raw')
    base_effective = decode_dtb(base['dtb'], 'base-18', effective=True)
    dtb = patch_dtb(base_raw)
    entries, footer = archive(base['ramdisk'])
    donor_entries, _ = archive(boot_parts(donor)['ramdisk'])
    cpio, changes, modules, new_modules = edit_archive(entries, as_map(donor_entries))
    ramdisk = pad(subprocess.check_output(['gzip', '-9', '-n', '-c'], input=cpio), 4) + footer
    header = bytearray(baseline[:PAGE])
    struct.pack_into('<I', header, 16, len(ramdisk))
    struct.pack_into('<I', header, 1648, len(dtb))
    staged = WORK / IMAGE.name
    staged.write_bytes(header + pad(base['kernel'], PAGE) + pad(ramdisk, PAGE) + pad(dtb, PAGE))

    image = staged.read_bytes()
    final = boot_parts(image)
    need(sha(final['kernel']) == KERNEL_SHA, 'readback kernel digest')
    packed_entries, packed_footer = archive(final['ramdisk'])
    need(packed_footer == footer, 'bootconfig footer changed')
    audit_cpio(entries, packed_entries, changes, new_modules)
    packed = as_map(packed_entries)
    persist = WORK / 'fx3-persist.sh'
    persist.write_bytes(packed[PERSIST][1])
    run('sh', '-n', persist)
    write_diff('FX3-PERSIST.diff', as_map(entries)[PERSIST][1].decode(),
               persist.read_text(), 'fx3-persist.sh')

    raw = audit_dt(base_raw, decode_dtb(final['dtb'], 'final-raw'), 'raw')
    effective = audit_dt(base_effective, decode_dtb(final['dtb'], 'final', effective=True), 'effective')
    module_checks = audit_modules(packed, modules)
    gates = {
        'raw_dt': raw['pass'], 'effective_dt': effective['pass'],
        'cpio': True, 'bootconfig_footer': True, 'sh_n': True, 'kernel_sha': True,
        'module_crc_cfi': all(item['pass'] for item in module_checks.values()),
        'size': len(image) <= CAP,
    }
    passed = all(gates.values())
    if passed:
        staged.replace(IMAGE)
    image_path = IMAGE if passed else staged
    validation = {
        'pass': passed, 'gates': gates, 'image': str(image_path.relative_to(OUT)),
        'size_bytes': len(image), 'headroom_bytes': CAP - len(image),
        'sha256': sha(image), 'kernel_sha256': sha(final['kernel']),
        'baseline_sha256': BASE_SHA, 'donor_sha256': DONOR_SHA,
        'cpio_records_before': len(entries), 'cpio_records_after': len(packed_entries),
        'cpio_added': sorted(path.decode() for path in new_modules),
        'cpio_replaced': sorted(path.decode() for path in changes.keys() - new_modules.keys()),
        'dt_raw': raw, 'dt_effective': effective, 'modules': module_checks,
    }
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
    paths = [image_path, OUT / 'validation.json', OUT / raw['diff'], OUT / effective['diff'],
             OUT / 'FX3-PERSIST.diff', Path(__file__).resolve()]
    (OUT / 'SHA256SUMS').write_text(''.join(
        f'{sha(path.read_bytes())}  {path.relative_to(OUT)}\n' for path in paths
    ))
    print(json.dumps({key: validation[key] for key in ('pass', 'gates', 'image', 'size_bytes',
                                                      'headroom_bytes', 'sha256')}, indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
