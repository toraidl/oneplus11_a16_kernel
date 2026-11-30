#!/usr/bin/env python3
"""Offline audit for phase2-icc-r4.img.

Validates boot-image v2 layout, byte equality with the passed R3 kernel/DTB/
modules, the restricted init delta, static ICC/UDC/trace observability logic,
ABI CRCs and deterministic rebuild.  Host-only; no device interaction.
"""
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
R3 = A / 'phase2-icc-r3-20261130' / 'candidate'
KERNEL_TREE = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel')
KERNEL_CONFIG = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/.config')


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
    image = OUT / 'phase2-icc-r4.img'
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

    # Byte equality with the passed R3 inputs.
    checks['kernel_bytes_equal_r3'] = (OUT / 'kernel.Image').read_bytes() == (R3 / 'kernel.Image').read_bytes()
    checks['dtb_bytes_equal_r3'] = (OUT / 'dtb-v3e.dtb').read_bytes() == (R3 / 'dtb-v3e.dtb').read_bytes()
    checks['cmdline_bytes_equal_r3'] = (OUT / 'cmdline.txt').read_bytes() == (R3 / 'cmdline.txt').read_bytes()
    checks['r3_image_hash_confirmed'] = sha(R3 / 'phase2-icc-r3.img') == '2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e'

    # Initramfs comparison: same entries, same order, only init payload changes.
    rows3 = parse_newc((R3 / 'initramfs-kcap.cpio').read_bytes())
    rows4 = parse_newc((OUT / 'initramfs-kcap.cpio').read_bytes())
    names3 = [r['name'] for r in rows3]
    names4 = [r['name'] for r in rows4]
    checks['cpio_entry_order_equal_r3'] = names3 == names4
    noninit_payload_same = True
    noninit_meta_same = True
    init_meta_same_except_size = True
    changed = []
    if names3 == names4:
        for a, b in zip(rows3, rows4):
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

    mods3 = {r['name']: r['data'] for r in rows3 if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    mods4 = {r['name']: r['data'] for r in rows4 if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    checks['module_set_equal_r3'] = sorted(mods3) == sorted(mods4)
    checks['module_count_41'] = len(mods4) == 41
    checks['module_bytes_equal_r3'] = all(mods3.get(k) == v for k, v in mods4.items())
    checks['no_dwc3_no_pullup'] = 'modules/dwc3-no-pullup.ko' not in mods4
    checks['qnoc_hashes_pinned'] = (
        sh(mods4.get('modules/qnoc-qos.ko', b'')) == '473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a' and
        sh(mods4.get('modules/qnoc-kona.ko', b'')) == 'd21d43b28f740a6720e65c035e89c55297b37b33caeaf54999d6fd91e99e0bae')
    checks['arm_smmu_pinned'] = sh(mods4['modules/arm_smmu.ko']) == '926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86'

    # Host-side tracepoint/config facts used by the instrumentation.
    icc_trace = KERNEL_TREE / 'drivers/interconnect/trace.h'
    qcom_trace = KERNEL_TREE / 'drivers/interconnect/qcom/trace.h'
    rpmh_trace = KERNEL_TREE / 'drivers/soc/qcom/trace-rpmh.h'
    checks['host_trace_icc_header_events'] = all(x in icc_trace.read_text() for x in ['TRACE_SYSTEM interconnect', 'TRACE_EVENT(icc_set_bw,', 'TRACE_EVENT(icc_set_bw_end,'])
    checks['host_trace_qcom_header_bcm_event'] = all(x in qcom_trace.read_text() for x in ['TRACE_SYSTEM interconnect_qcom', 'TRACE_EVENT(bcm_voter_commit,', 'cmd_addr=0x%x cmd_data=0x%x'])
    checks['host_trace_rpmh_header_events'] = all(x in rpmh_trace.read_text() for x in ['TRACE_SYSTEM rpmh', 'TRACE_EVENT(rpmh_send_msg,', 'TRACE_EVENT(rpmh_tx_done,'])
    cfg = KERNEL_CONFIG.read_text()
    checks['host_config_event_tracing'] = 'CONFIG_EVENT_TRACING=y' in cfg and 'CONFIG_TRACING=y' in cfg and 'CONFIG_DEBUG_FS=y' in cfg
    checks['host_config_no_function_tracer'] = 'CONFIG_FUNCTION_TRACER=y' not in cfg

    # Binary/source observability markers.
    initbin = next(r['data'] for r in rows4 if r['name'] == 'init')
    src = (OUT / 'init_kexecfull.c').read_text()
    for tok, key in [
        (b'FX3ICC: ', 'init_bin_fx3icc'),
        (b'FX3ICC: dump rc=', 'init_bin_icc_error'),
        (b'lines=', 'init_bin_icc_lines_fragment'),
        (b'/sys/kernel/debug/interconnect/interconnect_summary', 'init_bin_icc_path'),
        (b'_after current=', 'init_bin_udc_speed_after_fragment'),
        (b'FX3TRACE: ', 'init_bin_fx3trace'),
        (b'FX3TRACE: start ', 'init_bin_trace_start'),
        (b'FX3TRACE: unavailable', 'init_bin_trace_unavailable'),
        (b'FX3TRACE: truncated', 'init_bin_trace_truncated'),
        (b'events/interconnect/icc_set_bw/enable', 'init_bin_event_icc_set_bw'),
        (b'events/interconnect/icc_set_bw_end/enable', 'init_bin_event_icc_set_bw_end'),
        (b'events/interconnect_qcom/bcm_voter_commit/enable', 'init_bin_event_bcm_voter'),
        (b'events/rpmh/rpmh_send_msg/enable', 'init_bin_event_rpmh_send'),
        (b'events/rpmh/rpmh_tx_done/enable', 'init_bin_event_rpmh_done'),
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

    # R3 ICC/UDC behavior retained.
    checks['icc_helper_present'] = 'static void phase2_icc_dump_summary(void)' in src
    checks['icc_error_marker_present'] = 'FX3ICC: dump rc=' in src
    checks['icc_lines_marker_present'] = 'FX3ICC: lines=' in src
    checks['icc_once_guard'] = 'if (icc_dump_done)' in src and 'icc_dump_done = 1;' in src
    checks['icc_full_then_filter_64k'] = 'ICC_DUMP_CAP 65536' in src and 'filtered = total > ICC_DUMP_CAP;' in src
    checks['icc_debugfs_mount_fallback'] = 'SYS_mount, (long)"debugfs", (long)"/sys/kernel/debug"' in src
    checks['udc_speed_after_marker'] = 'FX3P2: udc_speed_after current=' in src
    checks['udc_old_marker_removed'] = 'FX3P2: udc_speed current=' not in src
    checks['udc_poll_bounded_10s'] = 'for (poll = 0; poll < 40; poll++)' in src and 'adb_sleep_ms(250);' in src
    checks['udc_detach_state_aliases'] = 'not attached' in src and 'not-attached' in src and 'configured' in src

    serve_start = src.index('static void adb_serve(int seconds)')
    serve_end = src.index('/* ---- gadget setup / cleanup', serve_start)
    serve = src[serve_start:serve_end]
    checks['icc_trace_call_after_first_cnxn'] = 'adb_ctx.saw_cnxn && cnxn_ms < 0' in serve
    checks['icc_trace_call_delayed_2s'] = 'adb_now_ms() - cnxn_ms >= 2000' in serve
    checks['icc_trace_call_before_phase2_exit'] = serve.index('phase2_icc_and_trace_dump();', serve.index('if (adb_ctx.want_exit)')) < serve.index('window exit=requested')
    checks['icc_trace_calls_exactly_two_in_window'] = serve.count('phase2_icc_and_trace_dump();') == 2
    checks['adb_serve_logic_otherwise_kept'] = all(x in serve for x in ['adb_init(&adb_ctx, &adb_io_dev);', 'adb_drain_events();', 'adb_pump_rx();', 'window result=closed'])

    start = src.index('static void phase2_adb_start(void)')
    end = src.index('/* Shared by the freestanding init', start)
    adbstart = src[start:end]
    checks['udc_sample_after_gadget_bound_before_window'] = (
        adbstart.index('gadget result=BOUND') < adbstart.index('phase2_icc_log_udc_speed_after();') <
        adbstart.index('adb_serve(ADB_WINDOW_SECONDS);'))
    checks['udc_sampling_is_nonfatal'] = 'phase2_icc_log_udc_speed_after();\n\t\tadb_serve' in adbstart

    # R4 tracefs setup and event instrumentation.
    checks['trace_helper_present'] = 'static void fx3_trace_start(void)' in src and 'static void fx3_trace_dump(void)' in src
    checks['trace_roots_and_unavailable'] = all(x in src for x in [
        'FX3_TRACING_ROOT "/sys/kernel/tracing"',
        'FX3_DEBUG_TRACING_ROOT "/sys/kernel/debug/tracing"',
        'FX3TRACE: unavailable',
    ])
    select_start = src.index('static int fx3_trace_select_root(void)')
    select_end = src.index('static long fx3_write_text', select_start)
    select = src[select_start:select_end]
    checks['trace_primary_before_fallback'] = select.index('FX3_TRACING_ROOT') < select.index('FX3_DEBUG_TRACING_ROOT')
    checks['trace_mount_tracefs_and_debugfs_fallback'] = all(x in select for x in [
        '(long)"tracefs", (long)FX3_TRACING_ROOT',
        '(long)"debugfs", (long)"/sys/kernel/debug"',
        '(long)"tracefs", (long)FX3_DEBUG_TRACING_ROOT',
    ])
    checks['trace_buffer_8192_ignored_nonfatal'] = 'buffer_size_kb", "8192"' in src and 'buffer_rc=' in src
    checks['trace_event_paths_exact'] = all(x in src for x in [
        'events/interconnect/icc_set_bw/enable',
        'events/interconnect/icc_set_bw_end/enable',
        'events/interconnect_qcom/bcm_voter_commit/enable',
        'events/rpmh/rpmh_send_msg/enable',
        'events/rpmh/rpmh_tx_done/enable',
    ])
    tstart = src.index('static void fx3_trace_start(void)')
    tend = src.index('static int fx3_tail_has_token', tstart)
    trace_start_body = src[tstart:tend]
    checks['trace_start_order'] = (
        trace_start_body.index('buffer_size_kb') < trace_start_body.index('fx3_trace_clear()') <
        trace_start_body.index('tracing_on", "1"') < trace_start_body.index('events/interconnect/icc_set_bw/enable') <
        trace_start_body.index('events/interconnect/icc_set_bw_end/enable') < trace_start_body.index('events/interconnect_qcom/bcm_voter_commit/enable') <
        trace_start_body.index('events/rpmh/rpmh_send_msg/enable') < trace_start_body.index('events/rpmh/rpmh_tx_done/enable'))
    checks['trace_start_rc_marker'] = 'FX3TRACE: start rc=' in trace_start_body
    checks['trace_buffer_failure_not_start_fatal'] = 'if (buf_rc' not in trace_start_body and 'else if (buf_rc' not in trace_start_body

    setup_start = src.index('static int adb_setup_gadget(void)')
    setup_end = src.index('static void phase2_icc_udc_sample', setup_start)
    setup = src[setup_start:setup_end]
    checks['trace_start_exactly_once'] = src.count('\tfx3_trace_start();') == 1
    checks['trace_start_immediately_before_write_udc'] = (
        '\tfx3_trace_start();\n\trc = adb_write_str(ADB_GADGET "/UDC", ADB_UDC_NAME "\\n");' in setup)
    checks['trace_start_not_before_ffs_link'] = setup.index('link_ffs_adb') < setup.index('fx3_trace_start();') < setup.index('write_UDC')

    checks['trace_dump_once_guard'] = 'if (fx3_trace_dump_done)' in src and 'fx3_trace_dump_done = 1;' in src
    checks['trace_dump_constants'] = all(x in src for x in [
        'FX3_TRACE_DUMP_CAP 65536', 'FX3_TRACE_LINE_KEEP 960', 'char chunk[2048]',
    ])
    checks['trace_filter_tokens'] = all(x in src for x in ['"icc_set_bw"', '"bcm_voter_commit"', '"rpmh_send_msg"', '"rpmh_tx_done"'])
    dstart = src.index('static void fx3_trace_dump(void)')
    dend = src.index('static void phase2_icc_and_trace_dump', dstart)
    dump = src[dstart:dend]
    checks['trace_dump_stops_tracing_before_read'] = dump.index('tracing_on') < dump.index('fx3_write_text(path, "0")') < dump.index('"trace"') < dump.index('SYS_openat')
    checks['trace_dump_streaming_loop'] = 'SYS_read, fd, (long)chunk, sizeof(chunk)' in dump and 'total_bytes += n;' in dump
    checks['trace_dump_truncation_and_final'] = 'FX3TRACE: truncated\\n' in dump and 'FX3TRACE: lines=' in src and 'total_bytes=' in src
    combined_start = src.index('static void phase2_icc_and_trace_dump(void)')
    combined_end = src.index('static void adb_serve', combined_start)
    combined = src[combined_start:combined_end]
    checks['icc_before_trace_in_combined_dump'] = combined.index('phase2_icc_dump_summary();') < combined.index('fx3_trace_dump();')

    checks['phase_marker_r4'] = 'gadget=functionfs-adb+icc-r4' in src and 'gadget=functionfs-adb+icc-r3' not in src

    # Diff shape: removals may only be the two replaced ICC call sites and the R3 phase marker;
    # additions must not reintroduce/alter supply-chain, SMMU, ADB, ACM, or module loading mechanisms.
    diff = (OUT / 'init-diff-vs-r3.patch').read_text()
    removed = [x[1:] for x in diff.splitlines() if x.startswith('-') and not x.startswith('---')]
    added = [x[1:] for x in diff.splitlines() if x.startswith('+') and not x.startswith('+++')]
    forbidden_removed = ['loadrep', 'configure_acm_gadget', 'adb_descs', 'write_UDC', 'loadrep_params("/modules/arm_smmu', 'loadrep("/modules/dwc3-msm', 'loadrep("/modules/qnoc', 'ffs.adb']
    mechanism_removed = [line for line in removed if 'gadget=functionfs-adb+icc-r3' not in line and any(f in line for f in forbidden_removed)]
    allowed_removed = all(('phase2_icc_dump_summary();' in line) or ('gadget=functionfs-adb+icc-r3' in line) for line in removed)
    forbidden_added = ['loadrep', 'configure_acm_gadget', 'adb_descs', 'write_UDC', 'loadrep_params("/modules/arm_smmu', 'loadrep("/modules/dwc3-msm', 'loadrep("/modules/qnoc', 'ffs.adb']
    mechanism_added = [line for line in added if 'gadget=functionfs-adb+icc-r4' not in line and any(f in line for f in forbidden_added)]
    checks['init_diff_no_supply_chain_removal'] = not mechanism_removed
    checks['init_diff_removed_lines_trace_only'] = len(removed) == 3 and allowed_removed
    checks['init_diff_no_supply_chain_addition'] = not mechanism_added
    checks['init_diff_has_trace_start_and_r4_marker'] = any('fx3_trace_start();' in line for line in added) and any('gadget=functionfs-adb+icc-r4' in line for line in added)

    # ABI CRC audit, using the same kernel and peer symvers as R3.
    kern = symvers(A / 'arm_smmu-breadcrumb-20261129/kernel/Module.symvers')
    peer = symvers(A / 'adc5-channel-repair-20261129/build/kbuild-out/Module.symvers')
    abi = {'modules': {}, 'mismatches': 0, 'untracked': 0, 'checked': 0, 'module_layout_counts': {}}
    for name, data in sorted(mods4.items()):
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
        'entry_order_equal': names3 == names4,
        'changed_payload_entries': changed,
        'noninit_payloads_byte_equal': noninit_payload_same,
        'noninit_metadata_equal': noninit_meta_same,
        'init_metadata_equal_except_size': init_meta_same_except_size,
        'module_count': len(mods4),
        'module_names': sorted(Path(x).name for x in mods4),
    }
    (EV / 'cpio-diff-vs-r3.json').write_text(json.dumps(cpio_diff, indent=2, sort_keys=True) + '\n')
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
