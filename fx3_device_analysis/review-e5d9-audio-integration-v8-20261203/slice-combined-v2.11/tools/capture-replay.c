// SPDX-License-Identifier: GPL-2.0-only
/* Replay the real logger against a fake reserve block device and clock. */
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
#include "init-v211.c"

static void require(int condition, const char *message)
{
	if (!condition) {
		fprintf(stderr, "FAIL: %s\n", message);
		exit(1);
	}
}

static void drain_all(void)
{
	while (rd_pos < rd_count) {
		require(drain_kmsg(9, 24) > 0, "kmsg read made no progress");
		while (process_disk(64) > 0)
			;
	}
}

static void queue_line(const char *line)
{
	char **next = realloc(rd_lines, sizeof(*rd_lines) * (rd_count + 1));

	require(next != NULL, "queue allocation");
	rd_lines = next;
	rd_lines[rd_count] = strdup(line);
	require(rd_lines[rd_count] != NULL, "record allocation");
	rd_count++;
}

int main(int argc, char **argv)
{
	char *line = NULL, msg[256];
	size_t cap = 0, i, repeat;
	FILE *fp;
	u64 seq = 20000;

	require(argc == 3, "usage: capture-replay real-log output-tail");
	fake_disk = calloc(1, FAKE_DISK_SIZE);
	require(fake_disk != NULL, "fake reserve allocation");
	disk_fd = 9;
	disk_opened = 1;
	boot_magic = 0x4658334534460001ULL;
	disk_next_seq = oldest_valid_seq();
	fp = fopen(argv[1], "r");
	require(fp != NULL, "real log open");
	while (getline(&line, &cap, fp) >= 0)
		if (strstr(line, ",caller="))
			queue_line(line);
	free(line);
	require(!ferror(fp), "real log read");
	fclose(fp);
	drain_all();
	require(disk_blocks_written < DISK_BLOCK_COUNT, "real v2.10 main input still fills disk");
	for (i = 0; i < RETRY_FAMILIES - 1; i++)
		require(retry_families[i].dropped > 0, "real retry family missing");
	printf("real replay: %zu input lines; %llu/445 main blocks before phase traffic\n",
	       rd_count, (unsigned long long)disk_blocks_written);

#define KMSG(tid, body) do { \
	snprintf(msg, sizeof(msg), "6,%llu,%llu,-,caller=T%d;%s\n", \
		(unsigned long long)seq++, host_ms * 1000, tid, body); \
	queue_line(msg); \
} while (0)
	KMSG(127, "FX3E5D9 populate_enter");
	KMSG(127, "FX3V211 phase_outer_populate_enter gate=closed");
	KMSG(127, "FX3E5D9 q6core_child_enter name=bolero-cdc");
	KMSG(127, "FX3V211 phase_bolero_held");
	KMSG(127, "FX3E5D9 q6core_child_exit name=bolero-cdc dev=1 rc=0");
	KMSG(127, "FX3V211 phase_outer_populate_return rc=0");
	KMSG(127, "FX3V211 phase_gate_armed outer_rc=0");
	KMSG(127, "FX3E5D9 populate_return rc=0");
	KMSG(500, "FX3V211 phase_gate_open swr_probes=9");
	KMSG(500, "FX3V211 phase_bolero_queue");
	KMSG(83, "FX3V211 phase_bolero_entry");
	KMSG(83, "FX3V211 phase_macro_registered id=3");
	KMSG(84, "FX3V211 phase_swr_clock_req stage=enter dev=swrm");
	KMSG(84, "FX3V211 phase_swr_clock_req stage=return dev=swrm rc=-5");
	KMSG(84, "FX3V211 phase_swr_first_reg_access stage=enter dev=swrm addr=0x0");
	KMSG(555, "fastrpc_get_info: max concurrent sessions limit first cap");
	KMSG(555, "FX3E5BQ dev_open comm=sscrpcd pid=554 tgid=554 minor=1 rc=-5");
	KMSG(555, "FX3E5BQ dev_open comm=sscrpcd pid=554 tgid=554 WARNING: retain this fault");
	KMSG(555, "FX3E5BQ dev_open comm=adsprpcd pid=555 tgid=555 preserve audio");
	KMSG(555, "FX3E5BV pg_rx tgid=555 retval=-5 preserve unrelated RX");
	KMSG(555, "FX3E5BV pg_rx tgid=554 retval=-5 suppressed repeat failure");
	KMSG(555, "Call trace: retain plain trace");
	for (i = 0; i + 1 < RETRY_FAMILIES; i++) {
		char body[160];

		snprintf(body, sizeof(body), "%scomm=sscrpcd pid=554 tgid=554 first_failure_seed rc=-5",
			 retry_families[i].prefix);
		KMSG(555, body);
	}
	drain_all();
	logger_tick(now_ms());
	for (repeat = 0; repeat < 800; repeat++) {
		for (i = 0; i + 1 < RETRY_FAMILIES; i++) {
			char body[160];

			snprintf(body, sizeof(body), "%scomm=sscrpcd pid=554 tgid=554 repeat_sentinel rc=-5",
				 retry_families[i].prefix);
			KMSG(555, body);
		}
		KMSG(555, "fastrpc_get_info: max concurrent sessions limit repeat_sentinel");
	}
	drain_all();
	host_ms = 9000;
	phase_poll(now_ms());
	host_ms = 9001;
	phase_poll(now_ms());
	phase_poll(now_ms());
	logger_tick(now_ms());
	KMSG(84, "FX3V211 phase_swr_first_reg_access stage=return dev=swrm addr=0x0 rc=unavailable");
	KMSG(83, "FX3V211 phase_bolero_return rc=0 children=6");
	KMSG(83, "FX3V211 phase_populate_done children=6");
	drain_all();
	host_ms = 18050;
	phase_poll(now_ms());
	while (process_disk(64) > 0)
		;
	persist_heartbeat((const u8 *)0, 0);
	require(!disk_frozen, "trace plus scoped retry replay filled main");
	require(retry_families[RETRY_FAMILIES - 1].dropped == 800, "cap warning count");

	fp = fopen(argv[2], "wb");
	require(fp != NULL, "tail open");
	require(fwrite(fake_disk + DISK_BASE_OFF, 1, 2 * 1024 * 1024, fp) ==
		2 * 1024 * 1024, "tail write");
	require(!fclose(fp), "tail close");
	printf("CAPTURE REPLAY PASS main_blocks=%llu checkpoints=%u\n",
	       (unsigned long long)disk_blocks_written, ckp_seq);
	return 0;
}
