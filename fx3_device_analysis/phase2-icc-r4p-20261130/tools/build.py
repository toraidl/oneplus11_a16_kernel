#!/usr/bin/env python3
"""Build phase2-icc-r4p.img from the passed-on-device Phase2 ICC R4 image.

Host-only offline build.  The R4 initramfs is used as the byte pinned base;
only /init is replaced.  Kernel, DTB, cmdline, module bytes and the USB/SMMU
module ordering are not regenerated or altered here.  R4' (r4p) deliberately
keeps the R4 supply chain unchanged and moves only the trace start point,
while adding a one-shot cmd-db text dump at the existing dump trigger.
"""
import difflib
import gzip
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
OUT = TASK / 'candidate'
LOG = OUT / 'logs'
A = TASK.parent
R4 = A / 'phase2-icc-r4-20261130' / 'candidate'
CLANG = '/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang'

EXPECTED = {
    'r4_image': '3f7e1d6f03b044953a1607793030dd6e1c20ddabaec586cdf38911841e879b76',
    'r4_cpio': 'efb46dfe13f5b1824d5189bf5e4cdeee81f715c7a8655ec34504128db066f6ea',
    'r4_init_source': '562ac19f1b95f133c1eaacb6081f700e3c5c60790131820b822861085f3dcdfa',
    'kernel': '5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4',
    'dtb': '49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef',
    'cmdline': '91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def shb(b):
    return hashlib.sha256(b).hexdigest()


def must(c, m):
    if not c:
        raise SystemExit('FAIL: ' + m)


def replace_once(src, old, new, label):
    count = src.count(old)
    must(count == 1, f'{label} anchor count {count}')
    return src.replace(old, new, 1)


def parse_newc(data):
    rows = []
    off = 0
    while off + 110 <= len(data):
        h = data[off:off + 110]
        must(h[:6] == b'070701', f'bad newc magic at {off}')
        f = [int(h[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        ns, sz = f[11], f[6]
        no = off + 110
        name = data[no:no + ns - 1].decode()
        fo = (no + ns + 3) & ~3
        end = fo + sz
        row = {'name': name, 'fields': f, 'data': data[fo:end], 'trailer': name == 'TRAILER!!!'}
        rows.append(row)
        if row['trailer']:
            break
        off = (end + 3) & ~3
    return rows


def newc(rows):
    out = bytearray()
    for r in rows:
        f = list(r['fields'])
        name = r['name'].encode() + b'\0'
        data = r['data']
        if r['trailer']:
            f = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0]
            data = b''
        else:
            f[6] = len(data)
            f[11] = len(name)
        out += b'070701' + b''.join(f'{x:08x}'.encode() for x in f) + name
        out += b'\0' * ((4 - (110 + len(name)) % 4) % 4) + data + b'\0' * ((4 - len(data) % 4) % 4)
    return bytes(out)


def compile_init(src, out):
    cmd = [
        CLANG, '--target=aarch64-linux-gnu', '-fuse-ld=lld', '-nostdlib',
        '-static', '-fno-pie', '-fno-builtin',
        '-Werror=implicit-function-declaration', '-Wl,-e,_start',
        '-Wl,--build-id=none', '-O2', '-o', str(out), str(src)
    ]
    env = dict(os.environ)
    env['TMPDIR'] = str(TASK / 'tmp')
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    (LOG / 'init-compile.log').write_text('$ ' + ' '.join(cmd) + '\n' + r.stdout + r.stderr)
    must(r.returncode == 0, 'init compile failed; see candidate/logs/init-compile.log')


CMDB_HELPERS = r'''
#define FX3_CMDB_DUMP_CAP 32768
#define FX3_CMDB_TRAILER_RESERVE 192
#define FX3_CMDB_LINE_BUDGET (FX3_CMDB_DUMP_CAP - FX3_CMDB_TRAILER_RESERVE)
#define FX3_CMDB_LINE_KEEP 960
#define FX3_CMDB_PATH "/sys/kernel/debug/cmd-db"
static int fx3_cmddb_dump_done;

static int fx3_cmddb_emit_line(const unsigned char *s, int n, int line_long, long *out_bytes)
{
	char line[1024];
	int p = 0, i, trunc = 0;

	p = addstr(line, p, sizeof(line), "FX3CMDB: ");
	for (i = 0; i < n; i++) {
		unsigned char c = s[i];
		if (c == '\r')
			continue;
		if (p >= (int)sizeof(line) - 6) {
			trunc = 1;
			break;
		}
		if (c == '\t')
			c = ' ';
		if (c >= 32 && c < 127)
			line[p++] = (char)c;
		else
			line[p++] = '?';
	}
	if (line_long || trunc)
		p = addstr(line, p, sizeof(line), "...");
	line[p++] = '\n';
	line[p] = 0;
	if (*out_bytes + p > FX3_CMDB_LINE_BUDGET)
		return 0;
	klog(line);
	*out_bytes += p;
	return 1;
}

static void fx3_cmddb_counted_log(const char *m, long *out_bytes)
{
	int len = 0;
	while (m[len])
		len++;
	klog(m);
	*out_bytes += len;
}

static void fx3_cmddb_final(long lines, long bytes, long total_bytes)
{
	char line[192];
	int p = 0;

	p = addstr(line, p, sizeof(line), "FX3CMDB: lines=");
	p = phase2_addnum(line, p, sizeof(line), lines);
	p = addstr(line, p, sizeof(line), " bytes=");
	p = phase2_addnum(line, p, sizeof(line), bytes);
	p = addstr(line, p, sizeof(line), " total_bytes=");
	p = phase2_addnum(line, p, sizeof(line), total_bytes);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
}

static void fx3_cmddb_dump(void)
{
	char chunk[2048];
	unsigned char linebuf[FX3_CMDB_LINE_KEEP];
	long fd, n, i;
	long total_bytes = 0, out_bytes = 0;
	int ll = 0, line_long = 0;
	int lines = 0, truncated = 0, stop = 0;

	if (fx3_cmddb_dump_done)
		return;
	fx3_cmddb_dump_done = 1;

	fd = sc4(SYS_openat, AT_FDCWD, (long)FX3_CMDB_PATH, O_RDONLY, 0);
	if (fd < 0) {
		klog("FX3CMDB: unavailable\n");
		fx3_cmddb_final(0, 0, 0);
		return;
	}

	for (;;) {
		n = sc3(SYS_read, fd, (long)chunk, sizeof(chunk));
		if (n < 0)
			break;
		if (n == 0)
			break;
		total_bytes += n;
		for (i = 0; i < n; i++) {
			unsigned char c = (unsigned char)chunk[i];
			if (c == '\n') {
				if (fx3_cmddb_emit_line(linebuf, ll, line_long, &out_bytes))
					lines++;
				else
					truncated = 1;
				ll = 0;
				line_long = 0;
				if (truncated) {
					stop = 1;
					break;
				}
			} else {
				if (ll < FX3_CMDB_LINE_KEEP)
					linebuf[ll++] = c;
				else
					line_long = 1;
			}
		}
		if (stop)
			break;
	}
	if (!stop && ll) {
		if (fx3_cmddb_emit_line(linebuf, ll, line_long, &out_bytes))
			lines++;
		else
			truncated = 1;
	}
	sc3(SYS_close, fd, 0, 0);
	if (truncated)
		fx3_cmddb_counted_log("FX3CMDB: truncated\n", &out_bytes);
	fx3_cmddb_final(lines, out_bytes, total_bytes);
}

'''


def transform_init(src):
    must('apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src,
         'D1/D0 skip branch present in base')
    must('FX3ICC: dump rc=' in src and 'phase2_icc_dump_summary' in src,
         'R3/R4 ICC helper missing')
    must('FX3TRACE: start rc=' in src and 'static void fx3_trace_start(void)' in src,
         'R4 trace helper missing')
    must('FX3CMDB:' not in src, 'R4 source unexpectedly already has FX3CMDB')
    must('configure_acm_gadget();' in src and 'ffs.adb' in src,
         'ADB/ACM base logic missing')

    # 1. Remove the R4 trace start from adb_setup_gadget(); the helper itself stays.
    old_udc_call = '\tfx3_trace_start();\n\trc = adb_write_str(ADB_GADGET "/UDC", ADB_UDC_NAME "\\n");\n'
    new_udc_call = '\trc = adb_write_str(ADB_GADGET "/UDC", ADB_UDC_NAME "\\n");\n'
    src = replace_once(src, old_udc_call, new_udc_call, 'R4 write_UDC trace-start')

    # 2. Move trace start to the single timing variable: after icc-rpmh, before qnoc-qos.
    icc_anchor = '\tloadrep("/modules/icc-rpmh.ko");\n'
    src = replace_once(src, icc_anchor, icc_anchor + '\tfx3_trace_start();\n', 'icc-rpmh loadrep')

    # 3. Use the standard trace enable order: buffer, tracing off, clear, events, tracing on.
    src = replace_once(src,
        '\tlong buf_rc, clear_rc, on_rc;\n',
        '\tlong buf_rc, off_rc, clear_rc, on_rc;\n',
        'trace rc declaration')
    old_order = (
        '\tbuf_rc = fx3_trace_write_leaf("buffer_size_kb", "8192");\n'
        '\tclear_rc = fx3_trace_clear();\n'
        '\ton_rc = fx3_trace_write_leaf("tracing_on", "1");\n'
        '\tev_icc = fx3_trace_write_leaf("events/interconnect/icc_set_bw/enable", "1");\n'
        '\tev_icc_end = fx3_trace_write_leaf("events/interconnect/icc_set_bw_end/enable", "1");\n'
        '\tev_bcm = fx3_trace_write_leaf("events/interconnect_qcom/bcm_voter_commit/enable", "1");\n'
        '\tev_rpmh_send = fx3_trace_write_leaf("events/rpmh/rpmh_send_msg/enable", "1");\n'
        '\tev_rpmh_done = fx3_trace_write_leaf("events/rpmh/rpmh_tx_done/enable", "1");\n'
    )
    new_order = (
        '\tbuf_rc = fx3_trace_write_leaf("buffer_size_kb", "8192");\n'
        '\toff_rc = fx3_trace_write_leaf("tracing_on", "0");\n'
        '\tclear_rc = fx3_trace_clear();\n'
        '\tev_icc = fx3_trace_write_leaf("events/interconnect/icc_set_bw/enable", "1");\n'
        '\tev_icc_end = fx3_trace_write_leaf("events/interconnect/icc_set_bw_end/enable", "1");\n'
        '\tev_bcm = fx3_trace_write_leaf("events/interconnect_qcom/bcm_voter_commit/enable", "1");\n'
        '\tev_rpmh_send = fx3_trace_write_leaf("events/rpmh/rpmh_send_msg/enable", "1");\n'
        '\tev_rpmh_done = fx3_trace_write_leaf("events/rpmh/rpmh_tx_done/enable", "1");\n'
        '\ton_rc = fx3_trace_write_leaf("tracing_on", "1");\n'
    )
    src = replace_once(src, old_order, new_order, 'trace start write order')

    old_rc = (
        '\tif (clear_rc < 0)\n'
        '\t\trc = clear_rc;\n'
        '\telse if (on_rc < 0)\n'
        '\t\trc = on_rc;\n'
        '\telse if (ev_icc < 0)\n'
        '\t\trc = ev_icc;\n'
        '\telse if (ev_icc_end < 0)\n'
        '\t\trc = ev_icc_end;\n'
        '\telse if (ev_bcm < 0)\n'
        '\t\trc = ev_bcm;\n'
        '\telse if (ev_rpmh_send < 0)\n'
        '\t\trc = ev_rpmh_send;\n'
        '\telse if (ev_rpmh_done < 0)\n'
        '\t\trc = ev_rpmh_done;\n'
    )
    new_rc = (
        '\tif (off_rc < 0)\n'
        '\t\trc = off_rc;\n'
        '\telse if (clear_rc < 0)\n'
        '\t\trc = clear_rc;\n'
        '\telse if (ev_icc < 0)\n'
        '\t\trc = ev_icc;\n'
        '\telse if (ev_icc_end < 0)\n'
        '\t\trc = ev_icc_end;\n'
        '\telse if (ev_bcm < 0)\n'
        '\t\trc = ev_bcm;\n'
        '\telse if (ev_rpmh_send < 0)\n'
        '\t\trc = ev_rpmh_send;\n'
        '\telse if (ev_rpmh_done < 0)\n'
        '\t\trc = ev_rpmh_done;\n'
        '\telse if (on_rc < 0)\n'
        '\t\trc = on_rc;\n'
    )
    src = replace_once(src, old_rc, new_rc, 'trace start rc chain')

    log_anchor = (
        '\tp = addstr(line, p, sizeof(line), " buffer_rc=");\n'
        '\tp = phase2_addnum(line, p, sizeof(line), buf_rc);\n'
    )
    src = replace_once(src, log_anchor, log_anchor +
        '\tp = addstr(line, p, sizeof(line), " off_rc=");\n'
        '\tp = phase2_addnum(line, p, sizeof(line), off_rc);\n',
        'trace start off_rc log')

    # 4. Add the one-shot streaming cmd-db dump and invoke it at the same two
    # existing dump triggers through the combined helper (CNXN+2s / phase2-exit).
    combined_anchor = 'static void phase2_icc_and_trace_dump(void)\n'
    src = replace_once(src, combined_anchor, CMDB_HELPERS + combined_anchor, 'combined dump anchor')
    old_combined = (
        'static void phase2_icc_and_trace_dump(void)\n'
        '{\n'
        '\tphase2_icc_dump_summary();\n'
        '\tfx3_trace_dump();\n'
        '}\n'
    )
    new_combined = (
        'static void phase2_icc_and_trace_dump(void)\n'
        '{\n'
        '\tphase2_icc_dump_summary();\n'
        '\tfx3_trace_dump();\n'
        '\tfx3_cmddb_dump();\n'
        '}\n'
    )
    src = replace_once(src, old_combined, new_combined, 'combined cmddb call')

    # 5. Informational phase marker only.
    src = replace_once(src, 'gadget=functionfs-adb+icc-r4', 'gadget=functionfs-adb+icc-r4p', 'R4 phase marker')

    # Post-transform invariants: no supply-chain logic may have moved or been rewritten.
    for tok in [
        'FX3TRACE: unavailable', 'FX3TRACE: start rc=', 'FX3TRACE: truncated',
        'FX3TRACE: lines=', 'buffer_size_kb', 'tracing_on',
        'events/interconnect/icc_set_bw/enable',
        'events/interconnect/icc_set_bw_end/enable',
        'events/interconnect_qcom/bcm_voter_commit/enable',
        'events/rpmh/rpmh_send_msg/enable',
        'events/rpmh/rpmh_tx_done/enable',
        'FX3CMDB: unavailable', 'FX3CMDB: truncated', 'FX3CMDB: lines=',
        'char chunk[2048]', 'fx3_cmddb_dump();',
        'phase2_icc_and_trace_dump();',
        'FX3ICC: dump rc=', 'FX3ICC: lines=', 'interconnect_summary',
        'FX3P2: udc_speed_after current=', 'phase2_icc_log_udc_speed_after();',
        'configure_acm_gadget();', 'loadrep("/modules/dwc3-msm.ko");',
        'gadget_pullup=real', 'fallback=configfs-acm',
        'gadget=functionfs-adb+icc-r4p'
    ]:
        must(tok in src, 'missing init token ' + tok)
    must(r'gadget=functionfs-adb+icc-r4\n' not in src, 'old R4 phase marker survived')
    must('FX3P2: udc_speed current=' not in src, 'old immediate UDC marker survived')
    must('apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src,
         'D1/D0 skip branch introduced')
    must(src.count('\tfx3_trace_start();') == 1, 'trace start call count')
    must(src.index('loadrep("/modules/icc-rpmh.ko");') < src.index('\tfx3_trace_start();') < src.index('loadrep("/modules/qnoc-qos.ko");'),
         'trace start must be after icc-rpmh and before qnoc-qos')
    must(src.index('loadrep("/modules/qnoc-qos.ko");') < src.index('loadrep("/modules/qnoc-kona.ko");') < src.index('loadrep("/modules/dwc3-msm.ko");'),
         'qnoc/dwc3 order')
    setup_start = src.index('static int adb_setup_gadget(void)')
    setup_end = src.index('static void phase2_icc_udc_sample', setup_start)
    setup = src[setup_start:setup_end]
    must('fx3_trace_start();' not in setup, 'trace start remained in adb_setup_gadget')
    must('adb_write_str(ADB_GADGET "/UDC"' in setup, 'write_UDC missing')
    return src


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    LOG.mkdir(parents=True, exist_ok=True)
    (OUT / 'evidence').mkdir(parents=True, exist_ok=True)
    (TASK / 'tmp').mkdir(exist_ok=True)

    pins = [
        ('r4_image', R4 / 'phase2-icc-r4.img'),
        ('r4_cpio', R4 / 'initramfs-kcap.cpio'),
        ('r4_init_source', R4 / 'init_kexecfull.c'),
        ('kernel', R4 / 'kernel.Image'),
        ('dtb', R4 / 'dtb-v3e.dtb'),
        ('cmdline', R4 / 'cmdline.txt'),
    ]
    for k, p in pins:
        must(p.exists(), f'missing {p}')
        must(sha(p) == EXPECTED[k], f'{k} hash {sha(p)} != {EXPECTED[k]}')

    r4src = (R4 / 'init_kexecfull.c').read_text()
    src = transform_init(r4src)
    init_c = OUT / 'init_kexecfull.c'
    init = OUT / 'init_kexecfull'
    init_c.write_text(src)
    diff = ''.join(difflib.unified_diff(
        r4src.splitlines(True), src.splitlines(True),
        fromfile='r4/init_kexecfull.c', tofile='r4p/init_kexecfull.c'))
    (TASK / 'init-diff-vs-r4.patch').write_text(diff)
    (OUT / 'init-diff-vs-r4.patch').write_text(diff)
    compile_init(init_c, init)

    rows = parse_newc((R4 / 'initramfs-kcap.cpio').read_bytes())
    ir = [r for r in rows if r['name'] == 'init']
    must(len(ir) == 1, 'init entry')
    ir[0]['data'] = init.read_bytes()
    names = sorted(r['name'][8:] for r in rows if r['name'].startswith('modules/') and r['name'].endswith('.ko'))
    must(len(names) == 41, f'module count {len(names)}')
    must('dwc3-no-pullup.ko' not in names, 'no-pullup packed')

    cpio = newc(rows)
    gz = gzip.compress(cpio, compresslevel=9, mtime=0)
    (OUT / 'initramfs-kcap.cpio').write_bytes(cpio)
    (OUT / 'initramfs-kcap.cpio.gz').write_bytes(gz)
    (OUT / 'kernel.Image').write_bytes((R4 / 'kernel.Image').read_bytes())
    (OUT / 'dtb-v3e.dtb').write_bytes((R4 / 'dtb-v3e.dtb').read_bytes())
    (OUT / 'cmdline.txt').write_bytes((R4 / 'cmdline.txt').read_bytes())
    (OUT / 'modules.dep').write_bytes(next(r['data'] for r in rows if r['name'] == 'modules/modules.dep'))

    image = OUT / 'phase2-icc-r4p.img'
    cmdline = (OUT / 'cmdline.txt').read_text().strip()
    r = subprocess.run([
        sys.executable, str(TASK / 'tools/pack_boot.py'), str(image),
        str(OUT / 'kernel.Image'), str(OUT / 'initramfs-kcap.cpio.gz'),
        str(OUT / 'dtb-v3e.dtb'), cmdline
    ], capture_output=True, text=True)
    (LOG / 'pack_boot.log').write_text(r.stdout + r.stderr)
    must(r.returncode == 0, 'pack_boot failed')

    prov = {
        'package': 'msm-dwc3-phase2-icc-r4p',
        'device_operations_performed': False,
        'git_committed': False,
        'base': {
            'r4_image': EXPECTED['r4_image'],
            'r4_cpio': EXPECTED['r4_cpio'],
            'r4_init_source': EXPECTED['r4_init_source'],
        },
        'kernel_image_sha256': sha(OUT / 'kernel.Image'),
        'dtb_sha256': sha(OUT / 'dtb-v3e.dtb'),
        'cmdline_sha256': sha(OUT / 'cmdline.txt'),
        'init_source_sha256': sha(init_c),
        'init_binary_sha256': sha(init),
        'initramfs_cpio_sha256': shb(cpio),
        'initramfs_cpio_gz_sha256': sha(OUT / 'initramfs-kcap.cpio.gz'),
        'boot_image_sha256': sha(image),
        'boot_image_size': image.stat().st_size,
        'module_count': len(names),
        'modules': names,
        'init_delta': [
            'remove fx3_trace_start() from adb_setup_gadget() while retaining the helper',
            'start the five R4 tracepoints after icc-rpmh.ko and before qnoc-qos.ko',
            'use standard trace order: buffer size, tracing_on=0, clear trace, enable events, tracing_on=1',
            'add one-shot streaming FX3CMDB dump of /sys/kernel/debug/cmd-db at the existing CNXN+2s or phase2-exit dump point',
            'phase string icc-r4 -> icc-r4p',
        ],
        'checks': {
            'only_init_entry_replaced_in_initramfs': True,
            'dtb_bytes_r4_exact': True,
            'kernel_bytes_r4_exact': True,
            'module_bytes_r4_exact': True,
            'adb_ffs_kept': 'ffs.adb' in src,
            'acm_fallback_kept': 'fallback=configfs-acm' in src,
            'd1d0_skip_absent': True,
            'early_arm_smmu_before_gcc': src.index('FX3S1: early_arm_smmu before_gcc=1') < src.index('loadrep("/modules/gcc-sm8250.ko");'),
            'real_pullup': 'gadget_pullup=real' in src,
        },
    }
    (OUT / 'build-provenance.json').write_text(json.dumps(prov, indent=2, sort_keys=True) + '\n')
    print(json.dumps(prov, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
