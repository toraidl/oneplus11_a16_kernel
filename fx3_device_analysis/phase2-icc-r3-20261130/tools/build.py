#!/usr/bin/env python3
"""Build phase2-icc-r3.img from the passed-on-device Phase2 ICC R2 image.

Host-only offline build.  The R2 initramfs is used as the byte pinned base;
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
R2 = A / 'phase2-icc-r2-20261130' / 'candidate'
CLANG = '/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang'

EXPECTED = {
    'r2_image': '356faeb7297b68c9a83a8bd354ec0822ff537038808aad5dd34d90e26996be62',
    'r2_cpio': 'c499aa32b5387424704d652359900346ea3af32ae97c91ac26feac6edeab4d96',
    'r2_init_source': '1c6e6253af448954337f28145130b0a6994a2bc140a86571129c5576bbf602ea',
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


ICC_HELPERS = r'''
#define ICC_DUMP_CAP 65536
#define ICC_LINE_CAP 4096
#define ICC_SUMMARY_PATH "/sys/kernel/debug/interconnect/interconnect_summary"
static unsigned char icc_dump_buf[ICC_DUMP_CAP];
static int icc_dump_done;

static int phase2_addnum(char *out, int p, int cap, long v)
{
	char nb[24];
	num2str(v, nb);
	return addstr(out, p, cap, nb);
}

static void phase2_copy_cstr(char *dst, int cap, const char *src)
{
	int i = 0;
	if (cap <= 0)
		return;
	while (src[i] && i < cap - 1) {
		dst[i] = src[i];
		i++;
	}
	dst[i] = 0;
}

static void phase2_lower_cstr(char *s)
{
	int i;
	for (i = 0; s[i]; i++)
		if (s[i] >= 'A' && s[i] <= 'Z')
			s[i] = s[i] - 'A' + 'a';
}

static void icc_dump_error(long rc)
{
	char line[128];
	int p = 0;
	p = addstr(line, p, sizeof(line), "FX3ICC: dump rc=");
	p = phase2_addnum(line, p, sizeof(line), rc);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
}

static int icc_lower_char(int c)
{
	if (c >= 'A' && c <= 'Z')
		return c - 'A' + 'a';
	return c;
}

static int icc_has_token_ci(const unsigned char *s, int n, const char *tok)
{
	int i, j;
	for (i = 0; i < n; i++) {
		for (j = 0; tok[j] && i + j < n; j++)
			if (icc_lower_char(s[i + j]) != icc_lower_char(tok[j]))
				break;
		if (!tok[j])
			return 1;
	}
	return 0;
}

static int icc_line_relevant(const unsigned char *s, int n)
{
	static const char *const tokens[] = { "usb", "dwc3", "smmu", "mem", "ebi", "ipa" };
	int i;
	for (i = 0; i < (int)(sizeof(tokens) / sizeof(tokens[0])); i++)
		if (icc_has_token_ci(s, n, tokens[i]))
			return 1;
	return 0;
}

static void icc_emit_line(const unsigned char *s, int n, int *lines)
{
	char line[1100];
	int p = 0, i, trunc = 0;
	p = addstr(line, p, sizeof(line), "FX3ICC: ");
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
	if (trunc)
		p = addstr(line, p, sizeof(line), "...");
	line[p++] = '\n';
	line[p] = 0;
	klog(line);
	(*lines)++;
}

static int icc_emit_buffer(long len, int filtered)
{
	long start = 0, i;
	int lines = 0;
	for (i = 0; i < len; i++) {
		if (icc_dump_buf[i] == '\n') {
			int n = (int)(i - start);
			if (!filtered || icc_line_relevant(icc_dump_buf + start, n))
				icc_emit_line(icc_dump_buf + start, n, &lines);
			start = i + 1;
		}
	}
	if (start < len) {
		int n = (int)(len - start);
		if (!filtered || icc_line_relevant(icc_dump_buf + start, n))
			icc_emit_line(icc_dump_buf + start, n, &lines);
	}
	return lines;
}

static long icc_read_summary(long *total, long *stored, int *total_lines)
{
	char chunk[2048];
	long fd, n, i;
	int last_nl = 1;

	fd = sc4(SYS_openat, AT_FDCWD, (long)ICC_SUMMARY_PATH, O_RDONLY, 0);
	if (fd < 0)
		return fd;
	*total = 0;
	*stored = 0;
	*total_lines = 0;
	for (;;) {
		n = sc3(SYS_read, fd, (long)chunk, sizeof(chunk));
		if (n < 0) {
			sc3(SYS_close, fd, 0, 0);
			return n;
		}
		if (n == 0)
			break;
		for (i = 0; i < n; i++) {
			unsigned char c = (unsigned char)chunk[i];
			if (c == '\n') {
				(*total_lines)++;
				last_nl = 1;
			} else {
				last_nl = 0;
			}
			if (*stored < ICC_DUMP_CAP)
				icc_dump_buf[(*stored)++] = c;
		}
		*total += n;
	}
	sc3(SYS_close, fd, 0, 0);
	if (*total > 0 && !last_nl)
		(*total_lines)++;
	return 0;
}

static long icc_emit_filtered_stream(int *lines)
{
	char chunk[2048];
	unsigned char linebuf[ICC_LINE_CAP];
	long fd, n, i;
	int ll = 0;

	fd = sc4(SYS_openat, AT_FDCWD, (long)ICC_SUMMARY_PATH, O_RDONLY, 0);
	if (fd < 0)
		return fd;
	for (;;) {
		n = sc3(SYS_read, fd, (long)chunk, sizeof(chunk));
		if (n < 0) {
			sc3(SYS_close, fd, 0, 0);
			return n;
		}
		if (n == 0)
			break;
		for (i = 0; i < n; i++) {
			unsigned char c = (unsigned char)chunk[i];
			if (c == '\n') {
				if (icc_line_relevant(linebuf, ll))
					icc_emit_line(linebuf, ll, lines);
				ll = 0;
			} else if (ll < ICC_LINE_CAP) {
				linebuf[ll++] = c;
			}
		}
	}
	sc3(SYS_close, fd, 0, 0);
	if (ll && icc_line_relevant(linebuf, ll))
		icc_emit_line(linebuf, ll, lines);
	return 0;
}

static void phase2_icc_dump_summary(void)
{
	long total = 0, stored = 0, rc;
	int total_lines = 0, emitted = 0, filtered;
	char line[192];
	int p;

	if (icc_dump_done)
		return;
	icc_dump_done = 1;
	if (!exists(ICC_SUMMARY_PATH))
		sc5(SYS_mount, (long)"debugfs", (long)"/sys/kernel/debug", (long)"debugfs", 0, 0);
	rc = icc_read_summary(&total, &stored, &total_lines);
	if (rc < 0) {
		icc_dump_error(rc);
		return;
	}
	filtered = total > ICC_DUMP_CAP;
	p = addstr(line, 0, sizeof(line), "FX3ICC: dump mode=");
	p = addstr(line, p, sizeof(line), filtered ? "filtered" : "full");
	p = addstr(line, p, sizeof(line), " bytes=");
	p = phase2_addnum(line, p, sizeof(line), total);
	p = addstr(line, p, sizeof(line), " total_lines=");
	p = phase2_addnum(line, p, sizeof(line), total_lines);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
	if (!filtered) {
		emitted = icc_emit_buffer(stored, 0);
	} else {
		rc = icc_emit_filtered_stream(&emitted);
		if (rc < 0)
			icc_dump_error(rc);
	}
	p = addstr(line, 0, sizeof(line), "FX3ICC: lines=");
	p = phase2_addnum(line, p, sizeof(line), emitted);
	p = addstr(line, p, sizeof(line), " total_lines=");
	p = phase2_addnum(line, p, sizeof(line), total_lines);
	p = addstr(line, p, sizeof(line), " bytes=");
	p = phase2_addnum(line, p, sizeof(line), total);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
}

'''

UDC_HELPER = r'''static void phase2_icc_udc_sample(char *speed, int spcap, char *maximum, int mxcap, char *state, int stcap)
{
	int rr;
	rr = read_text_value("/sys/class/udc/a600000.dwc3/current_speed", speed, spcap);
	if (rr != 1 || !speed[0])
		phase2_copy_cstr(speed, spcap, "unknown");
	rr = read_text_value("/sys/class/udc/a600000.dwc3/maximum_speed", maximum, mxcap);
	if (rr != 1 || !maximum[0])
		phase2_copy_cstr(maximum, mxcap, "unknown");
	rr = read_text_value("/sys/class/udc/a600000.dwc3/state", state, stcap);
	if (rr != 1 || !state[0])
		phase2_copy_cstr(state, stcap, "unknown");
	phase2_lower_cstr(speed);
	phase2_lower_cstr(maximum);
	phase2_lower_cstr(state);
}

static void phase2_icc_log_udc_speed_after(void)
{
	char speed[64], maximum[64], state[64];
	char sl[256];
	int poll, sp = 0;
	int detached, attached = 0;

	for (poll = 0; poll < 40; poll++) {
		phase2_icc_udc_sample(speed, sizeof(speed), maximum, sizeof(maximum), state, sizeof(state));
		detached = str_eq(state, "not attached") || str_eq(state, "not-attached") || str_eq(state, "unknown");
		attached = !detached;
		if (attached && (str_eq(state, "configured") || !str_eq(speed, "unknown")))
			break;
		adb_sleep_ms(250);
	}
	phase2_icc_udc_sample(speed, sizeof(speed), maximum, sizeof(maximum), state, sizeof(state));
	detached = str_eq(state, "not attached") || str_eq(state, "not-attached") || str_eq(state, "unknown");
	attached = !detached;
	if (!attached)
		phase2_copy_cstr(speed, sizeof(speed), "unknown");
	sl[0] = 0;
	sp = addstr(sl, sp, sizeof(sl), "FX3P2: udc_speed_after current=");
	sp = addstr(sl, sp, sizeof(sl), speed);
	sp = addstr(sl, sp, sizeof(sl), " maximum=");
	sp = addstr(sl, sp, sizeof(sl), maximum);
	sp = addstr(sl, sp, sizeof(sl), " state=");
	sp = addstr(sl, sp, sizeof(sl), state);
	sp = addstr(sl, sp, sizeof(sl), "\n");
	klog(sl);
}
'''

OLD_UDC_HELPER = r'''static void phase2_icc_log_udc_speed(void)
{
	char sl[224];int sp=0;sl[0]=0;
	sp=addstr(sl,sp,sizeof(sl),"FX3P2: udc_speed current=");
	sp=addfile(sl,sp,sizeof(sl),"","/sys/class/udc/a600000.dwc3/current_speed",0);
	sp=addstr(sl,sp,sizeof(sl)," maximum=");
	sp=addfile(sl,sp,sizeof(sl),"","/sys/class/udc/a600000.dwc3/maximum_speed",0);
	sp=addstr(sl,sp,sizeof(sl)," state=");
	sp=addfile(sl,sp,sizeof(sl),"","/sys/class/udc/a600000.dwc3/state",0);
	sp=addstr(sl,sp,sizeof(sl),"\n");klog(sl);
}
'''


def transform_init(src):
    must('apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src,
         'D1/D0 skip branch present in base')
    must('FX3P2: udc_speed current=' in src, 'R2 immediate UDC marker missing')
    must(src.count(OLD_UDC_HELPER) == 1, 'R2 UDC helper anchor')
    must('configure_acm_gadget();' in src and 'ffs.adb' in src,
         'ADB/ACM base logic missing')

    serve_anchor = 'static void adb_serve(int seconds)\n{\n'
    must(src.count(serve_anchor) == 1, 'adb_serve anchor')
    src = src.replace(serve_anchor, ICC_HELPERS + serve_anchor, 1)

    old_decl = '\tlong deadline;\n\tint guard = seconds * 10 + 600;\n'
    new_decl = '\tlong deadline;\n\tlong cnxn_ms = -1;\n\tint guard = seconds * 10 + 600;\n'
    must(src.count(old_decl) == 1, 'adb_serve declaration anchor')
    src = src.replace(old_decl, new_decl, 1)

    old_pump = '\t\tadb_pump_rx();\n\t\tif (adb_ctx.want_exit) {\n\t\t\tklog("FX3ADB: window exit=requested\\n");\n\t\t\tbreak;\n\t\t}\n'
    new_pump = '''\t\tadb_pump_rx();
\t\tif (adb_ctx.saw_cnxn && cnxn_ms < 0)
\t\t\tcnxn_ms = adb_now_ms();
\t\tif (adb_ctx.saw_cnxn && cnxn_ms >= 0 && adb_now_ms() - cnxn_ms >= 2000)
\t\t\tphase2_icc_dump_summary();
\t\tif (adb_ctx.want_exit) {
\t\t\tif (adb_ctx.saw_cnxn)
\t\t\t\tphase2_icc_dump_summary();
\t\t\tklog("FX3ADB: window exit=requested\\n");
\t\t\tbreak;
\t\t}
'''
    must(src.count(old_pump) == 1, 'adb_serve pump anchor')
    src = src.replace(old_pump, new_pump, 1)

    src = src.replace(OLD_UDC_HELPER, UDC_HELPER, 1)
    old_call = '\t\tphase2_icc_log_udc_speed();\n\t\tadb_serve(ADB_WINDOW_SECONDS);\n'
    new_call = '\t\tphase2_icc_log_udc_speed_after();\n\t\tadb_serve(ADB_WINDOW_SECONDS);\n'
    must(src.count(old_call) == 1, 'UDC speed call anchor')
    src = src.replace(old_call, new_call, 1)
    must(src.count('gadget=functionfs-adb+icc-r2') == 1, 'R2 phase marker')
    src = src.replace('gadget=functionfs-adb+icc-r2', 'gadget=functionfs-adb+icc-r3', 1)

    for tok in [
        'FX3ICC: dump rc=', 'FX3ICC: lines=', 'interconnect_summary',
        'cnxn_ms >= 0 && adb_now_ms() - cnxn_ms >= 2000',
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
    return src


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    LOG.mkdir(parents=True, exist_ok=True)
    (OUT / 'evidence').mkdir(parents=True, exist_ok=True)
    (TASK / 'tmp').mkdir(exist_ok=True)

    pins = [
        ('r2_image', R2 / 'phase2-icc-r2.img'),
        ('r2_cpio', R2 / 'initramfs-kcap.cpio'),
        ('r2_init_source', R2 / 'init_kexecfull.c'),
        ('kernel', R2 / 'kernel.Image'),
        ('dtb', R2 / 'dtb-v3e.dtb'),
        ('cmdline', R2 / 'cmdline.txt'),
    ]
    for k, p in pins:
        must(p.exists(), f'missing {p}')
        must(sha(p) == EXPECTED[k], f'{k} hash {sha(p)} != {EXPECTED[k]}')

    r2src = (R2 / 'init_kexecfull.c').read_text()
    src = transform_init(r2src)
    init_c = OUT / 'init_kexecfull.c'
    init = OUT / 'init_kexecfull'
    init_c.write_text(src)
    diff = ''.join(difflib.unified_diff(
        r2src.splitlines(True), src.splitlines(True),
        fromfile='r2/init_kexecfull.c', tofile='r3/init_kexecfull.c'))
    (OUT / 'init-diff-vs-r2.patch').write_text(diff)
    compile_init(init_c, init)

    rows = parse_newc((R2 / 'initramfs-kcap.cpio').read_bytes())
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
    (OUT / 'kernel.Image').write_bytes((R2 / 'kernel.Image').read_bytes())
    (OUT / 'dtb-v3e.dtb').write_bytes((R2 / 'dtb-v3e.dtb').read_bytes())
    (OUT / 'cmdline.txt').write_bytes((R2 / 'cmdline.txt').read_bytes())
    (OUT / 'modules.dep').write_bytes(next(r['data'] for r in rows if r['name'] == 'modules/modules.dep'))

    image = OUT / 'phase2-icc-r3.img'
    cmdline = (OUT / 'cmdline.txt').read_text().strip()
    r = subprocess.run([
        sys.executable, str(TASK / 'tools/pack_boot.py'), str(image),
        str(OUT / 'kernel.Image'), str(OUT / 'initramfs-kcap.cpio.gz'),
        str(OUT / 'dtb-v3e.dtb'), cmdline
    ], capture_output=True, text=True)
    (LOG / 'pack_boot.log').write_text(r.stdout + r.stderr)
    must(r.returncode == 0, 'pack_boot failed')

    prov = {
        'package': 'msm-dwc3-phase2-icc-r3',
        'device_operations_performed': False,
        'git_committed': False,
        'base': {
            'r2_image': EXPECTED['r2_image'],
            'r2_cpio': EXPECTED['r2_cpio'],
            'r2_init_source': EXPECTED['r2_init_source'],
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
            'add FX3ICC interconnect_summary dump helper, full up to 64KiB then filtered',
            'dump once in adb_serve two seconds after first CNXN, or immediately before phase2-exit',
            'replace immediate UDC speed sample with bounded ten-second post-BOUND poll and udc_speed_after marker',
            'phase string icc-r2 -> icc-r3',
        ],
        'checks': {
            'only_init_entry_replaced_in_initramfs': True,
            'dtb_bytes_r2_exact': True,
            'kernel_bytes_r2_exact': True,
            'module_bytes_r2_exact': True,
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
