#!/usr/bin/env python3
"""Build the offline integrated PEDM00 5.15 candidate from pinned inputs."""
from __future__ import annotations

import difflib
import gzip
import hashlib
import json
import re
import shutil
import struct
import subprocess
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build')
F = ROOT / 'fx3_device_analysis'
OUT = F / 'review-integrated-20261206/impl-probefix2'
WORK = OUT / 'work'
BASE_IMG = F / 'review-audio-20261205/haptic-bus-fix-20261206/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-hapticbus.img'
CHARGE_IMG = F / 'review-charging-20261205/impl/boot-charging-neon4-ksu.img'
GAUGE = F / 'review-charging-20261205/impl/gauge-ksu/fx3-bq28z610-bms.ko'
SMB5 = F / 'review-charging-20261205/impl/smb5-path1/src/qpnp-smb5-main.ko'
HANS = F / 'review-hans-20261205/out/oplus_hans.ko'
AW_DIR = F / 'review-audio-20261205/haptic-bus-fix-20261206'
OVERLAY = F / 'dtbo/dtbo.0'
WIFI_DIR = F / 'review-wifi-20261205/wifi-8/wifi-modules'
WIFI_LOAD_ORDER = WIFI_DIR / 'LOAD-ORDER.txt'
WIFI_HOST = WIFI_DIR / '00-pci-msm-drv.ko'
WIFI_DTBO = F / 'review-wifi-20261205/wifi-8/dt/wifi8-integrated.dtbo'
WIFI_IMG = F / 'review-wifi-20261205/wifi-8/boot-stage13-wifi-8.img'
WIFI_VALIDATION = F / 'review-wifi-20261205/wifi-8/validation.json'
PROBE_FIX = F / 'review-integrated-20261206/impl-probefix/tools/fx3-stage4-probe-probefix'
GATED_DIR = Path('/tmp/opencode/gated-src')
AUDIO_EXTEND_FIX = GATED_DIR / 'oppo/driver/audio_extend_dlkm.ko'
KSU_BASE = F / 'review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img'
OUT_IMG = OUT / 'boot-integrated-9-probefix2.img'
CAP = 100_663_296
PAGE = 4096
MOD = b'lib/modules/5.15/'
TRAILER = b'TRAILER!!!'
WIFI_NAMES = [
    '00-pci-msm-drv.ko', '05-cfg80211.ko', '10-qrtr-mhi.ko',
    '20-cnss_prealloc.ko', '30-cnss_utils.ko', '40-cnss_plat_ipc_qmi_svc.ko',
    '45-wlan_firmware_service.ko', '50-cnss_nl.ko', '60-cnss2.ko',
    '90-qca_cld3_wlan.ko',
]
EXPECTED = {
    str(BASE_IMG.relative_to(ROOT)): ('758be13e9daadb0493966bc32c0dd12fd14af03f84113bd5257229d77518f56d', 99_217_408),
    str(CHARGE_IMG.relative_to(ROOT)): ('a72708fe5547831a3192fdf5f92a92664ff31a96dbe2005bbc4c9ab02f462fc3', 98_975_744),
    str(KSU_BASE.relative_to(ROOT)): ('31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2', 98_844_672),
    str(GAUGE.relative_to(ROOT)): ('ca0df7a2bebfd88814e2084db94854159b8faed05c877e288b13ebf3aa02f931', 425_344),
    str(SMB5.relative_to(ROOT)): ('6ad0610185fc3608f72d973cbbec5dbbca5fed8c54bbc4c029dca9cb89ed0f74', 3_636_544),
    str(HANS.relative_to(ROOT)): ('a9c1b070f86466c7f3f0e8e75c6e28ddd81d065b5d2b5d8b56318971b166684d', 1_376_328),
    str(OVERLAY.relative_to(ROOT)): None,
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def need(ok: bool, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def check_input(path: Path) -> bytes:
    data = path.read_bytes()
    expected = EXPECTED.get(str(path.relative_to(ROOT)))
    if expected:
        digest, size = expected
        need(len(data) == size and sha(data) == digest, f'pinned input mismatch: {path}')
    return data


def boot_parts(image: bytes) -> dict[str, bytes | int]:
    need(image[:8] == b'ANDROID!', 'Android boot magic missing')
    page, version, header = struct.unpack_from('<III', image, 36)[0], struct.unpack_from('<I', image, 40)[0], struct.unpack_from('<I', image, 1644)[0]
    need((page, version, header) == (PAGE, 2, 1660), f'unexpected boot header: {(page, version, header)}')
    fields = {'kernel': 8, 'ramdisk': 16, 'second': 24, 'recovery_dtbo': 1632, 'dtb': 1648}
    sizes = {name: struct.unpack_from('<I', image, offset)[0] for name, offset in fields.items()}
    pos = PAGE
    result: dict[str, bytes | int] = {'_sizes': sizes}
    for name in ('kernel', 'ramdisk', 'second', 'recovery_dtbo', 'dtb'):
        size = sizes[name]
        result[name] = image[pos:pos + size]
        pos += (size + PAGE - 1) & ~(PAGE - 1)
    need(pos == len(image), f'boot image extent mismatch: parsed={pos} actual={len(image)}')
    result['_end'] = pos
    return result


def split_footer(ramdisk: bytes) -> tuple[bytes, bytes]:
    magic = b'#BOOTCONFIG\n'
    need(ramdisk.endswith(magic), 'bootconfig footer marker missing')
    p = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from('<II', ramdisk, p)
    need(size > 0 and p >= size, 'invalid bootconfig size')
    config = ramdisk[p - size:p]
    need(sum(config) & 0xffffffff == checksum, 'bootconfig checksum mismatch')
    return ramdisk[:p - size], ramdisk[p - size:]


def parse_cpio(raw: bytes) -> list[tuple[bytes, list[int], bytes, bytes]]:
    out, pos = [], 0
    while True:
        need(raw[pos:pos + 6] == b'070701', f'bad newc header at {pos}')
        fields = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        end_name = pos + 110 + fields[11]
        name = raw[pos + 110:end_name - 1]
        need(name and raw[end_name - 1:end_name] == b'\0', f'bad newc name at {pos}')
        start = (end_name + 3) & ~3
        end = (start + fields[6] + 3) & ~3
        need(end <= len(raw), f'truncated newc record {name!r}')
        record = raw[pos:end]
        out.append((name, fields, raw[start:start + fields[6]], record))
        pos = end
        if name == TRAILER:
            need(not any(raw[pos:]), 'nonzero bytes after CPIO trailer')
            return out


def cpio_record(fields: list[int], name: bytes, data: bytes) -> bytes:
    f = fields.copy()
    f[6], f[11] = len(data), len(name) + 1
    header = b'070701' + b''.join(f'{v:08x}'.encode() for v in f) + name + b'\0'
    header += bytes((-len(header)) % 4)
    return header + data + bytes((-len(data)) % 4)


def as_map(entries):
    return {name: (fields, data, record) for name, fields, data, record in entries}


def camera_safe_persist(old: bytes) -> bytes:
    text = old.decode()
    lock_old = """# single instance per boot
if [ -f "$D/pid" ]; then
  p=$(cat "$D/pid" 2>/dev/null)
  [ -n "$p" ] && [ -d "/proc/$p" ] && exit 0
fi
echo $$ > "$D/pid"
"""
    lock_new = """# single instance per boot; tmpfs lock is cleared on every reboot
P=/dev/.fx3-persist.pid
if [ -f "$P" ]; then
  p=$(cat "$P" 2>/dev/null)
  [ -n "$p" ] && [ -d "/proc/$p" ] && exit 0
fi
echo $$ > "$P"
"""
    need(lock_old in text, 'persist PID lock pattern changed')
    text = text.replace(lock_old, lock_new)
    start = text.index('# ---- post-boot hygiene: disarm 900s observation watchdog + stop camera HAL ----')
    end = text.index('\n# logcat owns its file', start)
    replacement = '''# ---- post-boot hygiene: disarm 900s observation watchdog ----
# Preserve the early-boot watchdog and leave the camera provider available.
( while true; do
    if [ "$(getprop sys.boot_completed 2>/dev/null)" = "1" ]; then
      : > /dev/fx3-e5bq-watchdog.cancel 2>/dev/null
      wd_rc=$?
      chmod 0644 /dev/fx3-e5bq-watchdog.cancel 2>/dev/null
      wd_exists=0
      [ -f /dev/fx3-e5bq-watchdog.cancel ] && wd_exists=1
      echo "$(stamp) watchdog_cancel path=/dev/fx3-e5bq-watchdog.cancel rc=$wd_rc exists=$wd_exists uptime=$(cut -d' ' -f1 /proc/uptime)" >> "$D/boot.txt"
      sync
      break
    fi
    sleep 2
  done ) &
'''
    merged = text[:start] + replacement + text[end + 1:]

    # Move start marker before qupbind/insmod and add sequential synced stage markers.
    old_start_line = 'echo "=== start $(stamp) kernel=$(uname -r) uptime=$(cut -d\' \' -f1 /proc/uptime) boot=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)" >> "$D/boot.txt"\n'
    need(merged.count(old_start_line) == 1, 'boot.txt start line anchor missing/ambiguous')
    merged = merged.replace(old_start_line, '')

    stamp_anchor = 'stamp() { date -u +%FT%TZ; }\n'
    need(merged.count(stamp_anchor) == 1, 'stamp() anchor missing/ambiguous')
    early_header = (
        stamp_anchor +
        '\n'
        'SEQ=0\n'
        'mark() {\n'
        '  SEQ=$((SEQ+1))\n'
        '  echo "$(stamp) seq=$SEQ $1 uptime=$(cut -d\' \' -f1 /proc/uptime)" >> "$D/boot.txt"\n'
        '  sync\n'
        '}\n'
        'echo "=== start $(stamp) kernel=$(uname -r) uptime=$(cut -d\' \' -f1 /proc/uptime) boot=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)" >> "$D/boot.txt"\n'
        'sync\n'
    )
    merged = merged.replace(stamp_anchor, early_header)

    qup_old = '''BOUND=0
for d in /sys/bus/platform/devices/*qupv3*_geni_se /sys/bus/platform/devices/*qupv3*_geni_se@*; do
  [ -e "$d" ] || continue
  n=$(basename "$d")
  [ -e "$d/driver" ] && continue
  echo "$n" > /sys/bus/platform/drivers/geni_se_qup/bind 2>>"$D/qupbind.log"
  echo "$(stamp) bind $n rc=$?" >> "$D/qupbind.log"
  BOUND=$((BOUND+1))
done
echo "$(stamp) qup bind attempts=$BOUND" >> "$D/qupbind.log"'''
    qup_new = '''mark "stage=qupbind_begin"
BOUND=0
for d in /sys/bus/platform/devices/*qupv3*_geni_se /sys/bus/platform/devices/*qupv3*_geni_se@*; do
  [ -e "$d" ] || continue
  n=$(basename "$d")
  [ -e "$d/driver" ] && continue
  mark "stage=qupbind_pre dev=$n"
  echo "$n" > /sys/bus/platform/drivers/geni_se_qup/bind 2>>"$D/qupbind.log"
  bind_rc=$?
  echo "$(stamp) bind $n rc=$bind_rc" >> "$D/qupbind.log"
  mark "stage=qupbind_post dev=$n rc=$bind_rc"
  BOUND=$((BOUND+1))
done
echo "$(stamp) qup bind attempts=$BOUND" >> "$D/qupbind.log"
mark "stage=qupbind_end attempts=$BOUND"'''
    need(qup_old in merged, 'qupbind loop anchor changed')
    merged = merged.replace(qup_old, qup_new)

    mod_old = '''if [ -d "$MODDIR" ]; then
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
else
  echo "$(stamp) no $MODDIR, skipping late modules" >> "$D/modload.log"
fi'''
    mod_new = '''mark "stage=modload_begin"
if [ -d "$MODDIR" ]; then
  echo "=== $(stamp) module load begin" >> "$D/modload.log"
  OVRDIR=/lib/modules/5.15/fx3_override
  for m in $(ls "$MODDIR"/*.ko 2>/dev/null | sort); do
    bn=$(basename "$m")
    case "$bn" in
      00-pci-msm-drv.ko|05-cfg80211.ko|10-qrtr-mhi.ko|20-cnss_prealloc.ko|30-cnss_utils.ko|40-cnss_plat_ipc_qmi_svc.ko|45-wlan_firmware_service.ko|50-cnss_nl.ko|60-cnss2.ko|90-qca_cld3_wlan.ko)
        echo "$(stamp) skip WiFi module $bn (integrated WiFi cohort omitted)" >> "$D/modload.log"
        continue
        ;;
    esac
    src="$m"
    tag=""
    if [ -f "$OVRDIR/$bn" ]; then
      src="$OVRDIR/$bn"
      tag=" (ramdisk-override)"
    fi
    mark "stage=insmod_pre mod=$bn"
    /system/bin/insmod "$src" >> "$D/modload.log" 2>&1
    ins_rc=$?
    echo "$(stamp) insmod $bn$tag rc=$ins_rc" >> "$D/modload.log"
    mark "stage=insmod_post mod=$bn rc=$ins_rc"
  done
  echo "=== $(stamp) module load end" >> "$D/modload.log"
else
  echo "$(stamp) no $MODDIR, skipping late modules" >> "$D/modload.log"
fi
mark "stage=modload_end"'''
    need(mod_old in merged, 'modload loop anchor changed')
    merged = merged.replace(mod_old, mod_new)
    return merged.encode()


def transform_load(old: bytes) -> bytes:
    lines = old.splitlines()
    smb, gauge, hans = b'qpnp-smb5-main.ko', b'fx3-bq28z610-bms.ko', b'oplus_hans.ko'
    need(lines.count(smb) == 1 and gauge not in lines and hans not in lines, 'modules.load base rows unexpected')
    pos = lines.index(smb)
    lines.insert(pos, gauge)
    lines.append(hans)
    return b'\n'.join(lines) + b'\n'


def transform_dep(old: bytes) -> bytes:
    lines = old.splitlines()
    smb, gauge, hans = b'qpnp-smb5-main.ko:', b'fx3-bq28z610-bms.ko:', b'oplus_hans.ko:'
    need(lines.count(smb) == 1 and gauge not in lines and hans not in lines, 'modules.dep base rows unexpected')
    need(not module_depends(GAUGE) and not module_depends(HANS), 'gauge/HANS now require provider module rows')
    pos = lines.index(smb)
    lines.insert(pos, gauge)
    lines.append(hans)
    return b'\n'.join(lines) + b'\n'


def module_depends(path: Path) -> str:
    p = subprocess.run(['modinfo', '-F', 'depends', str(path)], text=True, capture_output=True)
    need(p.returncode == 0, f'modinfo failed for {path}: {p.stderr.strip()}')
    return p.stdout.strip()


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
        if s.endswith(';') and '=' in s:
            key, value = s[:-1].split('=', 1)
            path = '/' + '/'.join(stack) if stack else '/'
            tree.setdefault(path, {})[key.strip()] = value.strip()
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


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    base_raw = check_input(BASE_IMG)
    charge_raw = check_input(CHARGE_IMG)
    ksu_raw = check_input(KSU_BASE)
    gauge_data, smb_data, hans_data = check_input(GAUGE), check_input(SMB5), check_input(HANS)
    base = boot_parts(base_raw)
    charge = boot_parts(charge_raw)
    ksu_base = boot_parts(ksu_raw)
    need(sha(base['kernel']) == '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5', 'kernel Image mismatch')
    need(sha(base['dtb']) == '891934a4a4a84839a5e0d9efd011654290de606cdc7b864e9c18e6c331fe0ccb', 'raw DTB mismatch')
    need(sha(ksu_base['dtb']) == '3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2', 'KSU baseline DTB mismatch')
    need(sha(charge['kernel']) == sha(base['kernel']), 'charging handoff kernel differs')
    need(sha(charge['dtb']) == 'de0d422e9a84b0b000255ac236f45ced117f4ef65b3d412a8c19a87373944ab0', 'charging handoff DTB mismatch')
    need(base['_sizes']['second'] == 0 and base['_sizes']['recovery_dtbo'] == 0, 'unexpected second or recovery_dtbo section')

    dtc = F / 'review-ksu-20261205/build-v3.2.2/out-ksu/scripts/dtc/dtc'
    overlay_tool = F / 'review-ksu-20261205/build-v3.2.2/out-ksu/scripts/dtc/fdtoverlay'
    for tool in (dtc, overlay_tool):
        need(tool.is_file(), f'missing device-tree tool {tool}')
    raw_path = WORK / 'final-raw.dtb'
    base_dts_path, inherited_dts_path, final_dts_path = WORK / 'baseline-raw.dts', WORK / 'inherited-audio-raw.dts', WORK / 'final-raw.dts'
    baseline_dtb_path = WORK / 'baseline-original.dtb'
    baseline_dtb_path.write_bytes(ksu_base['dtb'])
    p = subprocess.run([str(dtc), '-s', '-I', 'dtb', '-O', 'dts', '-o', str(base_dts_path), str(baseline_dtb_path)], text=True, capture_output=True)
    need(p.returncode == 0, f'dtc raw decode failed: {p.stderr.strip()}')
    inherited_dtb_path = WORK / 'inherited-audio-raw.dtb'
    inherited_dtb_path.write_bytes(base['dtb'])
    p = subprocess.run([str(dtc), '-s', '-I', 'dtb', '-O', 'dts', '-o', str(inherited_dts_path), str(inherited_dtb_path)], text=True, capture_output=True)
    need(p.returncode == 0, f'dtc inherited raw decode failed: {p.stderr.strip()}')
    lines = inherited_dts_path.read_text().splitlines(True)
    target_nodes = {'/soc/i2c@888000'}
    stack: list[str] = []
    removed_direct: dict[str, dict[str, int]] = {n: {'dmas': 0, 'dma-names': 0} for n in target_nodes}
    rewritten = []
    for line in lines:
        s = line.strip()
        if s == '};':
            rewritten.append(line)
            if stack:
                stack.pop()
            continue
        if '{' in s:
            token = s.split('{', 1)[0].strip().split()[-1].rstrip(':')
            if token != '/':
                stack.append(token)
            rewritten.append(line)
            continue
        path = '/' + '/'.join(stack) if stack else '/'
        m = re.match(r'^\s*(dmas|dma-names)\s*=.*;\s*$', line)
        if path in target_nodes and m:
            removed_direct[path][m.group(1)] += 1
            continue
        rewritten.append(line)
    need(all(v == {'dmas': 1, 'dma-names': 1} for v in removed_direct.values()), f'expected direct DMA properties missing/duplicated: {removed_direct}')
    final_text = ''.join(rewritten)
    need(final_text.count('function = "func2";') == 2, f'unexpected func2 count: {final_text.count(chr(34)+"func2"+chr(34))}')
    final_text = final_text.replace('function = "func2";', 'function = "gpio";')
    final_dts_path.write_text(final_text)
    p = subprocess.run([str(dtc), '-I', 'dts', '-O', 'dtb', '-o', str(raw_path), str(final_dts_path)], text=True, capture_output=True)
    need(p.returncode == 0, f'dtc final raw compile failed: {p.stderr.strip()}')
    roundtrip = WORK / 'final-raw-roundtrip.dts'
    p = subprocess.run([str(dtc), '-s', '-I', 'dtb', '-O', 'dts', '-o', str(roundtrip), str(raw_path)], text=True, capture_output=True)
    need(p.returncode == 0, f'dtc final raw readback failed: {p.stderr.strip()}')
    final_dts_path = roundtrip
    need(sha(raw_path.read_bytes()) != sha(base['dtb']), 'DTB did not change')
    raw_diffs = tree_diffs(parse_dts(base_dts_path.read_text()), parse_dts(final_dts_path.read_text()))
    expected_dt = {(n, p, 'removed') for n in ('/soc/i2c@884000', '/soc/i2c@a8c000', '/soc/i2c@888000') for p in ('dmas', 'dma-names')}
    expected_dt |= {('/soc/pinctrl@f000000/wcd938x_reset_active/mux', 'function', 'changed'),
                    ('/soc/pinctrl@f000000/wcd938x_reset_sleep/mux', 'function', 'changed')}
    actual_dt = {(n, p, 'removed' if old is not None and new is None else 'changed') for n, p, old, new in raw_diffs}
    need(actual_dt == expected_dt, f'raw DT property allowlist mismatch: {actual_dt ^ expected_dt}')

    base_eff, final_eff = WORK / 'baseline-effective.dtb', WORK / 'final-effective.dtb'
    for raw, eff in ((ksu_base['dtb'], base_eff), (raw_path.read_bytes(), final_eff)):
        tmp = WORK / ('overlay-base.dtb' if eff == base_eff else 'overlay-final.dtb')
        tmp.write_bytes(raw)
        p = subprocess.run([str(overlay_tool), '-i', str(tmp), '-o', str(eff), str(OVERLAY)], text=True, capture_output=True)
        need(p.returncode == 0, f'stock dtbo.0 application failed: {p.stderr.strip()}')
    base_eff_dts, final_eff_dts = WORK / 'baseline-effective.dts', WORK / 'final-effective.dts'
    for src, dst in ((base_eff, base_eff_dts), (final_eff, final_eff_dts)):
        p = subprocess.run([str(dtc), '-s', '-I', 'dtb', '-O', 'dts', '-o', str(dst), str(src)], text=True, capture_output=True)
        need(p.returncode == 0, f'dtc effective decode failed: {p.stderr.strip()}')
    eff_diffs = tree_diffs(parse_dts(base_eff_dts.read_text()), parse_dts(final_eff_dts.read_text()))
    actual_eff = {(n, p, 'removed' if old is not None and new is None else 'changed') for n, p, old, new in eff_diffs}
    need(actual_eff == expected_dt, f'effective DT property allowlist mismatch: {actual_eff ^ expected_dt}')
    (OUT / 'DT-RAW.diff').write_text(''.join(difflib.unified_diff(base_dts_path.read_text().splitlines(True), final_dts_path.read_text().splitlines(True), fromfile='baseline-raw.dts', tofile='final-raw.dts')))
    (OUT / 'DT-EFFECTIVE.diff').write_text(''.join(difflib.unified_diff(base_eff_dts.read_text().splitlines(True), final_eff_dts.read_text().splitlines(True), fromfile='baseline-effective.dts', tofile='final-effective.dts')))

    base_archive, base_footer = split_footer(base['ramdisk'])
    need(sha(base_footer) == '93d7907f56135fe2f1dd3420a52b3bb32b9a336d6b4ae3213bf34004597d712d', 'inherited audio bootconfig footer changed')
    need(b'kernel.firmware_class.path = "/vendor/firmware,/vendor/firmware_mnt/image,/odm/firmware"' in base_footer,
         'inherited TFA firmware search path missing')
    charge_archive, _charge_footer = split_footer(charge['ramdisk'])
    old_entries = parse_cpio(gzip.decompress(base_archive))
    charge_entries = as_map(parse_cpio(gzip.decompress(charge_archive)))
    old = as_map(old_entries)
    need(len(old_entries) == 162 and len(old) == 162, 'integrated base must have 162 unique records')
    names = [e[0] for e in old_entries]
    need(names[-1] == TRAILER and names.count(TRAILER) == 1, 'base CPIO trailer invalid')
    gauge_name, hans_name = MOD + b'fx3-bq28z610-bms.ko', MOD + b'oplus_hans.ko'
    smb_name, init_name = MOD + b'qpnp-smb5-main.ko', b'init'
    probe_name, persist_name = b'fx3-stage4-probe', b'fx3-persist.sh'
    load_name, dep_name = MOD + b'modules.load', MOD + b'modules.dep'
    for n in (smb_name, init_name, probe_name, persist_name, load_name, dep_name, MOD + b'msm_kgsl.ko'):
        need(n in old, f'required base member missing: {n!r}')
    need(gauge_name not in old and hans_name not in old, 'new module already exists in base')
    need(sha(old[MOD + b'msm_kgsl.ko'][1]) == 'a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b', 'KGSL hash mismatch')
    need(sha(gauge_data) == 'ca0df7a2bebfd88814e2084db94854159b8faed05c877e288b13ebf3aa02f931', 'rebuilt indexed gauge provenance changed')
    for n in (init_name, probe_name):
        need(n in charge_entries, f'charging hygiene member absent: {n!r}')
    init_data, probe_data = charge_entries[init_name][1], PROBE_FIX.read_bytes()
    gated_bolero = (GATED_DIR / 'asoc/codecs/bolero/bolero_cdc_dlkm.ko').read_bytes()
    gated_q6 = (GATED_DIR / 'dsp/q6_dlkm.ko').read_bytes()
    gated_adsp = (GATED_DIR / 'dsp/adsp_loader_dlkm.ko').read_bytes()
    need(b'fx3_bolero_gate' in gated_bolero, 'bolero gate missing')
    need(b'fx3_populate_gate' in gated_q6, 'q6 populate gate missing')
    need(b'rproc_boot' not in gated_adsp, 'gated adsp_loader unexpectedly has native rproc')

    persist_data = camera_safe_persist(old[persist_name][1])
    for data, label in ((init_data, 'init'), (probe_data, 'fx3-stage4-probe')):
        need(b'/sys/class/power_supply/battery/capacity' not in data and b'80\n' not in data, f'synthetic capacity writer may remain in {label}')
    need(probe_data != charge_entries[probe_name][1], 'fixed probe was not substituted for the charging probe')
    need(b'/data/local/tmp/fx3_adsp_start' in probe_data and
         b'/data/local/tmp/fx3_populate_start' in probe_data and
         b'/data/local/tmp/fx3_bolero_release' in probe_data,
         'audio one-shot trigger planting missing from fx3-stage4-probe')
    need(b'audio_trig=planted_%d' in probe_data and b'/dev/.fx3_audio_triggers_planted' in probe_data,
         'audio trigger planting telemetry/sentinel missing')
    for required in (b'/dev/.fx3-persist.pid', b'/dev/.fx3-persist.sh', b'/fx3-persist.sh', b'/data/local/tmp/fx3_adsp_start'):
        need(required in probe_data, f'probe missing required string {required!r}')
    for forbidden in (b'/data/local/tmp/fx3log/pid', b'/data/local/tmp/fx3log/capture.sh', b'fake_capacity'):
        need(forbidden not in probe_data, f'probe contains forbidden string {forbidden!r}')
    need(b'camera-provider-2-4' not in persist_data and b'stop_camera_provider' not in persist_data, 'camera provider stop remains')
    need(b'/dev/fx3-e5bq-watchdog.cancel' in persist_data, 'watchdog cancellation removed')
    need(b'capture.sh' not in persist_data and b'heartbeat.log' not in persist_data and b'fx3mon' not in persist_data,
         'persistent capture/heartbeat path unexpectedly modified by ramdisk loader')
    need(b'rm -rf /data/local/tmp/fx3' not in persist_data, 'persistent loader deletes data-side capture state')
    for name in WIFI_NAMES:
        need(name.encode() in persist_data, f'WiFi exclusion does not cover {name}')
    subprocess.run(['sh', '-n'], input=persist_data, check=True)
    load_data = transform_load(old[load_name][1])
    dep_data = transform_dep(old[dep_name][1])
    replacements = {smb_name: smb_data, init_name: init_data, probe_name: probe_data,
                    persist_name: persist_data, load_name: load_data, dep_name: dep_data}
    replacements[MOD + b'bolero_cdc_dlkm.ko'] = gated_bolero
    replacements[MOD + b'q6_dlkm.ko'] = gated_q6
    replacements[MOD + b'adsp_loader_dlkm.ko'] = gated_adsp
    audio_extend_fix = AUDIO_EXTEND_FIX.read_bytes()
    need(sha(audio_extend_fix) == '4ea7294fad1c07aa42c90c24eec85e079006d107cf667cc46fd72f75a4c8b86d', 'audio_extend GPL build provenance changed')
    replacements[MOD + b'audio_extend_dlkm.ko'] = audio_extend_fix
    template = old[MOD + b'msm_kgsl.ko'][0]
    next_inode = max(x[1][0] for x in old_entries) + 1
    additions = []
    for name, content in ((gauge_name, gauge_data), (hans_name, hans_data)):
        fields = template.copy()
        fields[0] = next_inode
        need(fields[1] & 0o777 == 0o644 and fields[2] == 0 and fields[3] == 0,
             f'new module metadata not root:root 0644: {name!r}')
        next_inode += 1
        additions.append(cpio_record(fields, name, content))
    packed_records = []
    for name, fields, data, raw in old_entries:
        if name in replacements:
            raw = cpio_record(fields, name, replacements[name])
        elif name == TRAILER:
            packed_records.extend(additions)
        packed_records.append(raw)
    cpio_raw = b''.join(packed_records)
    gzip_member = subprocess.check_output(['gzip', '-9', '-n', '-c'], input=cpio_raw)
    (WORK / 'integrated.cpio.gz').write_bytes(gzip_member)
    compressed = gzip_member + bytes((-len(gzip_member)) % 4)
    new_ramdisk = compressed + base_footer
    header = bytearray(base_raw[:PAGE])
    struct.pack_into('<I', header, 16, len(new_ramdisk))
    struct.pack_into('<I', header, 1648, len(raw_path.read_bytes()))
    packed = bytes(header) + base['kernel'] + bytes((-len(base['kernel'])) % PAGE) + new_ramdisk + bytes((-len(new_ramdisk)) % PAGE) + raw_path.read_bytes()
    packed += bytes((-len(raw_path.read_bytes())) % PAGE)
    need(len(packed) <= CAP, f'candidate exceeds cap: {len(packed)} > {CAP}')
    OUT_IMG.write_bytes(packed)
    rb = boot_parts(OUT_IMG.read_bytes())
    need(OUT_IMG.read_bytes() == packed, 'image readback mismatch')
    need(sha(rb['kernel']) == sha(base['kernel']) and rb['kernel'] == base['kernel'], 'kernel bytes changed')
    need(rb['dtb'] == raw_path.read_bytes(), 'packed raw DTB differs')
    need(base_raw[:16] == packed[:16] and base_raw[20:1648] == packed[20:1648] and base_raw[1652:PAGE] == packed[1652:PAGE], 'unexpected boot header modifications')
    rb_archive, rb_footer = split_footer(rb['ramdisk'])
    need(rb_footer == base_footer, 'bootconfig footer changed')
    final_entries = parse_cpio(gzip.decompress(rb_archive))
    final = as_map(final_entries)
    need(len(final_entries) == 164 and len(final) == 164, 'final CPIO must contain 164 unique records')
    need([e[0] for e in final_entries if e[0] not in (gauge_name, hans_name, TRAILER)] == [e[0] for e in old_entries if e[0] != TRAILER],
         'inherited CPIO member order changed')
    added = sorted(final.keys() - old.keys())
    removed = sorted(old.keys() - final.keys())
    changed = sorted(n for n in old.keys() & final.keys() if old[n][2] != final[n][2])
    expected_changed = sorted(replacements)
    need(added == sorted((gauge_name, hans_name)) and not removed and changed == expected_changed,
         f'CPIO delta mismatch: added={added}, removed={removed}, changed={changed}')
    for n, v in old.items():
        if n not in replacements:
            need(final[n][2] == v[2], f'unexpected inherited CPIO change: {n!r}')
    need(final[MOD + b'tfa98xx-v6_dlkm.ko'][1] == old[MOD + b'tfa98xx-v6_dlkm.ko'][1], 'TFA provider changed')
    need(sha(final[MOD + b'tfa98xx-v6_dlkm.ko'][1]) == '284c4b44831f04fb503818237649774b4903a90a411b2ab2f637e0ee585b8739', 'TFA pinned SHA mismatch')
    need(b'vendor' in final and b'vendor/firmware' in final, 'TFA firmware parent directories are missing')
    need(sha(final[b'vendor/firmware/tfa98xx.cnt'][1]) == '3fef1668c1c2e4f8b4b7068379c4395a64a4c43c5360ef2ba884dc66d9abc349', 'TFA firmware SHA mismatch')
    need(sha(final[MOD + b'haptic_feedback.ko'][1]) == 'b7dca6895369078b5fa1efa9b9e0f5912fcfc2acb48b8f79785e5711d0b0bb83', 'haptic feedback SHA mismatch')
    need(sha(final[MOD + b'aw8697.ko'][1]) == '155c9111be2a4a40f0c0bfe439c0acba5f5a1d6392926a48706f79b22856d8b4', 'AW8697 SHA mismatch')
    load_lines = final[load_name][1].splitlines()
    need(load_lines.count(b'fx3-bq28z610-bms.ko') == 1 and load_lines.index(b'fx3-bq28z610-bms.ko') + 1 == load_lines.index(b'qpnp-smb5-main.ko'), 'gauge load order invalid')
    need(load_lines[-1] == b'oplus_hans.ko' and load_lines.index(b'haptic_feedback.ko') + 1 == load_lines.index(b'aw8697.ko'), 'HANS/AW load order invalid')
    need(b'qpnp-smb5-main.ko' in load_lines and b'oplus_hans.ko' in load_lines, 'required module rows missing')
    module_names = {n[len(MOD):] for n in final if n.startswith(MOD) and n.endswith(b'.ko')}
    loaded_names = set(load_lines)
    inactive = sorted(module_names - loaded_names)
    need(inactive == [b'fx3_override/16-oplus_bsp_tp_custom.ko', b'fx3_override/17-oplus_bsp_tp_comon.ko', b'i2c-qcom-geni.ko'],
         f'unexpected files outside modules.load closure: {inactive}')
    bootload_entries = [e for e in final_entries if e[0] not in {MOD + x for x in inactive}]
    bootload_raw = b''.join(e[3] for e in bootload_entries)
    bootload_gzip = subprocess.check_output(['gzip', '-9', '-n', '-c'], input=bootload_raw)
    (WORK / 'integrated-bootload-cohort.cpio.gz').write_bytes(bootload_gzip)

    # Exact textual diffs and machine-readable pack validation.
    cpio_delta = {
        'record_count_including_trailer': len(final_entries),
        'added': [x.decode() for x in added],
        'removed': [x.decode() for x in removed],
        'replaced': [x.decode() for x in changed],
        'module_records': sum(n.endswith(b'.ko') for n in final),
        'modules_load_entries': len(load_lines),
    }
    (OUT / 'CPIO-DELTA.md').write_text(
        '# CPIO delta\n\n'
        f'- Records including `TRAILER!!!`: {len(final_entries)} (162 inherited + 2 additions).\n'
        f'- Added: {", ".join(cpio_delta["added"])}.\n'
        '- Removed: none.\n'
        f'- Replaced ({len(changed)}):\n' + ''.join(f'  - `{x.decode()}`\n' for x in changed) +
        '- All other inherited CPIO records retain their exact serialized bytes and order.\n')
    input_hashes = {}
    for path in (BASE_IMG, CHARGE_IMG, KSU_BASE, GAUGE, SMB5, HANS, OVERLAY, PROBE_FIX,
                 GATED_DIR / 'asoc/codecs/bolero/bolero_cdc_dlkm.ko', GATED_DIR / 'dsp/q6_dlkm.ko', GATED_DIR / 'dsp/adsp_loader_dlkm.ko', AUDIO_EXTEND_FIX,
                 AW_DIR / 'haptic_feedback.ko', AW_DIR / 'aw8697.ko',
                 WIFI_HOST, WIFI_DTBO, WIFI_IMG, WIFI_VALIDATION, WIFI_LOAD_ORDER):
        key = str(path.relative_to(ROOT)) if str(path).startswith(str(ROOT) + '/') else str(path)
        input_hashes[key] = {'sha256': sha(path.read_bytes()), 'size': path.stat().st_size}
    wifi_order = WIFI_LOAD_ORDER.read_text().splitlines()
    wifi_names = [re.search(r'([0-9]+-[A-Za-z0-9_.-]+\.ko)', line).group(1) for line in wifi_order if re.search(r'([0-9]+-[A-Za-z0-9_.-]+\.ko)', line)]
    wifi_module_bytes = sum((WIFI_DIR / n).stat().st_size for n in wifi_names)
    need(len(wifi_names) == 10 and wifi_module_bytes == 21_010_072, 'WiFi-8 late module set or pinned byte total changed')
    manifest = {
        'target': 'PEDM00 / SM8250 / Linux 5.15.197',
        'offline_build_only': True,
        'image': {'path': OUT_IMG.name, 'size': len(packed), 'sha256': sha(packed), 'cap_bytes': CAP, 'headroom_bytes': CAP - len(packed)},
        'ramdisk': {
            'section_bytes': len(rb['ramdisk']), 'section_sha256': sha(rb['ramdisk']),
            'cpio_uncompressed_bytes': len(cpio_raw), 'cpio_gzip_member_bytes': len(gzip_member),
            'cpio_alignment_padding_bytes': len(compressed) - len(gzip_member),
            'bootconfig_footer_bytes': len(rb_footer), 'bootconfig_footer_sha256': sha(rb_footer),
        },
        'input_hashes': input_hashes,
        'components': {
            'kernel': {'sha256': sha(rb['kernel']), 'preserved': True},
            'kgsl': {'sha256': sha(final[MOD + b'msm_kgsl.ko'][1])},
            'raw_dtb': {'sha256': sha(rb['dtb'])},
            'bootconfig_footer': {'sha256': sha(rb_footer)},
            'tfa_module': {'sha256': sha(final[MOD + b'tfa98xx-v6_dlkm.ko'][1])},
            'tfa_firmware': {'sha256': sha(final[b'vendor/firmware/tfa98xx.cnt'][1])},
            'haptic_feedback': {'sha256': sha(final[MOD + b'haptic_feedback.ko'][1])},
            'aw8697': {'sha256': sha(final[MOD + b'aw8697.ko'][1])},
            'gauge': {'sha256': sha(final[gauge_name][1])}, 'smb5': {'sha256': sha(final[smb_name][1])},
            'hans': {'sha256': sha(final[hans_name][1])},
        },
        'cpio': cpio_delta,
        'abi_cohort': {
            'all_embedded_module_records': len(module_names),
            'modules_load_entries': len(load_lines),
            'offline_gate_module_count': len(module_names) - len(inactive),
            'inactive_exclusions_preserved_in_image': [x.decode() for x in inactive],
        },
        'dt': {
            'raw_changes': [{'node': n, 'property': p, 'before': oldv, 'after': newv} for n, p, oldv, newv in raw_diffs],
            'effective_changes_after_stock_dtbo0': [{'node': n, 'property': p, 'before': oldv, 'after': newv} for n, p, oldv, newv in eff_diffs],
            'wifi_properties_omitted': True, 'volume_key_changes': 0, 'camera_changes': 0,
        },
        'wifi': {
            'included': False,
            'reason': 'WiFi-8 passes its own ABI report for 125 active ramdisk modules plus ten late modules, but that cohort replaces pinned TFA/audio providers and does not prove closure with the retained TFA 284c4b44, machine 0b9bb2cd, audio-extend 733ffa1c and Q6 944fb06f. The host candidate also leaves CNSS2 enumeration OPEN. With the retained audio cohort, a measured CPIO projection is 104947712 bytes, 4284416 over the 100663296 cap. The required provider-overlap and size gates fail; the complete WiFi provider, late-module, host, embedded and DT deltas are omitted together.',
            'review_host_sha256': sha(WIFI_HOST.read_bytes()),
            'review_integrated_dtbo_sha256': sha(WIFI_DTBO.read_bytes()),
            'review_standalone_image_sha256': sha(WIFI_IMG.read_bytes()),
            'owner_validation_sha256': sha(WIFI_VALIDATION.read_bytes()),
            'owner_validation_scope': 'WiFi-8 candidate cohort with its listed provider replacements; not compatible with the retained audio cohort',
            'owner_enumeration_gate': 'OPEN: unchanged CNSS2 does not import msm_pcie_enumerate',
            'late_module_files': wifi_names,
            'late_module_uncompressed_bytes': wifi_module_bytes,
            'projected_integrated_image_bytes_with_wifi8_and_retained_audio': 104_947_712,
            'projected_over_cap_bytes': 4_284_416,
            'enumeration_gate': 'OPEN: unchanged 60-cnss2.ko does not import msm_pcie_enumerate',
        },
        'explicit_omissions': {'camera': 'not separately approved', 'volume_source_dt_ramdisk': 'zero changes; runtime gate only', 'wifi': 'no compatible approved provider manifest'},
        'validation': {'pack_readback': 'PASS', 'raw_dt_allowlist': 'PASS', 'effective_dt_allowlist_after_stock_dtbo0': 'PASS', 'cohort_abi': 'PENDING validate-integrated.py'},
    }
    (OUT / 'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    pack_inputs = ['# Integrated PEDM00 5.15 pack inputs', '', f'Output SHA-256 {sha(packed)}  {OUT_IMG.name}', f'Output bytes {len(packed)} / cap {CAP}', f'Ramdisk section {len(rb["ramdisk"])} bytes SHA-256 {sha(rb["ramdisk"])}', f'CPIO gzip member {len(gzip_member)} bytes; alignment pad {len(compressed)-len(gzip_member)} bytes', f'Bootconfig footer {len(rb_footer)} bytes SHA-256 {sha(rb_footer)}', '']
    for name, item in input_hashes.items():
        pack_inputs.append(f'{item["sha256"]} {item["size"]} {name}')
    pack_inputs += ['', 'DT source: inherited raw DTB 891934a4a4a84839a5e0d9efd011654290de606cdc7b864e9c18e6c331fe0ccb already contains the i2c@884000 and i2c@a8c000 deletions; this build adds only i2c@888000. Final raw/effective allowlist against KSU baseline is the six property deletions in DT-RAW.diff and DT-EFFECTIVE.diff.', 'WiFi-8 artifacts are recorded above for the omission decision only; none are pack inputs. The owner cohort ABI report passes for its own provider set, but that set replaces the pinned audio cohort. The measured compatible projection is 104947712 bytes, 4284416 over cap; see WIFI-SIZE-GATE.txt.', 'WiFi host and DT deltas are omitted together with all ten late modules and all provider replacements.']
    (OUT / 'PACK-INPUTS.txt').write_text('\n'.join(pack_inputs) + '\n')
    print(json.dumps({'image': str(OUT_IMG), 'sha256': sha(packed), 'size': len(packed), 'headroom': CAP - len(packed), 'cpio_records': len(final_entries), 'added': cpio_delta['added'], 'replaced': cpio_delta['replaced'], 'wifi': 'omitted'}, indent=2))


if __name__ == '__main__':
    main()
