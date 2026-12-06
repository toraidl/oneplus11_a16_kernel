#!/usr/bin/env python3
"""Pack boot-integrated-12-wifi.img from 11-gaugeonly + WiFi-8b DT overlay + fx3-persist.sh."""
from __future__ import annotations

import difflib
import gzip
import hashlib
import importlib.util
import json
import shutil
import struct
import subprocess
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
F = ROOT / 'fx3_device_analysis'
OUT = F / 'review-integrated-20261206/impl-wifi12'
WORK = OUT / 'work'

BASE_IMG = F / 'review-integrated-20261206/impl-probefix3/gaugeonly/boot-integrated-11-gaugeonly.img'
BASE_IMG_SHA = '089a6742090ad2c3d6743c1161d58d57e1b11d5f301b9410b8c15543fbb47600'
BASE_IMG_SIZE = 99_819_520
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'

WIFI_8B = F / 'review-wifi-20261205/wifi-8b'
WIFI_DTBO = WIFI_8B / 'dt/wifi8-integrated.dtbo'
WIFI_DTBO_SHA = '1b1ac00e55b58b6df042ec6954ee6c62482eb482b4200fe5f49d6d71c5ea7db5'
WIFI_LOAD_ORDER = WIFI_8B / 'wifi-modules/LOAD-ORDER.txt'
STOCK_DTBO = F / 'dtbo/dtbo.0'

DTC = F / 'review-ksu-20261205/build-v3.2.2/out-ksu/scripts/dtc/dtc'
FDTOVERLAY = F / 'review-ksu-20261205/build-v3.2.2/out-ksu/scripts/dtc/fdtoverlay'
PACK_HELPER = F / 'review-integrated-20261206/impl-probefix3/pack-integrated-probefix3.py'

OUT_IMG = OUT / 'boot-integrated-12-wifi.img'
CAP = 100_663_296
PAGE = 4096
MOD = b'lib/modules/5.15/'
TRAILER = b'TRAILER!!!'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def need(ok: bool, msg: str) -> None:
    if not ok:
        raise RuntimeError(msg)


def parse_dts(text: str) -> dict[str, dict[str, str]]:
    """Parse dtc -s DTS output including boolean properties."""
    tree: dict[str, dict[str, str]] = {'/': {}}
    stack: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith('//') or s in ('/dts-v1/;', '/plugin/;'):
            continue
        if s == '};':
            if stack:
                stack.pop()
            continue
        if '{' in s:
            node = s.split('{', 1)[0].strip().split()[-1].rstrip(':')
            if node == '/':
                continue
            stack.append(node)
            path = '/' + '/'.join(stack)
            tree.setdefault(path, {})
            continue
        if s.endswith(';'):
            path = '/' + '/'.join(stack) if stack else '/'
            if '=' in s:
                key, value = s[:-1].split('=', 1)
                tree.setdefault(path, {})[key.strip()] = value.strip()
            else:
                key = s[:-1].strip()
                if key:
                    tree.setdefault(path, {})[key] = '<boolean>'
    need(not stack, 'unbalanced DTS tree')
    return tree


def tree_diffs(before: dict, after: dict):
    out = []
    for node in sorted(before.keys() | after.keys()):
        bp, ap = before.get(node, {}), after.get(node, {})
        for prop in sorted(bp.keys() | ap.keys()):
            if bp.get(prop) != ap.get(prop):
                out.append((node, prop, bp.get(prop), ap.get(prop)))
    return out


def patch_fx3_persist(old: bytes) -> bytes:
    text = old.decode()

    pid_block = (
        'echo $$ > "$D/pid"\n\n'
        'stamp() { date -u +%FT%TZ; }'
    )
    need(pid_block in text, 'pid/stamp block not found in baseline fx3-persist.sh')
    dwc3_block = (
        'echo $$ > "$D/pid"\n\n'
        'stamp() { date -u +%FT%TZ; }\n\n'
        '# ---- temporary workaround: disable dwc3 runtime suspend to prevent USB replug freeze ----\n'
        'for d in /sys/bus/platform/devices/a600000.ssusb /sys/bus/platform/devices/a600000.dwc3; do '
        '[ -e "$d/power/control" ] && echo on > "$d/power/control" 2>/dev/null; done\n'
        'echo "$(stamp) stage=dwc3_pm_off usb_online=$(cat /sys/class/power_supply/usb/online 2>/dev/null) '
        'cap=$(cat /sys/class/power_supply/battery/capacity 2>/dev/null)" >> "$D/boot.txt"'
    )
    text = text.replace(pid_block, dwc3_block, 1)

    skip_block = (
        '    case "$bn" in\n'
        '      00-pci-msm-drv.ko|05-cfg80211.ko|10-qrtr-mhi.ko|20-cnss_prealloc.ko|30-cnss_utils.ko|'
        '40-cnss_plat_ipc_qmi_svc.ko|45-wlan_firmware_service.ko|50-cnss_nl.ko|60-cnss2.ko|90-qca_cld3_wlan.ko)\n'
        '        echo "$(stamp) skip WiFi module $bn (integrated WiFi cohort omitted)" >> "$D/modload.log"\n'
        '        continue\n'
        '        ;;\n'
        '    esac\n'
    )
    need(skip_block in text, 'skip WiFi module block not found in baseline fx3-persist.sh')
    text = text.replace(skip_block, '', 1)
    need('skip WiFi module' not in text, 'skip WiFi module string still present')

    boot_line = (
        'echo "=== start $(stamp) kernel=$(uname -r) uptime=$(cut -d\' \' -f1 /proc/uptime) '
        'boot=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)" >> "$D/boot.txt"'
    )
    need(boot_line in text, 'start line not found in fx3-persist.sh')
    boot_line_new = (
        'echo "=== start $(stamp) kernel=$(uname -r) uptime=$(cut -d\' \' -f1 /proc/uptime) '
        'boot=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null) '
        'usb_online=$(cat /sys/class/power_supply/usb/online 2>/dev/null) '
        'cap=$(cat /sys/class/power_supply/battery/capacity 2>/dev/null)" >> "$D/boot.txt"'
    )
    text = text.replace(boot_line, boot_line_new, 1)
    return text.encode()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)

    spec = importlib.util.spec_from_file_location('pack_helper', PACK_HELPER)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)

    base_raw = BASE_IMG.read_bytes()
    need(len(base_raw) == BASE_IMG_SIZE and sha(base_raw) == BASE_IMG_SHA, 'baseline 11-gaugeonly mismatch')
    dtbo_raw = WIFI_DTBO.read_bytes()
    need(sha(dtbo_raw) == WIFI_DTBO_SHA, 'wifi8-integrated.dtbo SHA mismatch')
    need(DTC.is_file() and FDTOVERLAY.is_file() and STOCK_DTBO.is_file(), 'missing DT tools or stock dtbo.0')

    base = helper.boot_parts(base_raw)
    need(sha(base['kernel']) == KERNEL_SHA, 'baseline kernel SHA mismatch')
    need(base['_sizes']['second'] == 0 and base['_sizes']['recovery_dtbo'] == 0, 'unexpected second/recovery_dtbo')

    # 1. Apply WiFi-8b DT overlay onto 11-gaugeonly raw DTB
    base_dtb = WORK / 'base-11-raw.dtb'
    merged_dtb = WORK / 'final-raw.dtb'
    base_dtb.write_bytes(base['dtb'])
    p = subprocess.run([str(FDTOVERLAY), '-i', str(base_dtb), '-o', str(merged_dtb), str(WIFI_DTBO)],
                       text=True, capture_output=True)
    need(p.returncode == 0, f'fdtoverlay failed: {p.stderr.strip()}')

    base_dts = WORK / 'base-11-raw.dts'
    merged_dts = WORK / 'final-raw.dts'
    for src, dst in ((base_dtb, base_dts), (merged_dtb, merged_dts)):
        r = subprocess.run([str(DTC), '-s', '-I', 'dtb', '-O', 'dts', '-o', str(dst), str(src)],
                           text=True, capture_output=True)
        need(r.returncode == 0, f'dtc decode failed on {src}: {r.stderr.strip()}')

    raw_diffs = tree_diffs(parse_dts(base_dts.read_text()), parse_dts(merged_dts.read_text()))
    expected_dt = {
        ('/soc/qcom,pcie@1c00000', 'clocks', 'changed'),
        ('/soc/qcom,pcie@1c10000', 'clocks', 'changed'),
        ('/soc/qcom,cnss-qca6390@b0000000', 'qcom,wlan', 'added'),
    }
    actual_dt = {
        (n, prop, 'added' if o is None else ('removed' if nw is None else 'changed'))
        for n, prop, o, nw in raw_diffs
    }
    need(actual_dt == expected_dt, f'raw DT allowlist mismatch: {actual_dt ^ expected_dt}')

    base_eff = WORK / 'base-11-effective.dtb'
    merged_eff = WORK / 'final-effective.dtb'
    for raw_p, eff_p in ((base_dtb, base_eff), (merged_dtb, merged_eff)):
        r = subprocess.run([str(FDTOVERLAY), '-i', str(raw_p), '-o', str(eff_p), str(STOCK_DTBO)],
                           text=True, capture_output=True)
        need(r.returncode == 0, f'stock dtbo.0 overlay failed on {raw_p}: {r.stderr.strip()}')

    base_eff_dts = WORK / 'base-11-effective.dts'
    merged_eff_dts = WORK / 'final-effective.dts'
    for src, dst in ((base_eff, base_eff_dts), (merged_eff, merged_eff_dts)):
        r = subprocess.run([str(DTC), '-s', '-I', 'dtb', '-O', 'dts', '-o', str(dst), str(src)],
                           text=True, capture_output=True)
        need(r.returncode == 0, f'dtc effective decode failed on {src}: {r.stderr.strip()}')

    eff_diffs = tree_diffs(parse_dts(base_eff_dts.read_text()), parse_dts(merged_eff_dts.read_text()))
    actual_eff = {
        (n, prop, 'added' if o is None else ('removed' if nw is None else 'changed'))
        for n, prop, o, nw in eff_diffs
    }
    need(actual_eff == expected_dt, f'effective DT allowlist mismatch: {actual_eff ^ expected_dt}')

    (OUT / 'DT-RAW.diff').write_text(''.join(difflib.unified_diff(
        base_dts.read_text().splitlines(True), merged_dts.read_text().splitlines(True),
        fromfile='base-11-raw.dts', tofile='final-raw.dts')))
    (OUT / 'DT-EFFECTIVE.diff').write_text(''.join(difflib.unified_diff(
        base_eff_dts.read_text().splitlines(True), merged_eff_dts.read_text().splitlines(True),
        fromfile='base-11-effective.dts', tofile='final-effective.dts')))

    # 2. Patch fx3-persist.sh in CPIO, keeping all other CPIO members byte-identical
    base_archive, base_footer = helper.split_footer(base['ramdisk'])
    old_entries = helper.parse_cpio(gzip.decompress(base_archive))
    old_map = helper.as_map(old_entries)
    need(len(old_entries) == 164 and len(old_map) == 164, f'unexpected baseline CPIO count: {len(old_entries)}')

    persist_name = b'fx3-persist.sh'
    old_persist = old_map[persist_name][1]
    new_persist = patch_fx3_persist(old_persist)
    persist_tmp = WORK / 'fx3-persist.sh'
    persist_tmp.write_bytes(new_persist)
    r = subprocess.run(['sh', '-n', str(persist_tmp)], text=True, capture_output=True)
    need(r.returncode == 0, f'sh -n failed on fx3-persist.sh: {r.stderr.strip()}')

    (OUT / 'FX3-PERSIST.diff').write_text(''.join(difflib.unified_diff(
        old_persist.decode().splitlines(True), new_persist.decode().splitlines(True),
        fromfile='11-gaugeonly/fx3-persist.sh', tofile='wifi12/fx3-persist.sh')))

    new_records = []
    for name, fields, data, record in old_entries:
        if name == persist_name:
            new_records.append(helper.cpio_record(fields, name, new_persist))
        else:
            new_records.append(record)

    cpio_raw = b''.join(new_records)
    gzip_member = subprocess.check_output(['gzip', '-9', '-n', '-c'], input=cpio_raw)
    (WORK / 'integrated.cpio.gz').write_bytes(gzip_member)
    compressed = gzip_member + bytes((-len(gzip_member)) % 4)
    new_ramdisk = compressed + base_footer

    # Build bootload-only cohort (same 129 active modules as 11-gaugeonly)
    final_entries = helper.parse_cpio(cpio_raw)
    final_map = helper.as_map(final_entries)
    load_lines = final_map[MOD + b'modules.load'][1].splitlines()
    module_names = {n[len(MOD):] for n in final_map if n.startswith(MOD) and n.endswith(b'.ko')}
    inactive = sorted(module_names - set(load_lines))
    bootload_entries = [e for e in final_entries if e[0] not in {MOD + x for x in inactive}]
    bootload_raw = b''.join(e[3] for e in bootload_entries)
    (WORK / 'integrated-bootload-cohort.cpio.gz').write_bytes(
        subprocess.check_output(['gzip', '-9', '-n', '-c'], input=bootload_raw))

    # 3. Repack Android boot image v2
    new_dtb_bytes = merged_dtb.read_bytes()
    header = bytearray(base_raw[:PAGE])
    struct.pack_into('<I', header, 16, len(new_ramdisk))
    struct.pack_into('<I', header, 1648, len(new_dtb_bytes))
    packed = (
        bytes(header)
        + base['kernel'] + bytes((-len(base['kernel'])) % PAGE)
        + new_ramdisk + bytes((-len(new_ramdisk)) % PAGE)
        + new_dtb_bytes + bytes((-len(new_dtb_bytes)) % PAGE)
    )
    need(len(packed) <= CAP, f'image exceeds cap: {len(packed)} > {CAP}')
    OUT_IMG.write_bytes(packed)

    print(f'PACKED: {OUT_IMG} size={len(packed)} sha256={sha(packed)}')
    print(f'DTB: raw_sha={sha(new_dtb_bytes)} eff_sha={sha(merged_eff.read_bytes())}')
    print(f'fx3-persist.sh: {len(old_persist)} -> {len(new_persist)} bytes, sha256={sha(new_persist)}')


if __name__ == '__main__':
    main()
