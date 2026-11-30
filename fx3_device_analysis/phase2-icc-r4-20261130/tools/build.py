#!/usr/bin/env python3
"""Build phase2-icc-r4.img from the passed-on-device Phase2 ICC R3 image.

Host-only offline build.  The R3 initramfs is used as the byte pinned base;
only /init is replaced.  Kernel, DTB, cmdline, module bytes and the USB/SMMU
module ordering are not regenerated or altered here.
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
R3 = A / 'phase2-icc-r3-20261130' / 'candidate'
CLANG = '/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang'

EXPECTED = {
    'r3_image': '2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e',
    'r3_cpio': 'b2c7b8b5fb1982cc4710f0e65b617b0a6a466a6de051440297f555d474ba916f',
    'r3_init_source': '71fac46724d9e6e88a4794e12b86a51b1b9d4479ef1fcb9ec3b657c6eaad3101',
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


TRACE_HELPERS = r'''
#define FX3_TRACE_DUMP_CAP 65536
#define FX3_TRACE_TRAILER_RESERVE 192
#define FX3_TRACE_LINE_BUDGET (FX3_TRACE_DUMP_CAP - FX3_TRACE_TRAILER_RESERVE)
#define FX3_TRACE_LINE_KEEP 960
#define FX3_TRACE_TAIL_CAP 24
#define FX3_TRACING_ROOT "/sys/kernel/tracing"
#define FX3_DEBUG_TRACING_ROOT "/sys/kernel/debug/tracing"
static char fx3_trace_root[80];
static int fx3_trace_available;
static int fx3_trace_dump_done;

static void fx3_trace_join(char *out, int cap, const char *root, const char *leaf)
{
	int p = 0;
	out[0] = 0;
	p = addstr(out, p, cap, root);
	p = addstr(out, p, cap, "/");
	p = addstr(out, p, cap, leaf);
}

static int fx3_trace_ready(const char *root)
{
	char path[160];
	fx3_trace_join(path, sizeof(path), root, "events");
	return exists(path);
}

static int fx3_trace_select_root(void)
{
	if (fx3_trace_ready(FX3_TRACING_ROOT)) {
		phase2_copy_cstr(fx3_trace_root, sizeof(fx3_trace_root), FX3_TRACING_ROOT);
		return 1;
	}
	sc3(SYS_mkdirat, AT_FDCWD, (long)FX3_TRACING_ROOT, 0755);
	sc5(SYS_mount, (long)"tracefs", (long)FX3_TRACING_ROOT, (long)"tracefs", 0, 0);
	if (fx3_trace_ready(FX3_TRACING_ROOT)) {
		phase2_copy_cstr(fx3_trace_root, sizeof(fx3_trace_root), FX3_TRACING_ROOT);
		return 1;
	}

	sc3(SYS_mkdirat, AT_FDCWD, (long)"/sys/kernel/debug", 0755);
	sc5(SYS_mount, (long)"debugfs", (long)"/sys/kernel/debug", (long)"debugfs", 0, 0);
	if (fx3_trace_ready(FX3_DEBUG_TRACING_ROOT)) {
		phase2_copy_cstr(fx3_trace_root, sizeof(fx3_trace_root), FX3_DEBUG_TRACING_ROOT);
		return 1;
	}
	sc3(SYS_mkdirat, AT_FDCWD, (long)FX3_DEBUG_TRACING_ROOT, 0755);
	sc5(SYS_mount, (long)"tracefs", (long)FX3_DEBUG_TRACING_ROOT, (long)"tracefs", 0, 0);
	if (fx3_trace_ready(FX3_DEBUG_TRACING_ROOT)) {
		phase2_copy_cstr(fx3_trace_root, sizeof(fx3_trace_root), FX3_DEBUG_TRACING_ROOT);
		return 1;
	}
	return 0;
}

static long fx3_write_text(const char *path, const char *value)
{
	long fd, n;
	int len = 0;

	while (value[len])
		len++;
	fd = sc4(SYS_openat, AT_FDCWD, (long)path, 1, 0);
	if (fd < 0)
		return fd;
	n = sc3(SYS_write, fd, (long)value, len);
	sc3(SYS_close, fd, 0, 0);
	if (n < 0)
		return n;
	if (n != len)
		return -5;
	return 0;
}

static long fx3_trace_write_leaf(const char *leaf, const char *value)
{
	char path[160];
	fx3_trace_join(path, sizeof(path), fx3_trace_root, leaf);
	return fx3_write_text(path, value);
}

static long fx3_trace_clear(void)
{
	char path[160];
	long fd;

	fx3_trace_join(path, sizeof(path), fx3_trace_root, "trace");
	fd = sc4(SYS_openat, AT_FDCWD, (long)path, 1 | 01000, 0);
	if (fd < 0)
		return fd;
	sc3(SYS_close, fd, 0, 0);
	return 0;
}

static void fx3_trace_start(void)
{
	long buf_rc, clear_rc, on_rc;
	long ev_icc, ev_icc_end, ev_bcm, ev_rpmh_send, ev_rpmh_done;
	long rc = 0;
	char line[420];
	int p = 0;

	fx3_trace_available = 0;
	fx3_trace_root[0] = 0;
	if (!fx3_trace_select_root()) {
		klog("FX3TRACE: unavailable\n");
		return;
	}
	fx3_trace_available = 1;

	buf_rc = fx3_trace_write_leaf("buffer_size_kb", "8192");
	clear_rc = fx3_trace_clear();
	on_rc = fx3_trace_write_leaf("tracing_on", "1");
	ev_icc = fx3_trace_write_leaf("events/interconnect/icc_set_bw/enable", "1");
	ev_icc_end = fx3_trace_write_leaf("events/interconnect/icc_set_bw_end/enable", "1");
	ev_bcm = fx3_trace_write_leaf("events/interconnect_qcom/bcm_voter_commit/enable", "1");
	ev_rpmh_send = fx3_trace_write_leaf("events/rpmh/rpmh_send_msg/enable", "1");
	ev_rpmh_done = fx3_trace_write_leaf("events/rpmh/rpmh_tx_done/enable", "1");

	if (clear_rc < 0)
		rc = clear_rc;
	else if (on_rc < 0)
		rc = on_rc;
	else if (ev_icc < 0)
		rc = ev_icc;
	else if (ev_icc_end < 0)
		rc = ev_icc_end;
	else if (ev_bcm < 0)
		rc = ev_bcm;
	else if (ev_rpmh_send < 0)
		rc = ev_rpmh_send;
	else if (ev_rpmh_done < 0)
		rc = ev_rpmh_done;

	p = addstr(line, p, sizeof(line), "FX3TRACE: start rc=");
	p = phase2_addnum(line, p, sizeof(line), rc);
	p = addstr(line, p, sizeof(line), " root=");
	p = addstr(line, p, sizeof(line), fx3_trace_root);
	p = addstr(line, p, sizeof(line), " buffer_rc=");
	p = phase2_addnum(line, p, sizeof(line), buf_rc);
	p = addstr(line, p, sizeof(line), " clear_rc=");
	p = phase2_addnum(line, p, sizeof(line), clear_rc);
	p = addstr(line, p, sizeof(line), " on_rc=");
	p = phase2_addnum(line, p, sizeof(line), on_rc);
	p = addstr(line, p, sizeof(line), " ev_icc_set_bw=");
	p = phase2_addnum(line, p, sizeof(line), ev_icc);
	p = addstr(line, p, sizeof(line), " ev_icc_set_bw_end=");
	p = phase2_addnum(line, p, sizeof(line), ev_icc_end);
	p = addstr(line, p, sizeof(line), " ev_bcm_voter_commit=");
	p = phase2_addnum(line, p, sizeof(line), ev_bcm);
	p = addstr(line, p, sizeof(line), " ev_rpmh_send_msg=");
	p = phase2_addnum(line, p, sizeof(line), ev_rpmh_send);
	p = addstr(line, p, sizeof(line), " ev_rpmh_tx_done=");
	p = phase2_addnum(line, p, sizeof(line), ev_rpmh_done);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
}

static int fx3_tail_has_token(const char *tail, int tail_len, const char *tok)
{
	int tl = 0, i;

	while (tok[tl])
		tl++;
	if (tl > tail_len)
		return 0;
	for (i = 0; i < tl; i++)
		if (tail[tail_len - tl + i] != tok[i])
			return 0;
	return 1;
}

static int fx3_trace_feed_tail(char *tail, int *tail_len, unsigned char c)
{
	static const char *const tokens[] = {
		"icc_set_bw", "bcm_voter_commit", "rpmh_send_msg", "rpmh_tx_done"
	};
	int i, hit = 0;

	if (*tail_len >= FX3_TRACE_TAIL_CAP) {
		for (i = 1; i < *tail_len; i++)
			tail[i - 1] = tail[i];
		*tail_len = *tail_len - 1;
	}
	tail[(*tail_len)++] = (char)c;
	for (i = 0; i < (int)(sizeof(tokens) / sizeof(tokens[0])); i++)
		if (fx3_tail_has_token(tail, *tail_len, tokens[i]))
			hit = 1;
	return hit;
}

static int fx3_trace_emit_line(const unsigned char *s, int n, int line_long, long *out_bytes)
{
	char line[1024];
	int p = 0, i, trunc = 0;

	p = addstr(line, p, sizeof(line), "FX3TRACE: ");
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
	if (*out_bytes + p > FX3_TRACE_LINE_BUDGET)
		return 0;
	klog(line);
	*out_bytes += p;
	return 1;
}

static void fx3_trace_counted_log(const char *m, long *out_bytes)
{
	int len = 0;
	while (m[len])
		len++;
	klog(m);
	*out_bytes += len;
}

static void fx3_trace_final(long lines, long bytes, long total_bytes)
{
	char line[192];
	int p = 0;

	p = addstr(line, p, sizeof(line), "FX3TRACE: lines=");
	p = phase2_addnum(line, p, sizeof(line), lines);
	p = addstr(line, p, sizeof(line), " bytes=");
	p = phase2_addnum(line, p, sizeof(line), bytes);
	p = addstr(line, p, sizeof(line), " total_bytes=");
	p = phase2_addnum(line, p, sizeof(line), total_bytes);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
}

static void fx3_trace_dump(void)
{
	char path[160];
	char chunk[2048];
	char tail[FX3_TRACE_TAIL_CAP];
	unsigned char linebuf[FX3_TRACE_LINE_KEEP];
	long fd = -1, n, i;
	long total_bytes = 0, out_bytes = 0;
	int tail_len = 0, ll = 0, line_long = 0, relevant = 0;
	int lines = 0, truncated = 0, stop = 0;

	if (fx3_trace_dump_done)
		return;
	fx3_trace_dump_done = 1;
	if (!fx3_trace_available) {
		fx3_trace_final(0, 0, 0);
		return;
	}

	fx3_trace_join(path, sizeof(path), fx3_trace_root, "tracing_on");
	fx3_write_text(path, "0");
	fx3_trace_join(path, sizeof(path), fx3_trace_root, "trace");
	fd = sc4(SYS_openat, AT_FDCWD, (long)path, O_RDONLY, 0);
	if (fd < 0) {
		fx3_trace_final(0, 0, 0);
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
				if (relevant) {
					if (fx3_trace_emit_line(linebuf, ll, line_long, &out_bytes))
						lines++;
					else
						truncated = 1;
				}
				tail_len = 0;
				ll = 0;
				line_long = 0;
				relevant = 0;
				if (truncated) {
					stop = 1;
					break;
				}
			} else {
				if (fx3_trace_feed_tail(tail, &tail_len, c))
					relevant = 1;
				if (ll < FX3_TRACE_LINE_KEEP)
					linebuf[ll++] = c;
				else
					line_long = 1;
			}
		}
		if (stop)
			break;
	}
	if (!stop && ll && relevant) {
		if (fx3_trace_emit_line(linebuf, ll, line_long, &out_bytes))
			lines++;
		else
			truncated = 1;
	}
	sc3(SYS_close, fd, 0, 0);
	if (truncated)
		fx3_trace_counted_log("FX3TRACE: truncated\n", &out_bytes);
	fx3_trace_final(lines, out_bytes, total_bytes);
}

static void phase2_icc_and_trace_dump(void)
{
	phase2_icc_dump_summary();
	fx3_trace_dump();
}

'''


def transform_init(src):
    must('apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src,
         'D1/D0 skip branch present in base')
    must('FX3ICC: dump rc=' in src and 'phase2_icc_dump_summary' in src,
         'R3 ICC helper missing')
    must('FX3TRACE:' not in src, 'R3 source unexpectedly already has FX3TRACE')
    must('configure_acm_gadget();' in src and 'ffs.adb' in src,
         'ADB/ACM base logic missing')

    serve_anchor = 'static void adb_serve(int seconds)\n{\n'
    must(src.count(serve_anchor) == 1, 'adb_serve anchor')
    src = src.replace(serve_anchor, TRACE_HELPERS + serve_anchor, 1)

    old_call = 'phase2_icc_dump_summary();'
    # Replace only the two call sites inside adb_serve, not the function definition.
    serve_start = src.index('static void adb_serve(int seconds)')
    serve_end = src.index('/* ---- gadget setup / cleanup', serve_start)
    serve = src[serve_start:serve_end]
    must(serve.count(old_call) == 2, 'adb_serve ICC call-site count')
    serve = serve.replace(old_call, 'phase2_icc_and_trace_dump();')
    src = src[:serve_start] + serve + src[serve_end:]

    udc_anchor = '\trc = adb_write_str(ADB_GADGET "/UDC", ADB_UDC_NAME "\\n");\n'
    must(src.count(udc_anchor) == 1, 'write_UDC anchor')
    src = src.replace(udc_anchor, '\tfx3_trace_start();\n' + udc_anchor, 1)

    must(src.count('gadget=functionfs-adb+icc-r3') == 1, 'R3 phase marker')
    src = src.replace('gadget=functionfs-adb+icc-r3', 'gadget=functionfs-adb+icc-r4', 1)

    for tok in [
        'FX3TRACE: unavailable', 'FX3TRACE: start rc=', 'FX3TRACE: truncated',
        'FX3TRACE: lines=', 'buffer_size_kb', 'tracing_on',
        'events/interconnect/icc_set_bw/enable',
        'events/interconnect/icc_set_bw_end/enable',
        'events/interconnect_qcom/bcm_voter_commit/enable',
        'events/rpmh/rpmh_send_msg/enable',
        'events/rpmh/rpmh_tx_done/enable',
        'fx3_trace_start();\n\trc = adb_write_str(ADB_GADGET "/UDC"',
        'phase2_icc_and_trace_dump();',
        'FX3ICC: dump rc=', 'FX3ICC: lines=', 'interconnect_summary',
        'FX3P2: udc_speed_after current=', 'phase2_icc_log_udc_speed_after();',
        'configure_acm_gadget();', 'loadrep("/modules/dwc3-msm.ko");',
        'gadget_pullup=real', 'fallback=configfs-acm'
    ]:
        must(tok in src, 'missing init token ' + tok)
    must('FX3P2: udc_speed current=' not in src, 'old immediate UDC marker survived')
    must('apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src,
         'D1/D0 skip branch introduced')
    must(src.index('loadrep("/modules/qnoc-kona.ko");') < src.index('loadrep("/modules/dwc3-msm.ko");'),
         'qnoc must precede dwc3')
    must(src.index('FX3S1: early_arm_smmu before_gcc=1') < src.index('loadrep("/modules/gcc-sm8250.ko");'),
         'early smmu order')
    must(src.index('phase2_icc_log_udc_speed_after();') < src.index('adb_serve(ADB_WINDOW_SECONDS);'),
         'UDC sample must precede ADB window')
    setup_start = src.index('static int adb_setup_gadget(void)')
    setup_end = src.index('static void phase2_icc_udc_sample', setup_start)
    setup = src[setup_start:setup_end]
    must(setup.index('\tfx3_trace_start();') < setup.index('adb_write_str(ADB_GADGET "/UDC"'),
         'trace start must be immediately before write_UDC')
    return src


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    LOG.mkdir(parents=True, exist_ok=True)
    (OUT / 'evidence').mkdir(parents=True, exist_ok=True)
    (TASK / 'tmp').mkdir(exist_ok=True)

    pins = [
        ('r3_image', R3 / 'phase2-icc-r3.img'),
        ('r3_cpio', R3 / 'initramfs-kcap.cpio'),
        ('r3_init_source', R3 / 'init_kexecfull.c'),
        ('kernel', R3 / 'kernel.Image'),
        ('dtb', R3 / 'dtb-v3e.dtb'),
        ('cmdline', R3 / 'cmdline.txt'),
    ]
    for k, p in pins:
        must(p.exists(), f'missing {p}')
        must(sha(p) == EXPECTED[k], f'{k} hash {sha(p)} != {EXPECTED[k]}')

    r3src = (R3 / 'init_kexecfull.c').read_text()
    src = transform_init(r3src)
    init_c = OUT / 'init_kexecfull.c'
    init = OUT / 'init_kexecfull'
    init_c.write_text(src)
    diff = ''.join(difflib.unified_diff(
        r3src.splitlines(True), src.splitlines(True),
        fromfile='r3/init_kexecfull.c', tofile='r4/init_kexecfull.c'))
    (OUT / 'init-diff-vs-r3.patch').write_text(diff)
    compile_init(init_c, init)

    rows = parse_newc((R3 / 'initramfs-kcap.cpio').read_bytes())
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
    (OUT / 'kernel.Image').write_bytes((R3 / 'kernel.Image').read_bytes())
    (OUT / 'dtb-v3e.dtb').write_bytes((R3 / 'dtb-v3e.dtb').read_bytes())
    (OUT / 'cmdline.txt').write_bytes((R3 / 'cmdline.txt').read_bytes())
    (OUT / 'modules.dep').write_bytes(next(r['data'] for r in rows if r['name'] == 'modules/modules.dep'))

    image = OUT / 'phase2-icc-r4.img'
    cmdline = (OUT / 'cmdline.txt').read_text().strip()
    r = subprocess.run([
        sys.executable, str(TASK / 'tools/pack_boot.py'), str(image),
        str(OUT / 'kernel.Image'), str(OUT / 'initramfs-kcap.cpio.gz'),
        str(OUT / 'dtb-v3e.dtb'), cmdline
    ], capture_output=True, text=True)
    (LOG / 'pack_boot.log').write_text(r.stdout + r.stderr)
    must(r.returncode == 0, 'pack_boot failed')

    prov = {
        'package': 'msm-dwc3-phase2-icc-r4',
        'device_operations_performed': False,
        'git_committed': False,
        'base': {
            'r3_image': EXPECTED['r3_image'],
            'r3_cpio': EXPECTED['r3_cpio'],
            'r3_init_source': EXPECTED['r3_init_source'],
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
            'add tracefs selection and mount fallback for /sys/kernel/tracing then /sys/kernel/debug/tracing',
            'enable icc_set_bw, icc_set_bw_end, bcm_voter_commit, rpmh_send_msg and rpmh_tx_done immediately before write_UDC',
            'dump filtered FX3TRACE lines once after first ADB CNXN plus two seconds, or before phase2-exit, after the R3 FX3ICC dump',
            'phase string icc-r3 -> icc-r4',
        ],
        'checks': {
            'only_init_entry_replaced_in_initramfs': True,
            'dtb_bytes_r3_exact': True,
            'kernel_bytes_r3_exact': True,
            'module_bytes_r3_exact': True,
            'adb_ffs_kept': 'ffs.adb' in src,
            'acm_fallback_kept': 'fallback=configfs-acm' in src,
            'd1d0_skip_absent': True,
            'early_arm_smmu_before_gcc': True,
            'real_pullup': 'gadget_pullup=real' in src,
        },
    }
    (OUT / 'build-provenance.json').write_text(json.dumps(prov, indent=2, sort_keys=True) + '\n')
    print(json.dumps(prov, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
