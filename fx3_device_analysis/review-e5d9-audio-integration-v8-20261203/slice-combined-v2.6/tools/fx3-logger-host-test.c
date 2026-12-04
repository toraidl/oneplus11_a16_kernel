// SPDX-License-Identifier: GPL-2.0-only
/*
 * Offline capture-retention validation for the v2.6 ramdisk /init.
 *
 * The REAL logger translation unit (tools/init-v26.c) is compiled into this
 * host program with FX3_HOST_TEST.  Only the six raw-syscall stubs, the fake
 * 64 MiB reserve5 block device, the simulated monotonic clock and the kmsg
 * reader queue are host-side.  drain_kmsg(), the memory ring, process_disk(),
 * flush_disk_block(), persist_marker(), persist_checkpoint() and
 * persist_heartbeat() are the exact device code paths.
 *
 * Scenario (matches run5):
 *   1. Replay the recorded sscrpcd storm (run2/logcat-all.txt) plus the run5
 *      dmesg storm pattern until the 445-page main ring freezes
 *      (DISK_FROZEN_FULL).
 *   2. Inject a synthetic post-102 s gate/probe/fault sequence and kernel
 *      heartbeat lines.  Main-ring writes stay frozen.
 *   3. Tear one checkpoint page (short pwrite) and one main-ring page (short
 *      pwrite followed by the existing retry), recover everything else.
 *   4. Write a foreign-boot checkpoint page that the parser must reject by
 *      boot_magic.
 *
 * usage: fx3-logger-host-test <flood1> [flood2] <out.raw> <expected.txt>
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
static long torn_off = -1;
static int torn_done;
static long main_short_off = -1;
static int main_short_done;
static unsigned long fsync_count;
static unsigned long pwrite_count;
static unsigned long short_write_count;

static long host_sc(long n, long a, long b, long c, long d)
{
	(void)c;
	switch (n) {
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
		return (long)d; /* not used: kmsg_write_fd is -1 */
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
		if (main_short_off >= 0 && off == main_short_off &&
		    !main_short_done) {
			main_short_done = 1;
			short_write_count++;
			memcpy(fake_disk + off, (const void *)(uintptr_t)b, 100);
			return 100;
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
#include "init-v26.c"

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
		int got = drain_kmsg(9, 24);
		process_disk(6);
		persist_heartbeat((const u8 *)0, 0);
		host_ms += 1;
		if (got < 0)
			break;
	}
	process_disk(6);
}

static void seed_foreign_page(void)
{
	u8 page[4096];
	const char *text = "FX3SEL FOREIGN boot=deadbeef populate_enter\n";
	long off = (long)(DISK_BASE_OFF +
		(u64)(CKP_FIRST_BLOCK + CKP_SLOT_COUNT - 1) * DISK_BLOCK_SIZE);
	u32 len = (u32)strlen(text);

	zmem(page, sizeof(page));
	cmem(page, CKP_MAGIC, 8);
	put32le(page + 8, CKP_VERSION);
	put32le(page + 12, 777);
	put64le(page + 16, 0xdeadbeefdeadbeefULL);
	put64le(page + 24, 99000);
	put32le(page + 32, len);
	put32le(page + 36, 0);
	put32le(page + 40, crc32_ieee((const u8 *)text, len));
	put32le(page + 44, crc32_ieee(page, CKP_HDR_CRC_LEN));
	cmem(page + CKP_DATA_OFF, text, len);
	memcpy(fake_disk + off, page, sizeof(page));
}

int main(int argc, char **argv)
{
	static const char *synthetic[] = {
		"FX3SEL E5D9V22 t_ms=102150 populate_trigger_consumed path=/data/local/tmp/fx3_populate_start content=populate\\n\n",
		"FX3SEL E5D9V22 t_ms=102210 populate_gate_request_sent path=sys/module/q6_dlkm/parameters/fx3_populate_gate\n",
		"FX3E5D9 populate_setter_accept val=open prev=0\n",
		"FX3E5D9 populate_latch_consumed gate=2 t_ms=102300\n",
		"FX3E5D9 core_send opcode=0x1290c rc=0\n",
		"FX3E5D9 core_wait rc=1 resp=1\n",
		"FX3E5D9 core_reply param=5 ret=1\n",
		"FX3E5D9 populate_gate_open adsp_up=1\n",
		"FX3E5D9 populate_enter adsp_up=1\n",
		"FX3E5D9 populate_return rc=0\n",
		"FX3E5D9 populate_adsp_up adsp_up=1\n",
		"FX3E5D9 populate_child_bind svc_id=3 q6core rc=0\n",
		"FX3E5D9 populate_child_bind svc_id=4 q6afe rc=0\n",
		"FX3E5D9 populate_child_bind svc_id=7 q6asm rc=0\n",
		"FX3E5D9 populate_child_bind svc_id=8 q6adm rc=0\n",
		"FX3E5D9 populate_child_bind svc_id=9 q6mvm rc=0\n",
		"FX3E5D9 populate_child_bind svc_id=10 q6cvs rc=0\n",
		"FX3E5D9 populate_child_bind svc_id=11 q6cvp rc=0\n",
		"FX3E5D9 populate_child_bind svc_id=12 q6usm rc=0\n",
		"FX3E5D9 populate_child_bind svc_id=13 q6lsm rc=0\n",
		"FX3E5D9 populate_nested_enter node=/soc/qcom,msm-audio-apr\n",
		"FX3E5D9 populate_nested_return rc=0\n",
		"FX3E5D9 populate_fault stage=child_bind rc=-110\n",
	};
	static const char *heartbeats[] = {
		"FX3SEL hb n=201 c=1 dt=102404 ph=c:exit sb=erofs it=0 pr=408 st=192 nD=0 t1stk=__switch_to<do_epoll_wait<...\n",
		"FX3SEL hb n=202 c=1 dt=102908 ph=c:exit sb=erofs it=0 pr=408 st=192 nD=0 t1stk=__switch_to<do_epoll_wait<...\n",
		"FX3SEL hb n=203 c=1 dt=103412 ph=c:exit sb=erofs it=0 pr=408 st=192 nD=0 t1stk=__switch_to<do_epoll_wait<...\n",
	};
	const char *out_raw, *out_expected;
	FILE *f;
	size_t i, expect_from;
	u32 expected_seq;

	if (argc < 4) {
		fprintf(stderr, "usage: %s <flood1> [flood2] <out.raw> <expected.txt>\n",
			argv[0]);
		return 2;
	}
	out_raw = argv[argc - 2];
	out_expected = argv[argc - 1];

	fake_disk = calloc(1, FAKE_DISK_SIZE);
	if (!fake_disk)
		die("calloc fake disk");

	/* 1. Recorded flood. */
	for (i = 1; i < (size_t)argc - 2; i++)
		load_lines(argv[i]);
	expect_from = rd_count;

	/* A single short main-ring pwrite, retried by write_exact_block(). */
	main_short_off = (long)(DISK_BASE_OFF + DISK_BLOCK_SIZE +
				(u64)3 * DISK_BLOCK_SIZE);

	disk_fd = 9;
	disk_opened = 1;
	boot_magic = 0x4658334534460001ULL;
	disk_next_seq = oldest_valid_seq();

	run_queue();

	if (!disk_frozen)
		die("main ring did not freeze");
	if (disk_blocks_written != DISK_BLOCK_COUNT)
		die("main ring blocks_written != 445");
	if (disk_next_seq >= mem_next_seq)
		die("main ring unexpectedly drained after freeze");
	printf("FLOOD lines=%zu acks; MAIN blocks_written=%llu frozen=%d lost=%llu\n",
	       expect_from, (unsigned long long)disk_blocks_written, disk_frozen,
	       (unsigned long long)lost_count);
	if (torn_done || !main_short_done)
		printf("NOTE main short pwrite retried=%d (torn checkpoint not yet)\n",
		       main_short_done);

	/* Foreign-boot page must stay untouched by this boot's 23 checkpoints. */
	seed_foreign_page();

	/* 2. Post-102 s synthetic sequence, main ring still frozen. */
	host_ms = 102000;
	expected_seq = ckp_seq;
	for (i = 0; i < sizeof(synthetic) / sizeof(synthetic[0]); i++)
		add_line(synthetic[i]);
	for (i = 0; i < sizeof(heartbeats) / sizeof(heartbeats[0]); i++) {
		host_ms += 2500;
		add_line(heartbeats[i]);
	}

	/* Tear the core_wait checkpoint (7th write: indexes 0..6 = 411..417). */
	torn_off = (long)(DISK_BASE_OFF +
		(u64)(CKP_FIRST_BLOCK + ((expected_seq + 5) % CKP_SLOT_COUNT)) *
		DISK_BLOCK_SIZE);

	run_queue();
	host_ms += 6000;
	persist_heartbeat((const u8 *)0, 0);

	if (!torn_done)
		die("torn checkpoint write was not injected");
	if (ckp_write_errors != 1)
		die("ckp_write_errors != 1");
	if (hb_last_write_ms == 0 || hb_seq == 0)
		die("independent heartbeat never written");
	if (disk_blocks_written != DISK_BLOCK_COUNT)
		die("main ring moved after freeze");
	printf("SYNTH ckp_seq=%u written=%u errors=%u hb_seq=%u hb_ms=%llu "
	       "fsync=%lu short_writes=%lu\n",
	       ckp_seq, ckp_written, ckp_write_errors, hb_seq,
	       (unsigned long long)hb_last_write_ms, fsync_count,
	       short_write_count);

	f = fopen(out_raw, "wb");
	if (!f)
		die("open raw output");
	if (fwrite(fake_disk, 1, FAKE_DISK_SIZE, f) != FAKE_DISK_SIZE)
		die("short raw write");
	fclose(f);

	f = fopen(out_expected, "wb");
	if (!f)
		die("open expected output");
	for (i = 0; i < sizeof(synthetic) / sizeof(synthetic[0]); i++)
		fprintf(f, "%s", synthetic[i]);
	for (i = 0; i < sizeof(heartbeats) / sizeof(heartbeats[0]); i++)
		fprintf(f, "HB %s", heartbeats[i]);
	fclose(f);

	printf("HOST TEST PASS: raw=%s expected=%s\n", out_raw, out_expected);
	return 0;
}
