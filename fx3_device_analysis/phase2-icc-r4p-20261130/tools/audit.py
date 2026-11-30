#!/usr/bin/env python3
"""Offline audit for phase2-icc-r4p.img.

Validates Android boot-image v2 layout, byte equality with the passed R4/R3
kernel/DTB/cmdline/modules, the restricted R4->R4' init delta, trace ordering
and call timing, FX3CMDB streaming/cap behavior, ABI CRCs and deterministic
rebuild.  Host-only; no device interaction.
"""
import difflib
import hashlib
import json
import os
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
R4 = A / 'phase2-icc-r4-20261130' / 'candidate'
R3 = A / 'phase2-icc-r3-20261130' / 'candidate'
KERNEL_TREE = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel')
KERNEL_CONFIG = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/.config')

R4_IMAGE_SHA = '3f7e1d6f03b044953a1607793030dd6e1c20ddabaec586cdf38911841e879b76'
R3_IMAGE_SHA = '2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e'
QNOC_QOS_SHA = '473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a'
QNOC_KONA_SHA = 'd21d43b28f740a6720e65c035e89c55297b37b33caeaf54999d6fd91e99e0bae'
ARM_SMMU_SHA = '926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86'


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


def compare_cpio(base_rows, new_rows):
    names_base = [r['name'] for r in base_rows]
    names_new = [r['name'] for r in new_rows]
    result = {
        'entry_order_equal': names_base == names_new,
        'changed_payload_entries': [],
        'noninit_payloads_byte_equal': True,
        'noninit_metadata_equal': True,
        'init_metadata_equal_except_size': True,
    }
    if names_base != names_new:
        result['noninit_payloads_byte_equal'] = False
        result['noninit_metadata_equal'] = False
        result['init_metadata_equal_except_size'] = False
        return result
    for a, b in zip(base_rows, new_rows):
        if a['name'] == 'init':
            if a['data'] != b['data']:
                result['changed_payload_entries'].append('init')
            fa = list(a['fields'])
            fb = list(b['fields'])
            fa[6] = fb[6] = 0
            result['init_metadata_equal_except_size'] = fa == fb
            continue
        if a['data'] != b['data']:
            result['noninit_payloads_byte_equal'] = False
            result['changed_payload_entries'].append(a['name'])
        if a['fields'] != b['fields']:
            result['noninit_metadata_equal'] = False
    return result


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
    image = OUT / 'phase2-icc-r4p.img'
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

    # Byte equality with both passed baselines.  R4 itself was already an
    # init-only delta on R3, so kernel/DTB/cmdline/modules must match both.
    checks['r4_image_hash_confirmed'] = sha(R4 / 'phase2-icc-r4.img') == R4_IMAGE_SHA
    checks['r3_image_hash_confirmed'] = sha(R3 / 'phase2-icc-r3.img') == R3_IMAGE_SHA
    for base_name, base in [('r4', R4), ('r3', R3)]:
        checks[f'kernel_bytes_equal_{base_name}'] = (OUT / 'kernel.Image').read_bytes() == (base / 'kernel.Image').read_bytes()
        checks[f'dtb_bytes_equal_{base_name}'] = (OUT / 'dtb-v3e.dtb').read_bytes() == (base / 'dtb-v3e.dtb').read_bytes()
        checks[f'cmdline_bytes_equal_{base_name}'] = (OUT / 'cmdline.txt').read_bytes() == (base / 'cmdline.txt').read_bytes()

    rows3 = parse_newc((R3 / 'initramfs-kcap.cpio').read_bytes())
    rows4 = parse_newc((R4 / 'initramfs-kcap.cpio').read_bytes())
    rowsP = parse_newc((OUT / 'initramfs-kcap.cpio').read_bytes())
    cpio_vs_r4 = compare_cpio(rows4, rowsP)
    cpio_vs_r3 = compare_cpio(rows3, rowsP)
    checks['cpio_entry_order_equal_r4'] = cpio_vs_r4['entry_order_equal']
    checks['cpio_only_init_payload_changed_vs_r4'] = cpio_vs_r4['noninit_payloads_byte_equal'] and cpio_vs_r4['changed_payload_entries'] == ['init']
    checks['cpio_non_init_metadata_equal_r4'] = cpio_vs_r4['noninit_metadata_equal']
    checks['cpio_init_metadata_same_except_size_r4'] = cpio_vs_r4['init_metadata_equal_except_size']
    checks['cpio_entry_order_equal_r3'] = cpio_vs_r3['entry_order_equal']
    checks['cpio_noninit_payloads_equal_r3'] = cpio_vs_r3['noninit_payloads_byte_equal']
    checks['cpio_non_init_metadata_equal_r3'] = cpio_vs_r3['noninit_metadata_equal']

    mods3 = {r['name']: r['data'] for r in rows3 if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    mods4 = {r['name']: r['data'] for r in rows4 if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    modsP = {r['name']: r['data'] for r in rowsP if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
    checks['module_set_equal_r4'] = sorted(mods4) == sorted(modsP)
    checks['module_set_equal_r3'] = sorted(mods3) == sorted(modsP)
    checks['module_count_41'] = len(modsP) == 41
    checks['module_bytes_equal_r4'] = all(mods4.get(k) == v for k, v in modsP.items())
    checks['module_bytes_equal_r3'] = all(mods3.get(k) == v for k, v in modsP.items())
    checks['modules_dep_equal_r4'] = next(r['data'] for r in rows4 if r['name'] == 'modules/modules.dep') == next(r['data'] for r in rowsP if r['name'] == 'modules/modules.dep')
    checks['no_dwc3_no_pullup'] = 'modules/dwc3-no-pullup.ko' not in modsP
    checks['qnoc_hashes_pinned'] = (
        sh(modsP.get('modules/qnoc-qos.ko', b'')) == QNOC_QOS_SHA and
        sh(modsP.get('modules/qnoc-kona.ko', b'')) == QNOC_KONA_SHA)
    checks['arm_smmu_pinned'] = sh(modsP['modules/arm_smmu.ko']) == ARM_SMMU_SHA

    # Host-side tracepoint/config/cmd-db facts used by the instrumentation.
    icc_trace = KERNEL_TREE / 'drivers/interconnect/trace.h'
    qcom_trace = KERNEL_TREE / 'drivers/interconnect/qcom/trace.h'
    rpmh_trace = KERNEL_TREE / 'drivers/soc/qcom/trace-rpmh.h'
    bcm_voter_c = KERNEL_TREE / 'drivers/interconnect/qcom/bcm-voter.c'
    rpmh_c = KERNEL_TREE / 'drivers/soc/qcom/rpmh.c'
    cmd_db_c = KERNEL_TREE / 'drivers/soc/qcom/cmd-db.c'
    checks['host_trace_icc_header_events'] = all(x in icc_trace.read_text() for x in ['TRACE_SYSTEM interconnect', 'TRACE_EVENT(icc_set_bw,', 'TRACE_EVENT(icc_set_bw_end,'])
    checks['host_trace_qcom_header_bcm_event'] = all(x in qcom_trace.read_text() for x in ['TRACE_SYSTEM interconnect_qcom', 'TRACE_EVENT(bcm_voter_commit,', 'cmd_addr=0x%x cmd_data=0x%x'])
    checks['host_trace_rpmh_header_events'] = all(x in rpmh_trace.read_text() for x in ['TRACE_SYSTEM rpmh', 'TRACE_EVENT(rpmh_send_msg,', 'TRACE_EVENT(rpmh_tx_done,'])
    checks['host_bcm_trace_repeats_cmd0'] = 'trace_bcm_voter_commit(rpmh_state[state], cmd);' in bcm_voter_c.read_text()
    checks['host_rpmh_nonactive_batch_cached'] = 'if (state != RPMH_ACTIVE_ONLY_STATE)' in rpmh_c.read_text() and 'cache_batch(ctrlr, req);' in rpmh_c.read_text()
    checks['host_cmd_db_debugfs_format'] = all(x in cmd_db_c.read_text() for x in ['debugfs_create_file("cmd-db"', '0x%05x:', 'single_open'])
    cfg = KERNEL_CONFIG.read_text()
    checks['host_config_event_tracing'] = 'CONFIG_EVENT_TRACING=y' in cfg and 'CONFIG_TRACING=y' in cfg and 'CONFIG_DEBUG_FS=y' in cfg
    checks['host_config_no_function_tracer'] = 'CONFIG_FUNCTION_TRACER=y' not in cfg

    # Binary/source observability markers.
    initbin = next(r['data'] for r in rowsP if r['name'] == 'init')
    src = (OUT / 'init_kexecfull.c').read_text()
    r4src = (R4 / 'init_kexecfull.c').read_text()
    for tok, key in [
        (b'FX3ICC: ', 'init_bin_fx3icc'),
        (b'FX3ICC: dump rc=', 'init_bin_icc_error'),
        (b'/sys/kernel/debug/interconnect/interconnect_summary', 'init_bin_icc_path'),
        (b'_after current=', 'init_bin_udc_speed_after_fragment'),
        (b'FX3TRACE: ', 'init_bin_fx3trace'),
        (b'FX3TRACE: start ', 'init_bin_trace_start'),
        (b'FX3TRACE: unavailable', 'init_bin_trace_unavailable'),
        (b'FX3TRACE: truncated', 'init_bin_trace_truncated'),
        (b'FX3CMDB: ', 'init_bin_fx3cmddb'),
        (b'FX3CMDB: unavailable', 'init_bin_cmddb_unavailable'),
        (b'FX3CMDB: truncated', 'init_bin_cmddb_truncated'),
        (b'/sys/kernel/debug/cmd-db', 'init_bin_cmddb_path'),
        (b'events/interconnect/icc_set_bw/enable', 'init_bin_event_icc_set_bw'),
        (b'events/interconnect/icc_set_bw_end/enable', 'init_bin_event_icc_set_bw_end'),
        (b'events/interconnect_qcom/bcm_voter_commit/enable', 'init_bin_event_bcm_voter'),
        (b'events/rpmh/rpmh_send_msg/enable', 'init_bin_event_rpmh_send'),
        (b'events/rpmh/rpmh_tx_done/enable', 'init_bin_event_rpmh_done'),
        (b'FX3ADB', 'init_bin_adb_marker'),
        (b'ffs.adb', 'init_bin_ffs_adb'),
        (b'FX3S1', 'init_bin_early_smmu'),
        (b'FX3S2', 'init_bin_s2_marker'),
        (b'icc-r4p', 'init_bin_phase_r4p'),
    ]:
        checks[key] = tok in initbin
    checks['init_bin_no_old_udc_marker'] = b'FX3P2: udc_speed current=' not in initbin

    # Supply-chain order and the single R4' timing variable.
    checks['init_source_order'] = (
        src.index('loadrep("/modules/qcom_rpmh.ko");') <
        src.index('loadrep_params("/modules/arm_smmu.ko","disable_bypass=0")') <
        src.index('loadrep("/modules/gcc-sm8250.ko");') <
        src.index('loadrep("/modules/icc-bcm-voter.ko");') <
        src.index('loadrep("/modules/icc-rpmh.ko");') <
        src.index('\tfx3_trace_start();') <
        src.index('loadrep("/modules/qnoc-qos.ko");') <
        src.index('loadrep("/modules/qnoc-kona.ko");') <
        src.index('loadrep("/modules/dwc3-msm.ko");'))
    checks['trace_start_exactly_once'] = src.count('\tfx3_trace_start();') == 1
    checks['trace_start_after_icc_before_qnoc_qos'] = (
        src.index('loadrep("/modules/icc-rpmh.ko");') <
        src.index('\tfx3_trace_start();') <
        src.index('loadrep("/modules/qnoc-qos.ko");'))
    checks['init_source_adb_ffs_acm_fallback'] = (
        'phase2_adb_start();' in src and 'ffs.adb' in src and
        'fallback=configfs-acm' in src and 'configure_acm_gadget();' in src)
    checks['real_pullup'] = 'gadget_pullup=real' in src and 'dwc3-no-pullup' not in src
    checks['window_60s_kept'] = '#define ADB_WINDOW_SECONDS 60' in src and 'window_s=60' in src
    checks['init_source_no_d1d0_skip'] = 'apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src

    # R3/R4 ICC and UDC behavior retained.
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
    checks['icc_trace_cmddb_call_after_first_cnxn'] = 'adb_ctx.saw_cnxn && cnxn_ms < 0' in serve
    checks['icc_trace_cmddb_call_delayed_2s'] = 'adb_now_ms() - cnxn_ms >= 2000' in serve
    checks['icc_trace_cmddb_call_before_phase2_exit'] = serve.index('phase2_icc_and_trace_dump();', serve.index('if (adb_ctx.want_exit)')) < serve.index('window exit=requested')
    checks['combined_dump_calls_exactly_two_in_window'] = serve.count('phase2_icc_and_trace_dump();') == 2
    checks['adb_serve_logic_otherwise_kept'] = all(x in serve for x in ['adb_init(&adb_ctx, &adb_io_dev);', 'adb_drain_events();', 'adb_pump_rx();', 'window result=closed'])

    start = src.index('static void phase2_adb_start(void)')
    end = src.index('/* Shared by the freestanding init', start)
    adbstart = src[start:end]
    checks['udc_sample_after_gadget_bound_before_window'] = (
        adbstart.index('gadget result=BOUND') < adbstart.index('phase2_icc_log_udc_speed_after();') <
        adbstart.index('adb_serve(ADB_WINDOW_SECONDS);'))
    checks['udc_sampling_is_nonfatal'] = 'phase2_icc_log_udc_speed_after();\n\t\tadb_serve' in adbstart

    # R4 tracefs setup retained, with R4' standard enable order.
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
    order_positions = [
        trace_start_body.index('fx3_trace_write_leaf("buffer_size_kb", "8192")'),
        trace_start_body.index('fx3_trace_write_leaf("tracing_on", "0")'),
        trace_start_body.index('clear_rc = fx3_trace_clear()'),
        trace_start_body.index('fx3_trace_write_leaf("events/interconnect/icc_set_bw/enable", "1")'),
        trace_start_body.index('fx3_trace_write_leaf("events/interconnect/icc_set_bw_end/enable", "1")'),
        trace_start_body.index('fx3_trace_write_leaf("events/interconnect_qcom/bcm_voter_commit/enable", "1")'),
        trace_start_body.index('fx3_trace_write_leaf("events/rpmh/rpmh_send_msg/enable", "1")'),
        trace_start_body.index('fx3_trace_write_leaf("events/rpmh/rpmh_tx_done/enable", "1")'),
        trace_start_body.index('on_rc = fx3_trace_write_leaf("tracing_on", "1")'),
    ]
    checks['trace_start_standard_order'] = order_positions == sorted(order_positions)
    checks['trace_start_rc_marker'] = 'FX3TRACE: start rc=' in trace_start_body
    checks['trace_start_off_rc_logged'] = ' off_rc=' in trace_start_body and 'phase2_addnum(line, p, sizeof(line), off_rc);' in trace_start_body
    checks['trace_buffer_failure_not_start_fatal'] = 'if (buf_rc' not in trace_start_body and 'else if (buf_rc' not in trace_start_body
    checks['trace_rc_chain_covers_off_events_and_on'] = all(x in trace_start_body for x in [
        'if (off_rc < 0)', 'else if (clear_rc < 0)', 'else if (ev_icc < 0)',
        'else if (ev_icc_end < 0)', 'else if (ev_bcm < 0)', 'else if (ev_rpmh_send < 0)',
        'else if (ev_rpmh_done < 0)', 'else if (on_rc < 0)'])

    setup_start = src.index('static int adb_setup_gadget(void)')
    setup_end = src.index('static void phase2_icc_udc_sample', setup_start)
    setup = src[setup_start:setup_end]
    checks['trace_start_removed_from_adb_setup'] = 'fx3_trace_start();' not in setup
    checks['write_udc_kept_in_adb_setup'] = 'adb_write_str(ADB_GADGET "/UDC", ADB_UDC_NAME "\\n")' in setup
    checks['adb_setup_chain_not_reordered'] = setup.index('link_ffs_adb') < setup.index('write_UDC') < setup.index('verify_UDC')

    checks['trace_dump_once_guard'] = 'if (fx3_trace_dump_done)' in src and 'fx3_trace_dump_done = 1;' in src
    checks['trace_dump_constants'] = all(x in src for x in [
        'FX3_TRACE_DUMP_CAP 65536', 'FX3_TRACE_LINE_KEEP 960', 'char chunk[2048]',
    ])
    checks['trace_filter_tokens'] = all(x in src for x in ['"icc_set_bw"', '"bcm_voter_commit"', '"rpmh_send_msg"', '"rpmh_tx_done"'])
    dstart = src.index('static void fx3_trace_dump(void)')
    dend = src.index('#define FX3_CMDB_DUMP_CAP', dstart)
    dump = src[dstart:dend]
    checks['trace_dump_stops_tracing_before_read'] = dump.index('fx3_write_text(path, "0")') < dump.index('SYS_openat')
    checks['trace_dump_streaming_loop'] = 'SYS_read, fd, (long)chunk, sizeof(chunk)' in dump and 'total_bytes += n;' in dump
    checks['trace_dump_truncation_and_final'] = 'FX3TRACE: truncated\\n' in dump and 'FX3TRACE: lines=' in src and 'total_bytes=' in src

    # FX3CMDB streaming dump contract.
    checks['cmddb_helper_present'] = 'static void fx3_cmddb_dump(void)' in src
    checks['cmddb_constants'] = all(x in src for x in [
        'FX3_CMDB_DUMP_CAP 32768', 'FX3_CMDB_TRAILER_RESERVE 192',
        'FX3_CMDB_LINE_BUDGET (FX3_CMDB_DUMP_CAP - FX3_CMDB_TRAILER_RESERVE)',
        'FX3_CMDB_LINE_KEEP 960', 'FX3_CMDB_PATH "/sys/kernel/debug/cmd-db"',
    ])
    cmstart = src.index('static void fx3_cmddb_dump(void)')
    cmend = src.index('static void phase2_icc_and_trace_dump', cmstart)
    cmdb = src[cmstart:cmend]
    checks['cmddb_once_guard'] = 'if (fx3_cmddb_dump_done)' in cmdb and 'fx3_cmddb_dump_done = 1;' in cmdb
    checks['cmddb_exact_path_open_readonly'] = 'SYS_openat, AT_FDCWD, (long)FX3_CMDB_PATH, O_RDONLY, 0' in cmdb
    checks['cmddb_unavailable_nonfatal'] = 'FX3CMDB: unavailable\\n' in cmdb and 'fx3_cmddb_final(0, 0, 0);' in cmdb
    checks['cmddb_streaming_2kb_chunks'] = 'char chunk[2048]' in cmdb and 'SYS_read, fd, (long)chunk, sizeof(chunk)' in cmdb and 'total_bytes += n;' in cmdb
    checks['cmddb_line_prefix_and_cap'] = 'FX3CMDB: ' in src and 'FX3_CMDB_LINE_BUDGET' in src
    checks['cmddb_truncated_and_final'] = 'FX3CMDB: truncated\\n' in cmdb and 'FX3CMDB: lines=' in src and ' bytes=' in src and ' total_bytes=' in src
    checks['cmddb_no_sleep_or_poll'] = all(x not in cmdb for x in ['SYS_ppoll', 'adb_sleep_ms', 'nsleep(', 'for (;;){}'])
    checks['cmddb_call_exactly_once'] = src.count('\tfx3_cmddb_dump();') == 1

    combined_start = src.index('static void phase2_icc_and_trace_dump(void)')
    combined_end = src.index('static void adb_serve', combined_start)
    combined = src[combined_start:combined_end]
    checks['combined_order_icc_trace_cmddb'] = (
        combined.index('phase2_icc_dump_summary();') <
        combined.index('fx3_trace_dump();') <
        combined.index('fx3_cmddb_dump();'))

    checks['phase_marker_r4p'] = 'gadget=functionfs-adb+icc-r4p' in src and r'gadget=functionfs-adb+icc-r4\n' not in src

    # Diff shape: the patch must be exactly the R4->R4' source diff; no supply
    # chain, module loading, ADB, ACM, SMMU, or write_UDC mechanism may be
    # added/removed.  Moving the trace-start line is the single timing change.
    patch = (TASK / 'init-diff-vs-r4.patch').read_text()
    regenerated = ''.join(difflib.unified_diff(
        r4src.splitlines(True), src.splitlines(True),
        fromfile='r4/init_kexecfull.c', tofile='r4p/init_kexecfull.c'))
    checks['init_diff_patch_matches_actual_source'] = patch == regenerated
    removed = [x[1:] for x in patch.splitlines() if x.startswith('-') and not x.startswith('---')]
    added = [x[1:] for x in patch.splitlines() if x.startswith('+') and not x.startswith('+++')]
    forbidden = [
        'loadrep', 'configure_acm_gadget', 'adb_descs', 'adb_write_str(ADB_GADGET "/UDC"',
        'loadrep_params("/modules/arm_smmu', 'loadrep("/modules/dwc3-msm', 'loadrep("/modules/qnoc',
        'ffs.adb', 'adb_step("write_UDC"', 'adb_step("verify_UDC"'
    ]
    mechanism_removed = [line for line in removed if any(f in line for f in forbidden)]
    mechanism_added = [line for line in added if any(f in line for f in forbidden)]
    checks['init_diff_no_supply_chain_removal'] = not mechanism_removed
    checks['init_diff_no_supply_chain_addition'] = not mechanism_added
    checks['init_diff_trace_start_moved_once'] = (
        sum('fx3_trace_start();' in line for line in removed) == 1 and
        sum('fx3_trace_start();' in line for line in added) == 1)
    checks['init_diff_has_cmddb'] = any('fx3_cmddb_dump();' in line for line in added) and any('FX3_CMDB_DUMP_CAP 32768' in line for line in added)
    checks['init_diff_has_standard_trace_order'] = any('tracing_on", "0"' in line for line in added) and any(' off_rc=' in line for line in added)
    checks['init_diff_has_r4p_marker'] = any('gadget=functionfs-adb+icc-r4p' in line for line in added)

    # ABI CRC audit, using the same kernel and peer symvers as R4/R3.
    kern = symvers(A / 'arm_smmu-breadcrumb-20261129/kernel/Module.symvers')
    peer = symvers(A / 'adc5-channel-repair-20261129/build/kbuild-out/Module.symvers')
    abi = {'modules': {}, 'mismatches': 0, 'untracked': 0, 'checked': 0, 'module_layout_counts': {}}
    for name, data in sorted(modsP.items()):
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
        'patch': sha(TASK / 'init-diff-vs-r4.patch'),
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
        'patch': sha(TASK / 'init-diff-vs-r4.patch'),
    }
    checks['deterministic_rebuild'] = rb.returncode == 0 and before == after

    cpio_vs_r4.update({
        'module_count': len(modsP),
        'module_names': sorted(Path(x).name for x in modsP),
    })
    cpio_vs_r3.update({
        'module_count': len(modsP),
        'module_names': sorted(Path(x).name for x in modsP),
    })
    (EV / 'cpio-diff-vs-r4.json').write_text(json.dumps(cpio_vs_r4, indent=2, sort_keys=True) + '\n')
    (EV / 'cpio-diff-vs-r3.json').write_text(json.dumps(cpio_vs_r3, indent=2, sort_keys=True) + '\n')
    (EV / 'module-abi-audit.json').write_text(json.dumps(abi, indent=2, sort_keys=True) + '\n')
    report = {
        'image': str(image),
        'image_sha256': before['img'],
        'image_size': image.stat().st_size,
        'initramfs_cpio_sha256': before['cpio'],
        'initramfs_cpio_gz_sha256': before['gz'],
        'init_binary_sha256': before['init'],
        'init_source_sha256': before['src'],
        'init_diff_vs_r4_sha256': before['patch'],
        'abi': {k: abi[k] for k in ['mismatches', 'untracked', 'checked', 'module_layout_counts']},
        'checks': checks,
        'failed': [k for k, v in checks.items() if not v],
    }
    (EV / 'static-checks.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1 if report['failed'] else 0


if __name__ == '__main__':
    sys.exit(main())
