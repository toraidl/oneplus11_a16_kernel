#!/usr/bin/env python3
"""Pack boot-integrated-18-wifinative.img from 17-wifidt + qcom,same-dt-multi-dev DTBO + native WiFi fx3-persist.sh."""
from __future__ import annotations

import difflib
import gzip
import hashlib
import importlib.util
import json
import struct
import subprocess
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
F = ROOT / 'fx3_device_analysis'
OUT = F / 'review-integrated-20261206/impl-wifi18'
WORK = OUT / 'work'

BASE_IMG = F / 'review-integrated-20261206/impl-wifi17/boot-integrated-17-wifidt.img'
BASE_IMG_SHA = '9f498f59fb94ca2b452d33386fe45a72a51a4e5eb8841884214479eed9a14824'
BASE_IMG_SIZE = 99_774_464
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'

STOCK_DTBO = F / 'dtbo/dtbo.0'
DTC = F / 'review-ksu-20261205/build-v3.2.2/out-ksu/scripts/dtc/dtc'
FDTOVERLAY = F / 'review-ksu-20261205/build-v3.2.2/out-ksu/scripts/dtc/fdtoverlay'
PACK_HELPER = F / 'review-integrated-20261206/impl-probefix3/pack-integrated-probefix3.py'

OUT_IMG = OUT / 'boot-integrated-18-wifinative.img'
CAP = 100_663_296
PAGE = 4096

DTBO_DTS = """\
/dts-v1/;
/plugin/;

&{/soc/qcom,cnss-qca6390@b0000000} {
\tqcom,same-dt-multi-dev;
};
"""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def need(ok: bool, msg: str) -> None:
    if not ok:
        raise RuntimeError(msg)


def parse_dts(text: str) -> dict[str, dict[str, str]]:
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

    old_mod_block = """\
MODDIR=/data/local/tmp/fx3mods
if [ -d "$MODDIR" ]; then
  echo "=== $(stamp) module load begin" >> "$D/modload.log"
  OVRDIR=/lib/modules/5.15/fx3_override
  for m in $(ls "$MODDIR"/*.ko 2>/dev/null | sort); do
    bn=$(basename "$m")
    src="$m"
    tag=""
    if [ -f "$OVRDIR/$bn" ]; then
      src="$OVRDIR/$bn"
      tag=" (ramdisk-override)"
    fi
    /system/bin/insmod "$src" >> "$D/modload.log" 2>&1
    echo "$(stamp) insmod $bn$tag rc=$?" >> "$D/modload.log"
  done
  echo "=== $(stamp) module load end" >> "$D/modload.log"
else"""

    new_mod_block = """\
# ---- native WiFi firmware search path (vendor override + stock fw) ----
if [ -w /sys/module/firmware_class/parameters/path ]; then
  printf '%s' '/data/vendor/wifi/fw,/vendor/firmware_mnt/image,/vendor/firmware,/odm/firmware' > /sys/module/firmware_class/parameters/path 2>>"$D/modload.log"
  echo "$(stamp) firmware_class.path=$(cat /sys/module/firmware_class/parameters/path 2>/dev/null)" >> "$D/modload.log"
fi

MODDIR=/data/local/tmp/fx3mods
if [ -d "$MODDIR" ]; then
  echo "=== $(stamp) module load begin" >> "$D/modload.log"
  OVRDIR=/lib/modules/5.15/fx3_override
  for m in $(ls "$MODDIR"/*.ko 2>/dev/null | sort); do
    bn=$(basename "$m")
    src="$m"
    tag=""
    if [ -f "$OVRDIR/$bn" ]; then
      src="$OVRDIR/$bn"
      tag=" (ramdisk-override)"
    fi
    if [ "$bn" = "90-qca_cld3_wlan.ko" ]; then
      i=0
      while [ "$i" -lt 25 ]; do
        [ -e /sys/bus/platform/devices/b0000000.qcom,cnss-qca6390/driver ] && [ -e /sys/bus/pci/devices/0000:01:00.0/driver ] && break
        sleep 0.2
        i=$((i+1))
      done
      if [ -w /sys/devices/platform/soc/b0000000.qcom,cnss-qca6390/fs_ready ]; then
        echo 1 > /sys/devices/platform/soc/b0000000.qcom,cnss-qca6390/fs_ready 2>>"$D/modload.log"
        echo "$(stamp) cnss2 fs_ready=1 rc=$?" >> "$D/modload.log"
      fi
    fi
    /system/bin/insmod "$src" >> "$D/modload.log" 2>&1
    ins_rc=$?
    echo "$(stamp) insmod $bn$tag rc=$ins_rc" >> "$D/modload.log"
    if [ "$bn" = "90-qca_cld3_wlan.ko" ] && [ "$ins_rc" -eq 0 ]; then
      i=0
      while [ "$i" -lt 25 ]; do
        [ -d /sys/class/net/wlan0 ] && break
        sleep 0.2
        i=$((i+1))
      done
      if [ -d /sys/class/net/wlan0 ]; then
        if [ ! -e /dev/wlan ]; then
          ln -sf /dev/null /dev/wlan 2>>"$D/modload.log"
          chmod 0666 /dev/wlan 2>>"$D/modload.log"
        fi
        setprop wlan.driver.status ok
        setprop vendor.wlan.driver.status ok
        echo "$(stamp) wifi_native_ready wlan0=1 dev_wlan=$(ls -l /dev/wlan 2>/dev/null) status=$(getprop wlan.driver.status)" >> "$D/modload.log"
      fi
    fi
  done
  echo "=== $(stamp) module load end" >> "$D/modload.log"
else"""

    need(old_mod_block in text, 'MODDIR block not found in baseline fx3-persist.sh')
    return text.replace(old_mod_block, new_mod_block, 1).encode()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)

    spec = importlib.util.spec_from_file_location('pack_helper', PACK_HELPER)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)

    base_raw = BASE_IMG.read_bytes()
    need(len(base_raw) == BASE_IMG_SIZE and sha(base_raw) == BASE_IMG_SHA, 'baseline 17-wifidt mismatch')
    need(DTC.is_file() and FDTOVERLAY.is_file() and STOCK_DTBO.is_file(), 'missing DT tools or stock dtbo.0')

    base = helper.boot_parts(base_raw)
    need(sha(base['kernel']) == KERNEL_SHA, 'baseline kernel SHA mismatch')
    need(base['_sizes']['second'] == 0 and base['_sizes']['recovery_dtbo'] == 0, 'unexpected second/recovery_dtbo')

    # 1. Compile and apply wifi18_native.dtbo onto 17-wifidt raw DTB
    dtbo_dts = WORK / 'wifi18_native.dts'
    dtbo_bin = WORK / 'wifi18_native.dtbo'
    dtbo_dts.write_text(DTBO_DTS)
    r = subprocess.run([str(DTC), '-@', '-I', 'dts', '-O', 'dtb', '-o', str(dtbo_bin), str(dtbo_dts)],
                       text=True, capture_output=True)
    need(r.returncode == 0, f'dtc compile dtbo failed: {r.stderr.strip()}')

    base_dtb = WORK / 'base-17-raw.dtb'
    merged_dtb = WORK / 'final-raw.dtb'
    base_dtb.write_bytes(base['dtb'])
    p = subprocess.run([str(FDTOVERLAY), '-i', str(base_dtb), '-o', str(merged_dtb), str(dtbo_bin)],
                       text=True, capture_output=True)
    need(p.returncode == 0, f'fdtoverlay failed: {p.stderr.strip()}')

    base_dts = WORK / 'base-17-raw.dts'
    merged_dts = WORK / 'final-raw.dts'
    for src, dst in ((base_dtb, base_dts), (merged_dtb, merged_dts)):
        r = subprocess.run([str(DTC), '-s', '-I', 'dtb', '-O', 'dts', '-o', str(dst), str(src)],
                           text=True, capture_output=True)
        need(r.returncode == 0, f'dtc decode failed on {src}: {r.stderr.strip()}')

    expected_dt = {('/soc/qcom,cnss-qca6390@b0000000', 'qcom,same-dt-multi-dev', 'added')}
    raw_diffs = tree_diffs(parse_dts(base_dts.read_text()), parse_dts(merged_dts.read_text()))
    actual_dt = {(n, prop, 'added' if o is None else ('removed' if nw is None else 'changed'))
                 for n, prop, o, nw in raw_diffs}
    need(actual_dt == expected_dt, f'raw DT allowlist mismatch: {actual_dt ^ expected_dt}')

    base_eff = WORK / 'base-17-effective.dtb'
    merged_eff = WORK / 'final-effective.dtb'
    for raw_p, eff_p in ((base_dtb, base_eff), (merged_dtb, merged_eff)):
        r = subprocess.run([str(FDTOVERLAY), '-i', str(raw_p), '-o', str(eff_p), str(STOCK_DTBO)],
                           text=True, capture_output=True)
        need(r.returncode == 0, f'stock dtbo.0 overlay failed on {raw_p}: {r.stderr.strip()}')

    base_eff_dts = WORK / 'base-17-effective.dts'
    merged_eff_dts = WORK / 'final-effective.dts'
    for src, dst in ((base_eff, base_eff_dts), (merged_eff, merged_eff_dts)):
        r = subprocess.run([str(DTC), '-s', '-I', 'dtb', '-O', 'dts', '-o', str(dst), str(src)],
                           text=True, capture_output=True)
        need(r.returncode == 0, f'dtc effective decode failed on {src}: {r.stderr.strip()}')

    eff_diffs = tree_diffs(parse_dts(base_eff_dts.read_text()), parse_dts(merged_eff_dts.read_text()))
    actual_eff = {(n, prop, 'added' if o is None else ('removed' if nw is None else 'changed'))
                  for n, prop, o, nw in eff_diffs}
    need(actual_eff == expected_dt, f'effective DT allowlist mismatch: {actual_eff ^ expected_dt}')

    (OUT / 'DT-RAW.diff').write_text(''.join(difflib.unified_diff(
        base_dts.read_text().splitlines(True), merged_dts.read_text().splitlines(True),
        fromfile='17-wifidt-raw.dts', tofile='18-wifinative-raw.dts')))
    (OUT / 'DT-EFFECTIVE.diff').write_text(''.join(difflib.unified_diff(
        base_eff_dts.read_text().splitlines(True), merged_eff_dts.read_text().splitlines(True),
        fromfile='17-wifidt-effective.dts', tofile='18-wifinative-effective.dts')))

    # 2. Patch fx3-persist.sh in CPIO, keeping all other 163 CPIO members byte-identical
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
        fromfile='17-wifidt/fx3-persist.sh', tofile='18-wifinative/fx3-persist.sh')))

    new_records = []
    for name, fields, data, record in old_entries:
        if name == persist_name:
            new_records.append(helper.cpio_record(fields, name, new_persist))
        else:
            new_records.append(record)

    cpio_raw = b''.join(new_records)
    gzip_member = subprocess.check_output(['gzip', '-9', '-n', '-c'], input=cpio_raw)
    compressed = gzip_member + bytes((-len(gzip_member)) % 4)
    new_ramdisk = compressed + base_footer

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

    val = {
        'baseline_img': str(BASE_IMG),
        'baseline_sha256': BASE_IMG_SHA,
        'output_img': str(OUT_IMG),
        'output_size': len(packed),
        'output_sha256': sha(packed),
        'cap_bytes': CAP,
        'headroom_bytes': CAP - len(packed),
        'kernel_sha256': sha(base['kernel']),
        'ramdisk_sha256': sha(new_ramdisk),
        'dtbo_sha256': sha(dtbo_bin.read_bytes()),
        'raw_dtb_sha256': sha(new_dtb_bytes),
        'effective_dtb_sha256': sha(merged_eff.read_bytes()),
        'cpio_records': len(old_entries),
        'dt_diff': sorted(list(actual_dt)),
        'fx3_persist_sha256': sha(new_persist),
        'sh_syntax_check': 'PASS',
    }
    (OUT / 'validation.json').write_text(json.dumps(val, indent=2) + '\n')
    (OUT / 'SHA256SUMS').write_text(
        f"{val['output_sha256']}  {OUT_IMG.name}\n"
        f"{val['raw_dtb_sha256']}  work/final-raw.dtb\n"
        f"{val['dtbo_sha256']}  work/wifi18_native.dtbo\n"
    )
    print(json.dumps(val, indent=2))


if __name__ == '__main__':
    main()
