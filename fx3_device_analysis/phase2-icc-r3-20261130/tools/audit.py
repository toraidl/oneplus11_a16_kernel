#!/usr/bin/env python3
"""Offline audit for phase2-icc-r3.img.

Validates boot-image v2 layout, byte equality with the passed R2 kernel/DTB/
modules, the restricted init delta, static ICC/UDC observability logic, ABI
CRCs and deterministic rebuild.  Host-only; no device interaction.
"""
import gzip
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
OUT = TASK / 'candidate'
EV = OUT / 'evidence'
TMP = TASK / 'tmp/audit-modules'
A = TASK.parent
R2 = A / 'phase2-icc-r2-20261130' / 'candidate'


def sh(b):
    return hashlib.sha256(b).hexdigest()


def sha(p):
    return sh(Path(p).read_bytes())


def parse_newc(data):
    rows = []
    off = 0
    while off + 110 <= len(data):
        h = data[off:off + 110]
        f = [int(h[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        ns, sz = f[11], f[6]
        no = off + 110
        name = data[no:no + ns - 1].decode()
        fo = (no + ns + 3) & ~3
        end = fo + sz
        rows.append({'name': name, 'fields': f, 'data': data[fo:end], 'trailer': name == 'TRAILER!!!'})
        if rows[-1]['trailer']:
            break
        off = (end + 3) & ~3
    return rows


def symvers(p):
    d = {}
    for line in Path(p).read_text().splitlines():
        x = line.split()
        if len(x) >= 4:
            d[x[1]] = int(x[0], 16)
    return d


def modvers(p):
    r = subprocess.run(['modprobe', '--dump-modversions', str(p)], capture_output=True, text=True)
    return {x[1]: int(x[0], 16) for x in (line.split() for line in r.stdout.splitlines()) if len(x) == 2}


def main():
    EV.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(TMP, ignore_errors=True)
    TMP.mkdir(parents=True)
    checks = {}
    image = OUT / 'phase2-icc-r3.img'
    blob = image.read_bytes()

    # Android boot image v2 layout and segment hashes.
    checks['boot_magic'] = blob[:8] == b'ANDROID!'
    ks, ka, rs, ra = struct.unpack_from('<IIII', blob, 8)
    page = struct.unpack_from('<I', blob, 36)[0]
    hv = struct.unpack_from('<I', blob, 40)[0]
    ds = struct.unpack_from('<I', blob, 1648)[0]
    checks['boot_header_v2_page4096'] = page == 4096 and hv == 2
    checks['sizes_match_files'] = (
        ks == (OUT / 'kernel.Image').stat().st_size and
        rs == (OUT / 'initramfs-kcap.cpio.gz').stat().st_size and
        ds == (OUT / 'dtb-v3e.dtb').stat().st_size)
    kseg = blob[page:page + ks]
    roff = page + (ks + page - 1) // page * page
    rseg = blob[roff:roff + rs]
    doff = roff + (rs + page - 1) // page * page
    dseg = blob[doff:doff + ds]
    checks['kernel_segment_hash'] = sh(kseg) == sha(OUT / 'kernel.Image')
    checks['ramdisk_segment_hash'] = sh(rseg) == sha(OUT / 'initramfs-kcap.cpio.gz')
    checks['dtb_segment_hash'] = sh(dseg) == sha(OUT / 'dtb-v3e.dtb')

    # Byte equality with the passed R2 inputs.
    checks['kernel_bytes_equal_r2'] = (OUT / 'kernel.Image').read_bytes() == (R2 / 'kernel.Image').read_bytes()
    checks['dtb_bytes_equal_r2'] = (OUT / 'dtb-v3e.dtb').read_bytes() == (R2 / 'dtb-v3e.dtb').read_bytes()
    checks['cmdline_bytes_equal_r2'] = (OUT / 'cmdline.txt').read_bytes() == (R2 / 'cmdline.txt').read_bytes()
    checks['r2_image_hash_confirmed'] = sha(R2 / 'phase2-icc-r2.img') == '356faeb7297b68c9a83a8bd354ec0822ff537038808aad5dd34d90e26996be62'

    # Initramfs comparison: same entries, same order, only init payload changes.
    rows2 = parse_newc((R2 / 'initramfs-kcap.cpio').read_bytes())
    rows3 = parse_newc((OUT / 'initramfs-kcap.cpio').read_bytes())
    names2 = [r['name'] for r in rows2]
    names3 = [r['name'] for r in rows3]
    checks['cpio_entry_order_equal_r2'] = names2 == names3
    noninit_payload_same = True
    noninit_meta_same = True
    init_meta_same_except_size = True
    changed = []
    if names2 == names3:
        for a, b in zip(rows2, rows3):
            if a['name'] == 'init':
                changed.append('init')
                fa = list(a['fields'])
                fb = list(b['fields'])
                fa[6] = fb[6] = 0
                init_meta_same_except_size = fa == fb
                continue
            if a['data'] != b['data']:
                noninit_payload_same = False
                changed.append(a['name'])
            if a['fields'] != b['fields']:
                noninit_meta_same = False
    checks['cpio_only_init_payload_changed'] = noninit_payload_same and changed == ['init']
    checks['cpio_non_init_metadata_equal'] = noninit_meta_same
    checks['cpio_init_metadata_same_except_size'] = init_meta_same_except_size

    mods2 = {r['name']: r['data'] for r in rows2 if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    mods3 = {r['name']: r['data'] for r in rows3 if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    checks['module_set_equal_r2'] = sorted(mods2) == sorted(mods3)
    checks['module_count_41'] = len(mods3) == 41
    checks['module_bytes_equal_r2'] = all(mods2.get(k) == v for k, v in mods3.items())
    checks['no_dwc3_no_pullup'] = 'modules/dwc3-no-pullup.ko' not in mods3
    checks['qnoc_hashes_pinned'] = (
        sh(mods3.get('modules/qnoc-qos.ko', b'')) == '473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a' and
        sh(mods3.get('modules/qnoc-kona.ko', b'')) == 'd21d43b28f740a6720e65c035e89c55297b37b33caeaf54999d6fd91e99e0bae')
    checks['arm_smmu_pinned'] = sh(mods3['modules/arm_smmu.ko']) == '926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86'

    # Binary/source observability markers.
    initbin = next(r['data'] for r in rows3 if r['name'] == 'init')
    src = (OUT / 'init_kexecfull.c').read_text()
    for tok, key in [
        (b'FX3ICC: ', 'init_bin_fx3icc'),
        (b'FX3ICC: dump rc=', 'init_bin_icc_error'),
        (b'lines=', 'init_bin_icc_lines_fragment'),
        (b'/sys/kernel/debug/interconnect/interconnect_summary', 'init_bin_icc_path'),
        (b'_after current=', 'init_bin_udc_speed_after_fragment'),
        (b'FX3ADB', 'init_bin_adb_marker'),
        (b'ffs.adb', 'init_bin_ffs_adb'),
        (b'FX3S1', 'init_bin_early_smmu'),
        (b'FX3S2', 'init_bin_s2_marker'),
    ]:
        checks[key] = tok in initbin
    checks['init_bin_no_old_udc_marker'] = b'FX3P2: udc_speed current=' not in initbin

    checks['init_source_order'] = (
        src.index('loadrep_params("/modules/arm_smmu.ko","disable_bypass=0")') <
        src.index('loadrep("/modules/gcc-sm8250.ko");') <
        src.index('loadrep("/modules/icc-rpmh.ko");') <
        src.index('loadrep("/modules/qnoc-qos.ko");') <
        src.index('loadrep("/modules/qnoc-kona.ko");') <
        src.index('loadrep("/modules/dwc3-msm.ko");'))
    checks['init_source_adb_ffs_acm_fallback'] = (
        'phase2_adb_start();' in src and 'ffs.adb' in src and
        'fallback=configfs-acm' in src and 'configure_acm_gadget();' in src)
    checks['real_pullup'] = 'gadget_pullup=real' in src and 'dwc3-no-pullup' not in src
    checks['window_60s_kept'] = '#define ADB_WINDOW_SECONDS 60' in src and 'window_s=60' in src
    checks['init_source_no_d1d0_skip'] = 'apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src

    checks['icc_helper_present'] = 'static void phase2_icc_dump_summary(void)' in src
    checks['icc_error_marker_present'] = 'FX3ICC: dump rc=' in src
    checks['icc_lines_marker_present'] = 'FX3ICC: lines=' in src
    checks['icc_once_guard'] = 'if (icc_dump_done)' in src and 'icc_dump_done = 1;' in src
    checks['icc_full_then_filter_64k'] = 'ICC_DUMP_CAP 65536' in src and 'filtered = total > ICC_DUMP_CAP;' in src
    checks['icc_long_file_streaming_read'] = 'static long icc_read_summary' in src and '*total += n;' in src and 'sizeof(chunk)' in src
    checks['icc_filter_tokens'] = all(x in src for x in ['"usb"', '"dwc3"', '"smmu"', '"mem"', '"ebi"', '"ipa"'])
    checks['icc_debugfs_mount_fallback'] = 'SYS_mount, (long)"debugfs", (long)"/sys/kernel/debug"' in src

    serve_start = src.index('static void adb_serve(int seconds)')
    serve_end = src.index('/* ---- gadget setup / cleanup', serve_start)
    serve = src[serve_start:serve_end]
    checks['icc_call_after_first_cnxn'] = 'adb_ctx.saw_cnxn && cnxn_ms < 0' in serve
    checks['icc_call_delayed_2s'] = 'adb_now_ms() - cnxn_ms >= 2000' in serve
    checks['icc_call_before_phase2_exit'] = serve.index('phase2_icc_dump_summary();', serve.index('if (adb_ctx.want_exit)')) < serve.index('window exit=requested')
    checks['adb_serve_logic_otherwise_kept'] = all(x in serve for x in ['adb_init(&adb_ctx, &adb_io_dev);', 'adb_drain_events();', 'adb_pump_rx();', 'window result=closed'])

    checks['udc_speed_after_marker'] = 'FX3P2: udc_speed_after current=' in src
    checks['udc_old_marker_removed'] = 'FX3P2: udc_speed current=' not in src
    checks['udc_poll_bounded_10s'] = 'for (poll = 0; poll < 40; poll++)' in src and 'adb_sleep_ms(250);' in src
    checks['udc_detach_state_aliases'] = 'not attached' in src and 'not-attached' in src and 'configured' in src
    start = src.index('static void phase2_adb_start(void)')
    end = src.index('/* Shared by the freestanding init', start)
    adbstart = src[start:end]
    checks['udc_sample_after_gadget_bound_before_window'] = (
        adbstart.index('gadget result=BOUND') < adbstart.index('phase2_icc_log_udc_speed_after();') <
        adbstart.index('adb_serve(ADB_WINDOW_SECONDS);'))
    checks['udc_sampling_is_nonfatal'] = 'phase2_icc_log_udc_speed_after();\n\t\tadb_serve' in adbstart

    # Diff shape: five hunks and no removed supply-chain/SMMU/ADB mechanism lines.
    diff = (OUT / 'init-diff-vs-r2.patch').read_text()
    hunks = re.findall(r'^@@ ', diff, re.M)
    removed = [x[1:] for x in diff.splitlines() if x.startswith('-') and not x.startswith('---')]
    forbidden_removed = ['loadrep', 'configure_acm_gadget', 'adb_descs', 'write_UDC', 'loadrep_params("/modules/arm_smmu', 'loadrep("/modules/dwc3-msm', 'loadrep("/modules/qnoc', 'ffs.adb']
    mechanism_removed = [line for line in removed if 'gadget=functionfs-adb+icc-r2' not in line and any(f in line for f in forbidden_removed)]
    checks['init_diff_expected_hunk_count'] = len(hunks) == 5
    checks['init_diff_no_supply_chain_removal'] = not mechanism_removed
    checks['init_diff_observation_only'] = all((
        'udc_speed' in line or 'phase2_icc_log_udc_speed' in line or 'sl[224]' in line or
        'addfile' in line or 'addstr' in line or line in {'static void phase2_icc_log_udc_speed(void)', '{', '}'} or
        'gadget=functionfs-adb+icc-r2' in line
    ) for line in removed)

    # ABI CRC audit, using the same kernel and peer symvers as R2.
    kern = symvers(A / 'arm_smmu-breadcrumb-20261129/kernel/Module.symvers')
    peer = symvers(A / 'adc5-channel-repair-20261129/build/kbuild-out/Module.symvers')
    abi = {'modules': {}, 'mismatches': 0, 'untracked': 0, 'checked': 0, 'module_layout_counts': {}}
    for name, data in sorted(mods3.items()):
        p = TMP / Path(name).name
        p.write_bytes(data)
        mv = modvers(p)
        bad = []
        unt = []
        for sym, crc in mv.items():
            if sym == 'module_layout':
                continue
            abi['checked'] += 1
            if sym in kern:
                if kern[sym] != crc:
                    bad.append([sym, hex(crc), hex(kern[sym])])
            elif sym in peer:
                if peer[sym] != crc:
                    bad.append([sym, hex(crc), hex(peer[sym])])
            else:
                unt.append(sym)
        ml = hex(mv.get('module_layout', 0))
        abi['module_layout_counts'][ml] = abi['module_layout_counts'].get(ml, 0) + 1
        abi['modules'][name] = {'imports': len(mv), 'module_layout': ml, 'mismatches': bad, 'untracked': unt}
        abi['mismatches'] += len(bad)
        abi['untracked'] += len(unt)
    checks['abi_zero_mismatch'] = abi['mismatches'] == 0
    checks['abi_zero_untracked'] = abi['untracked'] == 0
    checks['abi_checked_2039'] = abi['checked'] == 2039
    checks['abi_module_layout_0222dd63_all'] = all(m['module_layout'] == '0x222dd63' for m in abi['modules'].values()) and abi['module_layout_counts'].get('0x222dd63') == 41

    # Rebuild once and compare all deterministic outputs.
    before = {
        'img': sha(image),
        'cpio': sha(OUT / 'initramfs-kcap.cpio'),
        'gz': sha(OUT / 'initramfs-kcap.cpio.gz'),
        'init': sha(OUT / 'init_kexecfull'),
        'src': sha(OUT / 'init_kexecfull.c'),
    }
    env = dict(os.environ)
    env['TMPDIR'] = str(TASK / 'tmp')
    rb = subprocess.run([sys.executable, str(TASK / 'tools/build.py')], capture_output=True, text=True, env=env)
    (OUT / 'logs/audit-rebuild.log').write_text(rb.stdout + rb.stderr)
    after = {
        'img': sha(image),
        'cpio': sha(OUT / 'initramfs-kcap.cpio'),
        'gz': sha(OUT / 'initramfs-kcap.cpio.gz'),
        'init': sha(OUT / 'init_kexecfull'),
        'src': sha(OUT / 'init_kexecfull.c'),
    }
    checks['deterministic_rebuild'] = rb.returncode == 0 and before == after

    cpio_diff = {
        'entry_order_equal': names2 == names3,
        'changed_payload_entries': changed,
        'noninit_payloads_byte_equal': noninit_payload_same,
        'noninit_metadata_equal': noninit_meta_same,
        'init_metadata_equal_except_size': init_meta_same_except_size,
        'module_count': len(mods3),
        'module_names': sorted(Path(x).name for x in mods3),
    }
    (EV / 'cpio-diff-vs-r2.json').write_text(json.dumps(cpio_diff, indent=2, sort_keys=True) + '\n')
    (EV / 'module-abi-audit.json').write_text(json.dumps(abi, indent=2, sort_keys=True) + '\n')
    report = {
        'image': str(image),
        'image_sha256': before['img'],
        'image_size': image.stat().st_size,
        'initramfs_cpio_sha256': before['cpio'],
        'initramfs_cpio_gz_sha256': before['gz'],
        'init_binary_sha256': before['init'],
        'init_source_sha256': before['src'],
        'abi': {k: abi[k] for k in ['mismatches', 'untracked', 'checked', 'module_layout_counts']},
        'checks': checks,
        'failed': [k for k, v in checks.items() if not v],
    }
    (EV / 'static-checks.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1 if report['failed'] else 0


if __name__ == '__main__':
    sys.exit(main())
