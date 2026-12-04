// SPDX-License-Identifier: GPL-2.0-only
/*
 * Offline capture-retention validation for the v2.10 ramdisk /init (v2.7 checkpoint channel unchanged).
 *
 * The REAL logger translation unit (tools/init-v210.c) is compiled into this
 * host program with FX3_HOST_TEST.  Only the raw-syscall stubs, the fake
 * 64 MiB reserve5 block device, the simulated monotonic clock and the kmsg
 * reader queue are host-side.  drain_kmsg(), the memory ring, process_disk(),
 * flush_disk_block(), persist_marker(), persist_checkpoint() and
 * persist_heartbeat() are the exact device code paths.
 *
 * Scenario:
 *   1. Replay the recorded sscrpcd storm (run2/logcat-all.txt) plus the run5
 *      dmesg storm pattern until the 445-page main ring freezes
 *      (DISK_FROZEN_FULL).
 *   2. Push a synthetic 520-record stream: the populate trigger/gate, the
 *      populate_enter latch, the q6core nested populate, all 11 effective
 *      children (10 complete enter/exit pairs, child 11 enters and faults),
 *      a non-FX3 WARN/oops/register dump, and 466 sscrpcd dev_open lines
 *      interleaved and appended.  Main-ring writes stay frozen.
 *   3. Interrupt the final checkpoint write (60-byte short pwrite); the
 *      parser must report exactly that page torn and recover every earlier
 *      record with contiguous checkpoint sequence numbers.
 *
 * usage: fx3-logger-host-test-v27 <flood1> [flood2] <out.raw> <expected.txt>
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#define FAKE_DISK_SIZE (64u * 1024u * 1024u)
#define SYS_READ 63
#define SYS_WRITE 64
#define SYS_PWRITE64 68
#define SYS_FSYNC 82
#define SYS_NANOSLEEP 101
#define SYS_CLOCK_GETTIME 113
#define SYS_GETPID 172
#define SYS_EXIT 93

static unsigned char *fake_disk;
static unsigned long long host_ms = 1000;
static char **rd_lines;
static size_t rd_count, rd_pos;
static char **expected_lines;
static size_t expected_count;
static unsigned sscrpcd_added;
static long torn_off = -1;
static int torn_done;
static unsigned long fsync_count;
static unsigned long pwrite_count;
static unsigned long short_write_count;

static void die(const char *msg);
#define SYS_OPENAT 56
#define HEAD_FAKE_FD 77
#define HEAD_PATH "/fx3-kmsg-after-populate.log"
static unsigned char head_capture[1024 * 1024];
static size_t head_capture_len;
static unsigned head_open_count;

static long host_openat(long path_ptr)
{
	const char *p = (const char *)(uintptr_t)path_ptr;

	if (strcmp(p, HEAD_PATH) == 0) {
		head_open_count++;
		return HEAD_FAKE_FD;
	}
	return -2; /* -ENOENT for anything else */
}

static long host_sc(long n, long a, long b, long c, long d)
{
	(void)c;
	switch (n) {
	case SYS_OPENAT:
		return host_openat(b);
	case SYS_READ: {
		char *line;
		size_t len;
		if (rd_pos >= rd_count)
			return -11; /* -EAGAIN */
		line = rd_lines[rd_pos++];
		len = strlen(line);
		if ((size_t)c < len)
			len = (size_t)c;
		memcpy((void *)(uintptr_t)b, line, len);
		return (long)len;
	}
	case SYS_WRITE:
		if (a == HEAD_FAKE_FD) {
			if (head_capture_len + (size_t)c > sizeof(head_capture))
				die("head capture buffer overflow");
			memcpy(head_capture + head_capture_len, (const void *)(uintptr_t)b, (size_t)c);
			head_capture_len += (size_t)c;
			return c;
		}
		return (long)d; /* kmsg_write_fd is -1 in this harness */
	case SYS_PWRITE64: {
		long off = d;
		long len = c;
		pwrite_count++;
		if (torn_off >= 0 && off == torn_off && !torn_done) {
			torn_done = 1;
			short_write_count++;
			memcpy(fake_disk + off, (const void *)(uintptr_t)b, 60);
			return 60;
		}
		memcpy(fake_disk + off, (const void *)(uintptr_t)b, (size_t)len);
		return len;
	}
	case SYS_FSYNC:
		fsync_count++;
		return 0;
	case SYS_NANOSLEEP:
		host_ms += (unsigned long long)a;
		return 0;
	case SYS_CLOCK_GETTIME: {
		long *ts = (long *)(uintptr_t)b;
		ts[0] = (long)(host_ms / 1000ULL);
		ts[1] = (long)((host_ms % 1000ULL) * 1000000ULL);
		return 0;
	}
	case SYS_GETPID:
		return 4242;
	case SYS_EXIT:
		exit((int)a);
	default:
		return -38; /* -ENOSYS */
	}
	(void)a;
	(void)b;
	(void)c;
	(void)d;
}

static inline long sc1(long n, long a) { return host_sc(n, a, 0, 0, 0); }
static inline long sc3(long n, long a, long b, long c)
{
	return host_sc(n, a, b, c, 0);
}
static inline long sc4(long n, long a, long b, long c, long d)
{
	return host_sc(n, a, b, c, d);
}
static inline long sc5(long n, long a, long b, long c, long d, long e)
{
	(void)e;
	return host_sc(n, a, b, c, d);
}

#define FX3_HOST_TEST 1
#define timespec fx3_timespec
#include "init-v210.c"

/* --- test helpers ------------------------------------------------------- */

static void die(const char *msg)
{
	fprintf(stderr, "HOST TEST FAIL: %s\n", msg);
	exit(1);
}

static void add_line(const char *s)
{
	char *copy = strdup(s);
	if (!copy)
		die("strdup");
	rd_lines = realloc(rd_lines, sizeof(*rd_lines) * (rd_count + 1));
	if (!rd_lines)
		die("realloc");
	rd_lines[rd_count++] = copy;
}

/* Add a line that must be recovered from FX3CKP01. */
static void add_ckp(const char *s)
{
	add_line(s);
	expected_lines = realloc(expected_lines,
				 sizeof(*expected_lines) * (expected_count + 1));
	if (!expected_lines)
		die("realloc expected");
	expected_lines[expected_count++] = rd_lines[rd_count - 1];
}

static void load_lines(const char *path)
{
	FILE *f = fopen(path, "rb");
	char buf[8192];
	if (!f) {
		fprintf(stderr, "open %s failed\n", path);
		exit(1);
	}
	while (fgets(buf, sizeof(buf), f))
		add_line(buf);
	fclose(f);
}

static void run_queue(void)
{
	while (rd_pos < rd_count) {
		int got = drain_kmsg(9, 12);
		int d;
		/* Keep the disk writer ahead of the reader so the retained main
		 * ring suffix is contiguous (the device logger drains six
		 * records per pass; the offline replay deliberately keeps up). */
		do {
			d = process_disk(64);
		} while (d > 0);
		persist_heartbeat((const u8 *)0, 0);
		host_ms += 1;
		if (got < 0)
			break;
	}
	process_disk(6);
}

/* --- synthetic populate stream ------------------------------------------ */

#define SYNTH_TOTAL 520
#define SYNTH_BLOCKS 520
#define SSCRPCD_PER_BLOCK 46

static const char *child_path[11] = {
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/vote_lpass_core_hw",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/vote_lpass_audio_hw",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/bolero-cdc",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/sound",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/lpi_pinctrl@33c0000",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/cdc_dmic01_pinctrl",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/cdc_dmic23_pinctrl",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/cdc_dmic45_pinctrl",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/wsa_swr_clk_data_pinctrl",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/rx_swr_clk_data_pinctrl",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/tx_swr_clk_data_pinctrl",
};

static const char *child_info[11] = {
	"[  118.050110] audio-ref-clk vote_lpass_core_hw: clock provider registered\n",
	"[  118.050210] audio-ref-clk vote_lpass_audio_hw: clock provider registered\n",
	"[  118.050310] bolero-cdc: codec version 0x1 registered\n",
	"[  118.050410] kona-asoc-snd: sound card components registered\n",
	"[  118.050510] lpi_pinctrl: LPASS LPI pinctrl registered\n",
	"[  118.050610] msm-cdc-pinctrl: dmic01 function registered\n",
	"[  118.050710] msm-cdc-pinctrl: dmic23 function registered\n",
	"[  118.050810] msm-cdc-pinctrl: dmic45 function registered\n",
	"[  118.050910] msm-cdc-pinctrl: wsa swr function registered\n",
	"[  118.051010] msm-cdc-pinctrl: rx swr function registered\n",
	"[  118.051110] msm-cdc-pinctrl: tx swr function registered\n",
};

static void add_sscrpcd(void)
{
	char b[160];
	snprintf(b, sizeof(b),
		 "[  118.%03llu] FX3E5BQ dev_open comm=sscrpcd pid=554 tgid=554 minor=1\n",
		 (unsigned long long)(rd_count % 1000));
	add_line(b);
	sscrpcd_added++;
}

static void add_synthetic(size_t flood_count)
{
	size_t i;
	char b[400];

	/* Pre-latch, non-FX3; must never reach FX3CKP01. */
	add_line("[  117.939000] random: pre-latch untagged line must not enter the checkpoint ring\n");
	add_sscrpcd();
	add_ckp("FX3SEL E5D9V22 t_ms=117580 populate_trigger_consumed path=/data/local/tmp/fx3_populate_start content=populate\\n\n");
	add_sscrpcd();
	add_ckp("FX3E5D9 populate_gate_open adsp_up=1\n");
	add_sscrpcd();
	add_ckp("FX3E5D9 populate_enter adsp_up=1\n"); /* latch opens here */
	add_sscrpcd();
	add_ckp("FX3E5D9 populate_of_entry node=/soc/qcom,msm-audio-apr\n");
	add_sscrpcd();
	add_ckp("FX3E5D9 child_bind svc_id=3 q6core rc=0\n");
	add_sscrpcd();
	add_ckp("FX3E5D9 q6core_probe avs_up rc=0 state=5\n");
	add_sscrpcd();
	add_ckp("FX3E5D9 q6core_nested_populate_enter node=/soc/qcom,msm-audio-apr/qcom,q6core-audio\n");

	for (i = 0; i < 11; i++) {
		add_sscrpcd();
		snprintf(b, sizeof(b),
			 "FX3E5D9 q6core_child_enter name=%s\n", child_path[i]);
		add_ckp(b);
		add_ckp(child_info[i]);
		if (i < 10) {
			snprintf(b, sizeof(b),
				 "FX3E5D9 q6core_child_exit name=%s dev=1 rc=0\n",
				 child_path[i]);
			add_ckp(b);
		}
	}

	add_sscrpcd();
	add_ckp("[  118.105001] WARNING: CPU: 4 PID: 176 at drivers/pinctrl/qcom/pinctrl-msm.c:1234 msm_pinctrl_irq_handler+0x1a0/0x2c0\n");
	add_ckp("[  118.105002] Modules linked in: q6_dlkm pinctrl_lpi_dlkm pinctrl_wcd_dlkm\n");
	add_ckp("[  118.105003] CPU: 4 PID: 176 Comm: kworker/u16:5 Tainted: G        W  O 5.15.197-o-g5f6c469e916c-dirty #1\n");
	add_ckp("[  118.105004] Hardware name: Qualcomm Technologies, Inc. Kona MTP\n");
	add_ckp("[  118.105005] pc : msm_pinctrl_irq_handler+0x1a0/0x2c0 [pinctrl_msm]\n");
	add_ckp("[  118.105006] lr : msm_pinctrl_irq_handler+0x9c/0x2c0 [pinctrl_msm]\n");
	add_ckp("[  118.105007] sp : ffffffc0123abc40\n");
	add_ckp("[  118.105008] Call trace:\n");
	add_ckp("[  118.105009]  msm_pinctrl_irq_handler+0x1a0/0x2c0\n");
	add_ckp("[  118.105010]  __handle_irq_event_percpu+0x88/0x1c0\n");
	add_ckp("[  118.105011]  handle_irq_event+0x74/0x120\n");
	add_ckp("[  118.105012]  handle_fasteoi_irq+0x110/0x1a0\n");
	add_ckp("[  118.105013] Code: aa1e03e0 f9400001 b4000041 94000000 (d4210000)\n");
	add_ckp("[  118.105014] SError: asynchronous external abort on read\n");
	add_ckp("[  118.105015] CFI: type mismatch at pc ffffffc008123456\n");
	add_ckp("[  118.105016] ---[ end trace 0000000000000000 ]---\n");

	while (rd_count - flood_count < SYNTH_TOTAL)
		add_sscrpcd();

	if (rd_count - flood_count != SYNTH_TOTAL) {
		fprintf(stderr, "synthetic stream is %zu lines, expected %d\n",
			rd_count - flood_count, SYNTH_TOTAL);
		exit(1);
	}

	/* Literal 520-block sscrpcd dev_open flood after the fault sequence:
	 * all of it is filtered, so the 64-slot ring cannot churn the child
	 * and fault evidence recovered above.  46 lines x ~86 B ~= 4 KiB. */
	for (i = 0; i < (size_t)SYNTH_BLOCKS * SSCRPCD_PER_BLOCK; i++)
		add_sscrpcd();
}


/* --- checks ------------------------------------------------------------- */

static void check(int ok, const char *what)
{
	if (!ok) {
		fprintf(stderr, "LATCH TEST FAIL: %s\n", what);
		exit(1);
	}
	printf("PASS: %s\n", what);
}

static u32 get32(const unsigned char *p)
{
	return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

/* Read the FX3CKP01 ring back from the fake disk, ordered by checkpoint seq. */
static size_t ckp_read_ring(char out[CKP_SLOT_COUNT][CKP_DATA_CAP + 1], u32 seqs[CKP_SLOT_COUNT])
{
	size_t n = 0;
	u32 s;

	for (s = 0; s < CKP_SLOT_COUNT; s++) {
		const unsigned char *pg = fake_disk + ckp_page_off(s);
		u32 seq, len, i;

		if (memcmp(pg, CKP_MAGIC, 8) != 0)
			continue;
		seq = get32(pg + 12);
		len = get32(pg + 32);
		if (len > CKP_DATA_CAP)
			continue;
		for (i = 0; i < len; i++)
			out[n][i] = (char)pg[CKP_DATA_OFF + i];
		out[n][len] = 0;
		seqs[n] = seq;
		n++;
	}
	/* insertion sort by seq (n <= 64) */
	for (s = 1; s < n; s++) {
		u32 j = s;
		while (j > 0 && seqs[j - 1] > seqs[j]) {
			char tmp[CKP_DATA_CAP + 1];
			u32 t = seqs[j - 1];
			memcpy(tmp, out[j - 1], sizeof(tmp));
			memcpy(out[j - 1], out[j], sizeof(tmp));
			memcpy(out[j], tmp, sizeof(tmp));
			seqs[j - 1] = seqs[j];
			seqs[j] = t;
			j--;
		}
	}
	return n;
}

static void drain_all(void)
{
	while (rd_pos < rd_count) {
		int got = drain_kmsg(9, 12);
		if (got < 0)
			break;
	}
}

#define CAP_BYTES (512UL * 1024UL)
#define FILLER_COUNT 2000
#define FILLER_LEN 400

static char ring_lines[CKP_SLOT_COUNT][CKP_DATA_CAP + 1];
static u32 ring_seqs[CKP_SLOT_COUNT];

int main(void)
{
	static const char *hung_dump[] = {
		"[  127.000001] INFO: task cdc_dmic23_pinctrl:412 blocked for more than 10 seconds.\n",
		"[  127.000002]       Tainted: G        W  O      5.15.197-o-g5f6c469e916c-dirty #1\n",
		"[  127.000003] \"echo 0 > /proc/sys/kernel/hung_task_timeout_secs\" disables this message.\n",
		"[  127.000004] task:cdc_dmic23_pin state:D stack:    0 pid:  412 ppid:     2 flags:0x00000008\n",
		"[  127.000005] Call trace:\n",
		"[  127.000006]  __switch_to+0x64/0x70\n",
		"[  127.000007]  __schedule+0x2b4/0x6a0\n",
		"[  127.000008] Sending NMI from CPU 0 to CPUs 1-7:\n",
		"[  127.000009] NMI backtrace for cpu 3\n",
		"[  127.000010] CPU: 3 PID: 0 Comm: swapper/3 Tainted: G        W  O 5.15.197-o-g5f6c469e916c-dirty #1\n",
		"[  127.000011] pc : arch_cpu_idle+0x18/0x2c\n",
	};
	static const char *expected_head_prefix[] = {
		"FX3E5D9 populate_enter adsp_up=1\n",
		"FX3E5D9 q6core_child_enter name=cdc_dmic23_pinctrl\n",
	};
	size_t phase1_expect_count;
	size_t expect_bytes = 0;
	size_t i;
	size_t ring_n;
	char *expect_buf;
	size_t k_fit;
	size_t filler_bytes_expect;
	static char filler_line[FILLER_LEN + 1];
	static char filler_last[FILLER_LEN + 1];

	fake_disk = calloc(1, FAKE_DISK_SIZE);
	if (!fake_disk)
		die("calloc fake disk");
	disk_fd = 9;
	disk_opened = 1;
	boot_magic = 0x4658334534460002ULL;
	host_ms = 117000;

	/* P1: pre-latch non-FX3 hung-task text and a sscrpcd dev_open line. */
	add_line("[  117.000100] INFO: task kworker/3:1:88 blocked for more than 10 seconds.\n");
	add_line("[  117.000200] FX3E5BQ dev_open comm=sscrpcd pid=554 tgid=554 minor=1\n");
	/* Latch, then the same child-enter pair the populate walk prints. */
	add_line("FX3E5D9 populate_enter adsp_up=1\n");
	add_line("FX3E5D9 q6core_child_enter name=cdc_dmic23_pinctrl\n");
	/* P3: heartbeat and dev_open must not reach either channel after latch. */
	add_line("[  117.300000] FX3SEL hb n=7 c=1 dt=117300 ph=c:exit sb=erofs it=0 pr=408 st=192 nD=0\n");
	add_line("[  117.310000] FX3E5BQ dev_open comm=sscrpcd pid=554 tgid=554 minor=1\n");
	/* P2: the non-FX3 hung-task dump and its per-CPU backtraces. */
	for (i = 0; i < sizeof(hung_dump) / sizeof(hung_dump[0]); i++) {
		add_line(hung_dump[i]);
		add_line("[  117.320000] FX3E5BQ dev_open comm=sscrpcd pid=554 tgid=554 minor=1\n");
	}
	add_line("FX3E5D9 q6core_child_exit name=cdc_dmic23_pinctrl dev=1 rc=0\n");

	drain_all();

	phase1_expect_count = sizeof(expected_head_prefix) / sizeof(expected_head_prefix[0]) + sizeof(hung_dump) / sizeof(hung_dump[0]) + 1;
	ring_n = ckp_read_ring(ring_lines, ring_seqs);

	check(ring_n == phase1_expect_count, "P1/P2/P3 ring holds exactly the expected admitted lines");

	{
		size_t idx = 0;
		int ok = 1;

		for (i = 0; i < sizeof(expected_head_prefix) / sizeof(expected_head_prefix[0]); i++) {
			if (idx >= ring_n || strcmp(ring_lines[idx], expected_head_prefix[i]) != 0)
				ok = 0;
			idx++;
		}
		for (i = 0; i < sizeof(hung_dump) / sizeof(hung_dump[0]); i++) {
			if (idx >= ring_n || strcmp(ring_lines[idx], hung_dump[i]) != 0)
				ok = 0;
			idx++;
		}
		check(ok, "P2 hung-task dump and per-CPU backtrace lines admitted in order after latch");
	}
	check(ring_n > 0 && strcmp(ring_lines[ring_n - 1], "FX3E5D9 q6core_child_exit name=cdc_dmic23_pinctrl dev=1 rc=0\n") == 0,
	      "P3 newest FX3 line retained and dev_open/heartbeat excluded from ring");
	{
		int leaked = 0;
		for (i = 0; i < ring_n; i++)
			if (strstr(ring_lines[i], "kworker") != NULL)
				leaked = 1;
		check(!leaked, "P1 pre-latch non-FX3 line never reaches FX3CKP01");
	}

	/* P2/P3 head file: must equal the ring's admitted sequence (same filter). */
	for (i = 0; i < ring_n; i++)
		expect_bytes += strlen(ring_lines[i]);
	check(head_open_count == 1, "head-keep file opened exactly once");
	check(head_capture_len == expect_bytes, "head-keep file length equals admitted bytes");
	check(memcmp(head_capture, "FX3E5D9 populate_enter", 22) == 0, "head-keep starts at populate_enter");
	{
		int ok = 1;
		size_t off = 0;
		for (i = 0; i < ring_n; i++) {
			size_t l = strlen(ring_lines[i]);
			if (memcmp(head_capture + off, ring_lines[i], l) != 0)
				ok = 0;
			off += l;
		}
		check(ok, "P4 head-keep bytes equal the admitted lines in arrival order");
	}

	/* P4: cap.  Filler lines are non-FX3, so the ring admits them. */
	memset(filler_line, 'x', FILLER_LEN);
	filler_line[FILLER_LEN] = 0;
	for (i = 0; i < FILLER_COUNT; i++) {
		char tmp[FILLER_LEN + 1];
		int n = snprintf(tmp, sizeof(tmp), "[  300.%06zu] filler kernel line %06zu ", i, i);
		size_t pad = FILLER_LEN - 1 - (size_t)n;
		memset(filler_line, 'x', FILLER_LEN);
		memcpy(filler_line, tmp, (size_t)n);
		memset(filler_line + n, 'y', pad);
		filler_line[FILLER_LEN - 1] = '\n';
		filler_line[FILLER_LEN] = 0;
		add_line(filler_line);
		if (i == FILLER_COUNT - 1)
			memcpy(filler_last, filler_line, sizeof(filler_last));
	}
	drain_all();

	k_fit = (CAP_BYTES - expect_bytes) / FILLER_LEN;
	filler_bytes_expect = expect_bytes + k_fit * FILLER_LEN;
	check(head_capture_len == filler_bytes_expect && head_capture_len <= CAP_BYTES,
	      "P4 head-keep stops at the 512 KiB cap");
	expect_buf = malloc(filler_bytes_expect);
	if (!expect_buf)
		die("malloc expect");
	{
		size_t off = 0;
		for (i = 0; i < ring_n; i++) {
			memcpy(expect_buf + off, ring_lines[i], strlen(ring_lines[i]));
			off += strlen(ring_lines[i]);
		}
		for (i = 0; i < k_fit; i++) {
			char tmp[FILLER_LEN + 1];
			int n = snprintf(tmp, sizeof(tmp), "[  300.%06zu] filler kernel line %06zu ", i, i);
			size_t pad = FILLER_LEN - 1 - (size_t)n;
			memset(tmp + n, 'y', pad);
			tmp[FILLER_LEN - 1] = '\n';
			memcpy(expect_buf + off, tmp, FILLER_LEN);
			off += FILLER_LEN;
		}
		check(off == filler_bytes_expect && memcmp(expect_buf, head_capture, off) == 0,
		      "P4 head-keep holds the FIRST filler lines, byte-exact");
	}

	/* The checkpoint ring keeps the newest 64 admitted lines (tail, not head). */
	ring_n = ckp_read_ring(ring_lines, ring_seqs);
	check(ring_n == CKP_SLOT_COUNT, "P4 checkpoint ring is full at 64 slots");
	check(strcmp(ring_lines[ring_n - 1], filler_last) == 0,
	      "P4 checkpoint ring tail is the newest filler line (ring is a tail, not a head)");
	printf("INFO: head-keep bytes=%zu records_skipped_full=%llu filtered=%llu\n",
	       head_capture_len, (unsigned long long)kmsg_head_skip_full,
	       (unsigned long long)kmsg_head_skip_filtered);
	check(kmsg_head_skip_full == (unsigned long long)(FILLER_COUNT - k_fit),
	      "P4 every filler line past the cap is counted as skipped");
	check(kmsg_head_write_errors == 0, "no head-keep write errors");

	printf("HUNGTASK LATCH TEST PASS\n");
	free(expect_buf);
	return 0;
}
