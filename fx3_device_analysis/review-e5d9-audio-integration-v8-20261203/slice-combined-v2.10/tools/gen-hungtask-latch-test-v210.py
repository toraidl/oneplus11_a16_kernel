#!/usr/bin/env python3
"""Generate tools/fx3-hungtask-latch-test-v210.c from the v2.10 host harness.

The generated program compiles the REAL tools/init-v210.c (FX3_HOST_TEST) and
extends the host syscall stubs with openat/write capture for the head-keep
file.  The new main() proves four properties:
  P1  pre-latch non-FX3 kernel lines (hung-task text) never reach FX3CKP01;
  P2  after populate_enter, non-FX3 hung-task and per-CPU backtrace lines are
      admitted to FX3CKP01 and to the head-keep file, in order;
  P3  sscrpcd dev_open lines and FX3SEL heartbeat lines are excluded from both;
  P4  the 512 KiB head-keep file keeps the FIRST bytes after the latch and
      stops at the cap; the checkpoint ring keeps the newest 64 admitted lines.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "fx3-logger-host-test-v210.c"
OUT = HERE / "fx3-hungtask-latch-test-v210.c"

text = SRC.read_text()
head, sep, _ = text.partition("int main(int argc, char **argv)")
assert sep, "main() anchor missing"

def rep(old, new):
    global head
    assert head.count(old) == 1, old[:60]
    head = head.replace(old, new)

rep("static long host_sc(long n, long a, long b, long c, long d)\n{\n",
    '''static void die(const char *msg);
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
''')
rep("\tswitch (n) {\n\tcase SYS_READ: {\n",
    "\tswitch (n) {\n\tcase SYS_OPENAT:\n\t\treturn host_openat(b);\n\tcase SYS_READ: {\n")
rep("\tcase SYS_WRITE:\n\t\treturn (long)d; /* not used: kmsg_write_fd is -1 */\n",
    "\tcase SYS_WRITE:\n"
    "\t\tif (a == HEAD_FAKE_FD) {\n"
    "\t\t\tif (head_capture_len + (size_t)c > sizeof(head_capture))\n"
    "\t\t\t\tdie(\"head capture buffer overflow\");\n"
    "\t\t\tmemcpy(head_capture + head_capture_len, (const void *)(uintptr_t)b, (size_t)c);\n"
    "\t\t\thead_capture_len += (size_t)c;\n"
    "\t\t\treturn c;\n"
    "\t\t}\n"
    "\t\treturn (long)d; /* kmsg_write_fd is -1 in this harness */\n")

main = r'''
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
'''
OUT.write_text(head + main)
print(f"wrote {OUT}")
