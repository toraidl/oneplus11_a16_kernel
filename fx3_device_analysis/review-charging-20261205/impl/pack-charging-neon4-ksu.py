#!/usr/bin/env python3
"""Pack the Find X3 charging candidate on the verified upstream-KSU+KGSL base.

This preserves the KSU kernel and pinned KGSL module, carries the PATH1 SMB5
fallback and fake-capacity removal, adds the diagnostic read-only gauge module,
and applies the narrow i2c@888000 DMA removal. Offline only.
"""
import gzip
import hashlib
import json
import runpy
import struct
import subprocess
import sys
import zlib
from pathlib import Path

OUT = Path('/home/bruce/kernel_build/fx3_device_analysis/review-charging-20261205/impl')
BASE_IMG = Path('/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img')
OUT_IMG = OUT / 'boot-charging-neon4-ksu.img'
STAGE2 = Path('/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/pack-battery-stage2.py')
BASE_SHA = '31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2'
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
BASE_DTB_SHA = '3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2'
PATCHED_DTB = OUT / 'work/neon2/charging-neon2-raw.dtb'
FOOTER_SHA = '87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c'
PAGE = 4096
MODDIR = b'lib/modules/5.15/'
LOAD = MODDIR + b'modules.load'
DEP = MODDIR + b'modules.dep'
SMB5 = MODDIR + b'qpnp-smb5-main.ko'
GAUGE = MODDIR + b'fx3-bq28z610-bms.ko'
SMB5_ROW = b'qpnp-smb5-main.ko'
GAUGE_ROW = b'fx3-bq28z610-bms.ko'
INIT = b'init'
PROBE = b'fx3-stage4-probe'
PERSIST = b'fx3-persist.sh'

NEW_SMB5 = OUT / 'smb5-path1/src/qpnp-smb5-main.ko'
NEW_GAUGE = OUT / 'gauge-ksu/fx3-bq28z610-bms.ko'
NEW_INIT = OUT / 'work/init-stage4'
NEW_PROBE = OUT / 'work/fx3-stage4-probe'

BASE = runpy.run_path(str(STAGE2))
image_parts = BASE['image_parts']
split_footer = BASE['split_footer']
edit_entries = BASE['edit_entries']
cpio_record = runpy.run_path(str(BASE['EDIT']))['record']

def sha(b): return hashlib.sha256(b).hexdigest()
def pad(b): return b + bytes(-len(b) % PAGE)
def need(cond, msg):
    if not cond: raise ValueError(msg)

def gzip_member_length(buf):
    d = zlib.decompressobj(31)
    d.decompress(buf)
    d.flush()
    if not d.eof: raise ValueError('ramdisk gzip member incomplete')
    return len(buf) - len(d.unused_data)

def entries_map(entries): return {e[0]: e[1:] for e in entries}

def camera_safe_persist(old):
    text = old.decode()
    start = text.index('# ---- post-boot hygiene: disarm 900s observation watchdog + stop camera HAL ----')
    end = text.index('\n# logcat owns its file', start)
    replacement = '''# ---- post-boot hygiene: disarm 900s observation watchdog ----
# Preserves the 900 s early-boot auto-reboot safety net if boot hangs before
# sys.boot_completed=1. Once healthy boot completes, create the watchdog cancel
# file.  The camera provider is deliberately left running for the concurrent
# camera validation cohort.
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
    return (text[:start] + replacement + text[end + 1:]).encode()

def transform_load(old):
    lines = old.splitlines()
    need(lines.count(SMB5_ROW) == 1 and GAUGE_ROW not in lines, 'base modules.load rows unexpected')
    i = lines.index(SMB5_ROW)
    return b'\n'.join(lines[:i] + [GAUGE_ROW, SMB5_ROW] + lines[i + 1:]) + b'\n'

def transform_dep(old):
    lines = old.splitlines()
    need(GAUGE_ROW + b':' not in lines and SMB5_ROW + b':' in lines, 'base modules.dep rows unexpected')
    i = lines.index(SMB5_ROW + b':')
    return b'\n'.join(lines[:i] + [GAUGE_ROW + b':', SMB5_ROW + b':'] + lines[i + 1:]) + b'\n'

def main():
    need(BASE_IMG.is_file() and NEW_SMB5.is_file() and NEW_GAUGE.is_file() and NEW_INIT.is_file() and NEW_PROBE.is_file(), 'all input artifacts present')
    base_bytes = BASE_IMG.read_bytes()
    need(sha(base_bytes) == BASE_SHA, 'verified upstream-KSU+KGSL base hash pinned')
    base = image_parts(BASE_IMG, BASE_SHA)
    need(sha(base['kernel']) == KERNEL_SHA and sha(base['dtb']) == BASE_DTB_SHA, 'KSU kernel/base-DTB hashes pinned')
    KGSL = MODDIR + b'msm_kgsl.ko'
    need(KGSL in entries_map(list(edit_entries(gzip.decompress(split_footer(base['ramdisk'])[0])))), 'pinned KGSL module member present')
    need(PATCHED_DTB.is_file(), 'patched neon2 DTB present')
    patched_dtb = PATCHED_DTB.read_bytes()
    need(len(patched_dtb) < len(base['dtb']), 'narrow DTB deletion must not grow DTB')
    old_archive, old_footer = split_footer(base['ramdisk'])
    need(sha(old_footer) == FOOTER_SHA, 'bootconfig footer pinned')
    old_entries = list(edit_entries(gzip.decompress(old_archive)))
    old = entries_map(old_entries)
    for key in (LOAD, DEP, SMB5, INIT, PROBE, PERSIST):
        need(key in old, f'required member {key!r} present')

    replacements = {
        SMB5: NEW_SMB5.read_bytes(),
        INIT: NEW_INIT.read_bytes(),
        PROBE: NEW_PROBE.read_bytes(),
        LOAD: transform_load(old[LOAD][1]),
        DEP: transform_dep(old[DEP][1]),
        PERSIST: camera_safe_persist(old[PERSIST][1]),
    }
    gauge_data = NEW_GAUGE.read_bytes()
    packed_records = []
    for name, fields, data, raw in old_entries:
        if name in replacements:
            raw = cpio_record(fields, name, replacements[name])
        elif name == b'TRAILER!!!':
            tmpl = old[SMB5][0].copy()
            tmpl[0] = max(f[0] for _, f, *_ in old_entries) + 1
            packed_records.append(cpio_record(tmpl, GAUGE, gauge_data))
        packed_records.append(raw)

    cpio_raw = b''.join(packed_records)
    initramfs = gzip.compress(cpio_raw, compresslevel=9, mtime=0)
    root = initramfs + bytes(-len(initramfs) % 4) + old_footer
    header = bytearray(base_bytes[:PAGE])
    struct.pack_into('<I', header, 16, len(root))
    struct.pack_into('<I', header, 1648, len(patched_dtb))
    packed = bytes(header) + pad(base['kernel']) + pad(root) + pad(patched_dtb)
    (OUT / 'work/neon4-ksu').mkdir(parents=True, exist_ok=True)
    OUT_IMG.write_bytes(packed)
    out_sha = sha(packed)
    OUT_IMG.with_suffix('.img.sha256').write_text(f'{out_sha}  {OUT_IMG.name}\n')
    (OUT / 'work/neon4-ksu/charging-neon4-ksu.cpio.gz').write_bytes(initramfs)
    subprocess.run(['sh', '-n'], input=replacements[PERSIST], check=True)

    # Full readback and structural validation.
    rb_bytes = OUT_IMG.read_bytes()
    need(rb_bytes == packed and sha(rb_bytes) == out_sha, 'full image readback exact')
    rb = image_parts(OUT_IMG, out_sha)
    need(rb['kernel'] == base['kernel'] and sha(rb['kernel']) == KERNEL_SHA, 'kernel byte-identical upstream-KSU 6f1c834c')
    need(rb['dtb'] == patched_dtb, 'DTB readback is patched neon2 DTB')
    need(sha(rb['dtb']) == sha(patched_dtb), 'patched DTB hash readback exact')
    need(len(rb['dtb']) == len(patched_dtb), 'patched DTB size readback exact')
    need(rb_bytes[:16] == base_bytes[:16] and rb_bytes[20:1648] == base_bytes[20:1648] and rb_bytes[1652:PAGE] == base_bytes[1652:PAGE], 'header only ramdisk size and DTB size changed')
    rb_archive, rb_footer = split_footer(rb['ramdisk'])
    need(rb_footer == old_footer and sha(rb_footer) == FOOTER_SHA, 'footer byte-identical 87929f6a')
    gz_len = gzip_member_length(rb['ramdisk'])
    need(rb['ramdisk'][:gz_len] == initramfs, 'gzip member readback exact')
    rb_entries = list(edit_entries(gzip.decompress(rb_archive)))
    new = entries_map(rb_entries)
    need(new[MODDIR + b'msm_kgsl.ko'][1] == old[MODDIR + b'msm_kgsl.ko'][1] and sha(new[MODDIR + b'msm_kgsl.ko'][1]) == 'a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b', 'pinned KGSL byte-identical a688a055')
    added = sorted(new.keys() - old.keys())
    removed = sorted(old.keys() - new.keys())
    changed = sorted(k for k in old.keys() & new.keys() if old[k][2] != new[k][2])
    expected_changed = sorted([SMB5, INIT, PROBE, LOAD, DEP, PERSIST])
    need(added == [GAUGE] and not removed and changed == expected_changed,
         f'CPIO delta added={added} removed={removed} changed={changed}')
    old_order = [e[0] for e in old_entries if e[0] != b'TRAILER!!!']
    new_order = [e[0] for e in rb_entries if e[0] not in (GAUGE, b'TRAILER!!!')]
    need(new_order == old_order, 'all pre-existing CPIO member order preserved')
    need(all(old[k][2] == new[k][2] for k in old.keys() & new.keys() if k not in expected_changed),
         'all unrelated CPIO records byte-identical')
    need(new[SMB5][1] == replacements[SMB5] and new[GAUGE][1] == gauge_data, 'module member content exact')
    need(new[INIT][1] == replacements[INIT] and new[PROBE][1] == replacements[PROBE], 'init/probe member content exact')
    need(new[LOAD][1] == replacements[LOAD] and new[DEP][1] == replacements[DEP], 'module metadata exact')
    persist = new[PERSIST][1]
    need(b'/dev/fx3-e5bq-watchdog.cancel' in persist, 'watchdog cancel retained')
    need(b'vendor.camera-provider-2-4' not in persist and b'stop_camera_provider' not in persist,
         'camera service stop removed')
    cap_path = b'/sys/class/power_supply/battery/capacity'
    need(cap_path not in replacements[INIT] and cap_path not in replacements[PROBE], 'capacity sysfs path absent from rebuilt binaries')
    need(b'80\n' not in replacements[INIT] and b'80\n' not in replacements[PROBE], 'literal synthetic 80 write absent')
    modules = sorted(k for k in new if k.endswith(b'.ko'))
    need(len(modules) == 129, '129 module files including gauge')
    unchanged_modules = [k for k in modules if k not in (SMB5, GAUGE)]
    need(all(new[k][1] == old[k][1] for k in unchanged_modules), 'all other module payloads byte-identical')
    load_lines = new[LOAD][1].splitlines()
    need(load_lines.count(GAUGE_ROW) == 1 and load_lines.count(SMB5_ROW) == 1 and
         load_lines.index(GAUGE_ROW) + 1 == load_lines.index(SMB5_ROW), 'gauge row immediately before SMB5 row')
    dep_lines = new[DEP][1].splitlines()
    need(dep_lines.count(GAUGE_ROW + b':') == 1 and dep_lines.index(GAUGE_ROW + b':') + 1 == dep_lines.index(SMB5_ROW + b':'),
         'gauge dep row immediately before empty SMB5 dep row')
    need(len(packed) <= 96 * 1024 * 1024, 'boot image within 96 MiB partition budget')

    result = {
        'image': str(OUT_IMG), 'image_size': len(packed), 'image_sha256': out_sha,
        'base_image': str(BASE_IMG), 'base_sha256': BASE_SHA,
        'components': {
            'kernel_sha256': sha(rb['kernel']), 'dtb_sha256': sha(rb['dtb']), 'base_dtb_sha256': sha(base['dtb']),
            'ramdisk_sha256': sha(rb['ramdisk']), 'footer_sha256': sha(rb_footer),
        },
        'cpio': {'member_count': len(rb_entries), 'added': [x.decode() for x in added],
                 'removed': [x.decode() for x in removed], 'changed': [x.decode() for x in changed],
                 'module_file_count': len(modules), 'modules_load_entries': len(load_lines),
                 'gauge_load_line': load_lines.index(GAUGE_ROW) + 1,
                 'smb5_load_line': load_lines.index(SMB5_ROW) + 1},
        'artifact_hashes': {
            'qpnp-smb5-main.ko': sha(replacements[SMB5]),
            'fx3-bq28z610-bms.ko': sha(gauge_data),
            'init-stage4': sha(replacements[INIT]),
            'fx3-stage4-probe': sha(replacements[PROBE]),
        },
        'structural': {
            'kernel_byte_identical_upstream_ksu_v3_2_2': True, 'pinned_kgsl_a688a055_byte_identical': True, 'dtb_byte_identical': False,
            'dtb_narrow_i2c888000_dma_removal': True, 'ksu_base_sha256': BASE_SHA,
            'footer_byte_identical': True, 'header_only_ramdisk_and_dtb_size_changed': True,
            'all_unrelated_cpio_records_byte_identical': True,
            'watchdog_cancel_retained': True, 'camera_service_stop_removed': True,
            'capacity_sysfs_path_absent_from_rebuilt_binaries': True,
            'literal_80_write_absent': True,
        },
    }
    (OUT / 'work/neon4-ksu/pack-validation.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    print('PACK VALIDATION PASS')

if __name__ == '__main__':
    try: main()
    except Exception as e:
        sys.exit(str(e))
