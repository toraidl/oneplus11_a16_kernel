// SPDX-License-Identifier: GPL-2.0-only
/* Replay the real v2.15 logger and release state machine against a fake
 * reserve block device, fake sysfs/release-file state, and synthetic
 * shutdown-noise storm covering all 64 FX3EVN01 durable event slots.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#define FAKE_DISK_SIZE (64u * 1024u * 1024u)
#define SYS_UNLINKAT 35
#define SYS_OPENAT 56
#define SYS_CLOSE 57
#define SYS_READ 63
#define SYS_WRITE 64
#define SYS_PWRITE64 68
#define SYS_NEWFSTATAT 79
#define SYS_FSYNC 82
#define SYS_EXIT 93
#define SYS_NANOSLEEP 101
#define SYS_CLOCK_GETTIME 113
#define SYS_GETPID 172

#define FAKE_KMSG_FD 9
#define FAKE_KMSG_WR_FD 10
#define FAKE_GATE_RFD 11
#define FAKE_GATE_WFD 12

static unsigned char *fake_disk;
static unsigned long long host_ms = 1000;
static char **rd_lines;
static size_t rd_count, rd_pos;
static unsigned long fsync_count;
static unsigned long pwrite_count;

static int mock_req_exists;
static unsigned int mock_req_mode = 0100644;
static char mock_gate_val[32] = "closed\n";
static int mock_gate_writes;
static int mock_req_unlinks;
static char mock_kmsg_lines[16][300];
static int mock_kmsg_count;

static long host_sc(long n, long a, long b, long c, long d)
{
	switch (n) {
	case SYS_NEWFSTATAT: {
		const char *path = (const char *)(uintptr_t)b;
		unsigned char *st = (unsigned char *)(uintptr_t)c;
		if (!strcmp(path, "data/local/tmp/fx3_bolero_release")) {
			if (!mock_req_exists)
				return -2;
			memset(st, 0, 128);
			memcpy(st + 16, &mock_req_mode, 4);
			return 0;
		}
		return -2;
	}
	case SYS_OPENAT: {
		const char *path = (const char *)(uintptr_t)b;
		long flags = c;
		if (!strcmp(path, "sys/module/bolero_cdc_dlkm/parameters/fx3_bolero_gate")) {
			if ((flags & 3) == 1)
				return FAKE_GATE_WFD;
			return FAKE_GATE_RFD;
		}
		return -2;
	}
	case SYS_CLOSE:
		return 0;
	case SYS_UNLINKAT: {
		const char *path = (const char *)(uintptr_t)b;
		if (!strcmp(path, "data/local/tmp/fx3_bolero_release")) {
			if (!mock_req_exists)
				return -2;
			mock_req_exists = 0;
			mock_req_unlinks++;
			return 0;
		}
		return -2;
	}
	case SYS_READ: {
		if (a == FAKE_GATE_RFD) {
			size_t len = strlen(mock_gate_val);
			if ((size_t)c < len)
				len = (size_t)c;
			memcpy((void *)(uintptr_t)b, mock_gate_val, len);
			return (long)len;
		}
		char *line;
		size_t len;
		if (rd_pos >= rd_count)
			return -11;
		line = rd_lines[rd_pos++];
		len = strlen(line);
		if ((size_t)c < len)
			len = (size_t)c;
		memcpy((void *)(uintptr_t)b, line, len);
		return (long)len;
	}
	case SYS_WRITE: {
		if (a == FAKE_GATE_WFD) {
			const char *buf = (const char *)(uintptr_t)b;
			mock_gate_writes++;
			if (c == 7 && memcmp(buf, "release", 7) == 0 &&
			    strcmp(mock_gate_val, "armed\n") == 0) {
				strcpy(mock_gate_val, "released\n");
				return 7;
			}
			return -11;
		}
		if (a == FAKE_KMSG_WR_FD && mock_kmsg_count < 16) {
			size_t len = (size_t)c;
			if (len >= sizeof(mock_kmsg_lines[0]))
				len = sizeof(mock_kmsg_lines[0]) - 1;
			memcpy(mock_kmsg_lines[mock_kmsg_count], (const void *)(uintptr_t)b, len);
			mock_kmsg_lines[mock_kmsg_count][len] = 0;
			mock_kmsg_count++;
			return c;
		}
		return c;
	}
	case SYS_PWRITE64: {
		long off = d;
		long len = c;
		pwrite_count++;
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
		return -38;
	}
}

static int wd_mock_active, wd_mock_signal, wd_mock_interrupted, wd_mock_writes;
static int wd_mock_deny_sysrq;
static long wd_mock_write_rc;
static unsigned long long wd_mock_deadline;
static unsigned int wd_mock_uid;

static long mock_watchdog_syscall(long n, long a, long b, long c, long d)
{
	if (host_ms >= wd_mock_deadline && !wd_mock_deny_sysrq &&
	    n != SYS_CLOCK_GETTIME && n != SYS_WRITE)
		abort();
	switch (n) {
	case SYS_OPENAT: {
		const char *path = (const char *)(uintptr_t)b;

		if (!strcmp(path, "/proc")) return 40;
		if (!strcmp(path, "self/status")) return 41;
		if (!strcmp(path, "sysrq-trigger")) return wd_mock_deny_sysrq ? -13 : 42;
		if (!strcmp(path, "sys/kernel/random/boot_id")) return 43;
		if (!strcmp(path, "self/cgroup")) return 44;
		abort();
	}
	case SYS_READ:
		if (a == 43) {
			const char token[] = "b6e7c74e-0000-4000-8000-000000000001";

			if (c != 36) abort();
			memcpy((void *)(uintptr_t)b, token, 36);
			return 36;
		}
		if (a == 44 && c >= 5) {
			memcpy((void *)(uintptr_t)b, "0::/\n", 5);
			return 5;
		}
		if (a == 44) return 0;
		abort();
	case SYS_CLOSE: return 0;
	case SYS_GETPID: return 421;
	case 173: return 1;   /* getppid */
	case 155: case 156: case 157: return 421; /* getpgid, getsid, setsid */
	case 135: return 0;   /* rt_sigprocmask */
	case 137:             /* rt_sigtimedwait */
		if (wd_mock_signal && host_ms >= 31000) {
			unsigned int *info = (void *)(uintptr_t)b;

			info[2] = 0; /* SI_USER */
			info[4] = 333;
			info[5] = wd_mock_uid;
			wd_mock_signal = 0;
			return 10; /* SIGUSR1 */
		}
		return -11;
	case 90: {            /* capget */
		unsigned int *caps = (void *)(uintptr_t)b;

		memset(caps, 0, 6 * sizeof(*caps));
		caps[0] = caps[1] = 1U << 22;
		return 0;
	}
	case 115: {           /* clock_nanosleep */
		const long *ts = (void *)(uintptr_t)c;

		if (a != 7 || b != 1 || d != 0) abort();
		if (!wd_mock_interrupted++) return -4;
		host_ms = (unsigned long long)ts[0] * 1000 + ts[1] / 1000000;
		return 0;
	}
	case SYS_NANOSLEEP:
		host_ms += 20;
		return 0;
	case SYS_CLOCK_GETTIME:
		if (a != 7) abort();
		return host_sc(n, a, b, c, d);
	case SYS_WRITE:
		if (a != 42 || c != 1 || *(const char *)(uintptr_t)b != 'b') abort();
		wd_mock_writes++;
		return wd_mock_write_rc;
	default:
		abort();
	}
}

static long replay_syscall(long n, long a, long b, long c, long d)
{
	return wd_mock_active ? mock_watchdog_syscall(n, a, b, c, d) :
	       host_sc(n, a, b, c, d);
}

static inline long sc1(long n, long a) { return replay_syscall(n, a, 0, 0, 0); }
static inline long sc3(long n, long a, long b, long c)
{
	return replay_syscall(n, a, b, c, 0);
}
static inline long sc4(long n, long a, long b, long c, long d)
{
	return replay_syscall(n, a, b, c, d);
}
static inline long sc5(long n, long a, long b, long c, long d, long e)
{
	(void)e;
	return replay_syscall(n, a, b, c, d);
}

static inline long sc6(long n, long a, long b, long c, long d, long e, long f)
{
	(void)e;
	(void)f;
	return replay_syscall(n, a, b, c, d);
}

#define FX3_HOST_TEST 1
#define FX3_WD_HOST_TEST 1
#define timespec fx3_timespec
#include "init-v216.c"

static void require(int condition, const char *message)
{
	if (!condition) {
		fprintf(stderr, "FAIL: %s\n", message);
		exit(1);
	}
}

static void check_watchdog(void)
{
	static struct wd_shared result;
	u64 saved_time = host_ms;
	int scenario;

	require(wd_parse_control("60\n", 3) == 60 && wd_parse_control("120", 3) == 120,
		"valid control deadlines");
	require(!wd_parse_control("0", 1) && !wd_parse_control("121", 3) &&
		!wd_parse_control("60\n\n", 4) && !wd_parse_control(" 60", 3),
		"malformed and out-of-range control deadlines");
	wd_mock_active = 1;
	wd = &result;
	for (scenario = 0; scenario < 5; scenario++) {
		int control = scenario == 0 || scenario == 2;
		long rc;

		memset(&result, 0, sizeof(result));
		wd_next_seq = WD_FIRST_SLOT;
		result.control_secs = control ? 60 : 0;
		host_ms = 1000;
		wd_mock_deadline = control ? 60000 : 180000;
		wd_mock_interrupted = wd_mock_writes = 0;
		wd_mock_signal = scenario <= 1;
		wd_mock_uid = scenario == 1 ? 0 : 2000;
		wd_mock_deny_sysrq = scenario == 3;
		wd_mock_write_rc = scenario == 2 ? 1 : scenario == 4 ? 0 : -5;
		rc = wd_reset_child();
		if (scenario == 3) {
			require(rc == -13 && !result.events[WD_ARMED].seq && !wd_mock_writes,
				"missing writable SysRq fails before arm");
			continue;
		}
		require(result.events[WD_ARMED].seq == 65 && wd_mock_interrupted,
			"armed first and retried EINTR");
		if (scenario == 1) {
			require(rc == 0 && !wd_mock_writes && result.events[WD_CANCELLED].seq == 66,
				"explicit root cancellation");
		} else {
			require(rc == 1 && wd_mock_writes == 1 && !result.events[WD_CANCELLED].seq &&
				result.events[WD_DEADLINE].at_ms == wd_mock_deadline &&
				result.events[WD_RESET_REQUEST].seq == 67 &&
				result.events[WD_RESET_RETURN].seq == 68,
				"absolute deadline and single dispatch; every return is failure");
		}
		/* Keep the control expiry records in this boot's test image. */
		if (scenario == 0) {
			u32 i;

			for (i = 0; i < WD_EVENT_COUNT; i++) {
				u64 off = DISK_BASE_OFF + (WD_FIRST_BLOCK + i) * DISK_BLOCK_SIZE;

				if (result.events[i].seq)
					wd_encode_page(fake_disk + off, i, &result.events[i]);
			}
		}
	}
	wd_mock_active = 0;
	host_ms = saved_time;
	mock_kmsg_count = 0;
	wd_commit_report(FAKE_KMSG_WR_FD, WD_ARMED, 4096, 0);
	wd_commit_report(FAKE_KMSG_WR_FD, WD_DEADLINE, 4096, -5);
	wd_commit_report(FAKE_KMSG_WR_FD, WD_RESET_REQUEST, 2048, -5);
	require(mock_kmsg_count == 3 &&
		strstr(mock_kmsg_lines[0], "fsync_rc=0 result=committed") &&
		strstr(mock_kmsg_lines[1], "fsync_rc=-5 result=unconfirmed") &&
		strstr(mock_kmsg_lines[2], "fsync_rc=skipped result=unconfirmed"),
		"only a full write and successful fsync produce a commit receipt");
	printf("WATCHDOG REPLAY PASS control/default/explicit cancellation/invalid sender/EINTR/SysRq returns/commit receipts\n");
}

static void drain_all(void)
{
	while (rd_pos < rd_count) {
		require(drain_kmsg(FAKE_KMSG_FD, 24) > 0, "kmsg read made no progress");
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
	char *line = NULL, msg[512];
	size_t cap = 0, i, repeat;
	FILE *fp;
	u64 seq = 20000;
	int rel_done = 0;
	char last_def[32] = "";

	require(argc == 3, "usage: capture-replay real-log output-tail");
	fake_disk = calloc(1, FAKE_DISK_SIZE);
	require(fake_disk != NULL, "fake reserve allocation");
	disk_fd = 9;
	disk_opened = 1;
	boot_magic = 0x4658334534460015ULL;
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
	require(disk_blocks_written < DISK_BLOCK_COUNT, "real v2.10 input filled 376-block main");
	for (i = 0; i < RETRY_FAMILIES - 1; i++)
		require(retry_families[i].dropped > 0, "real retry family missing");
	printf("real replay: %zu input lines; %llu/%u main blocks before phase traffic\n",
	       rd_count, (unsigned long long)disk_blocks_written, DISK_BLOCK_COUNT);

	kmsg_write_fd = FAKE_KMSG_WR_FD;
	mock_kmsg_count = 0;
	mock_req_exists = 0;
	require(bolero_release_step(100, &rel_done, last_def, sizeof(last_def)) == 0, "no-file step");
	require(!rel_done && mock_gate_writes == 0 && mock_kmsg_count == 0, "no-file invariants");
	mock_req_exists = 1;
	strcpy(mock_gate_val, "closed\n");
	require(bolero_release_step(100, &rel_done, last_def, sizeof(last_def)) == 0, "closed step 1");
	require(bolero_release_step(100, &rel_done, last_def, sizeof(last_def)) == 0, "closed step 2");
	require(!rel_done && mock_gate_writes == 0 && mock_kmsg_count == 1, "closed invariants");
	strcpy(mock_gate_val, "armed\n");
	require(bolero_release_step(100, &rel_done, last_def, sizeof(last_def)) == 1, "armed step");
	require(rel_done == 1 && mock_gate_writes == 1 && mock_req_unlinks == 1 && !mock_req_exists,
		"armed release invariants");
	mock_req_exists = 1;
	require(bolero_release_step(100, &rel_done, last_def, sizeof(last_def)) == 1, "post-done step");
	require(mock_gate_writes == 1 && mock_kmsg_count == 3, "one-shot no retry");
	kmsg_write_fd = -1;
	printf("release state machine PASS: deferred=1 writes=1 unlinks=1 one_shot=1\n");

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
	KMSG(127, "FX3E5D9 q6core_nested_populate_return rc=0");
	KMSG(127, "FX3V211 phase_outer_populate_return rc=0");
	KMSG(127, "FX3V211 phase_gate_armed outer_rc=0");
	KMSG(127, "FX3E5D9 populate_return rc=0");
	for (i = 0; i < (size_t)mock_kmsg_count; i++) {
		size_t l = strlen(mock_kmsg_lines[i]);
		if (l > 0 && mock_kmsg_lines[i][l - 1] == '\n')
			mock_kmsg_lines[i][l - 1] = 0;
		KMSG(500, mock_kmsg_lines[i]);
	}
	KMSG(500, "FX3V211 phase_gate_open swr_probes=0 swr_inline=1");
	KMSG(500, "FX3V211 phase_bolero_queue");
	KMSG(83, "FX3V211 phase_bolero_entry");
	KMSG(83, "FX3V211 phase_macro_registered id=3 count=1 need=4");
	KMSG(83, "FX3V211 phase_bolero_return rc=0 children=6");
	KMSG(83, "FX3V211 phase_populate_done children=6");
	KMSG(128, "FX3V211 phase_macro_registered id=0 count=2 need=4");
	KMSG(63, "FX3V211 phase_bolero_audio_vote_enter");
	KMSG(63, "FX3V211 phase_swr_clock_req stage=enter dev=tx_swr_ctrl rc=pending");
	KMSG(63, "FX3V211 phase_swr_clock_req stage=return dev=tx_swr_ctrl rc=-5");
	KMSG(63, "FX3V211 phase_swr_clk_guard dev=tx_swr_ctrl rc=-5 deferring probe before version read");
	KMSG(128, "FX3V211 phase_macro_registered id=1 count=3 need=4");
	KMSG(128, "FX3V211 phase_macro_registered id=2 count=4 need=4");
	KMSG(128, "FX3V211 phase_bolero_codec_reg_enter count=4 need=4");
	KMSG(128, "FX3V211 phase_clock_first_request rc=0 pm_rc=1 macro=2");
	KMSG(128, "FX3V211 phase_component_reg_pre macro=2");
	KMSG(128, "FX3V211 phase_soc_codec_probe_entry");
	KMSG(128, "FX3V211 phase_regmap_init_done");
	KMSG(128, "FX3V211 phase_bolero_ver_read_enter version=3");
	KMSG(128, "FX3V211 phase_macro_init_enter id=0");
	KMSG(128, "FX3V211 phase_macro_init_enter id=1");
	KMSG(128, "FX3V211 phase_macro_init_enter id=2");
	KMSG(128, "FX3V211 phase_macro_init_enter id=3");
	KMSG(128, "FX3V211 phase_component_reg_post rc=0");
	KMSG(84, "FX3V211 phase_swr_first_reg_access stage=enter dev=rx_swr_ctrl addr=0x0 route=ahb rc=pending");
	KMSG(84, "FX3V211 phase_swr_ahb_status dev=rx_swr_ctrl addr=0x0 rc=0");
	drain_all();

	host_ms = 9001;
	phase_poll(now_ms());
	logger_tick(now_ms());

	KMSG(84, "FX3V211 phase_swr_first_reg_access stage=return dev=rx_swr_ctrl addr=0x0 route=ahb rc=0 value=0x1050001");
	KMSG(130, "FX3V211 phase_child_work_entry id=tx");
	KMSG(130, "FX3V211 phase_child_create name=tx_swr_ctrl id=tx");
	KMSG(130, "FX3V211 phase_swrm_probe_enter dev=tx_swr_ctrl");
	KMSG(130, "FX3V211 phase_swrm_probe_exit dev=tx_swr_ctrl rc=0");
	KMSG(130, "FX3V211 phase_child_created name=tx_swr_ctrl id=tx rc=0");
	KMSG(130, "FX3V211 phase_child_work_return id=tx rc=0 children=1");
	KMSG(131, "FX3V211 phase_child_work_entry id=rx");
	KMSG(131, "FX3V211 phase_child_create name=rx_swr_ctrl id=rx");
	KMSG(131, "FX3V211 phase_swrm_probe_enter dev=rx_swr_ctrl");
	KMSG(131, "FX3V211 phase_swrm_probe_exit dev=rx_swr_ctrl rc=0");
	KMSG(131, "FX3V211 phase_child_created name=rx_swr_ctrl id=rx rc=0");
	KMSG(131, "FX3V211 phase_child_work_return id=rx rc=0 children=1");
	KMSG(132, "FX3V211 phase_child_work_entry id=wsa");
	KMSG(132, "FX3V211 phase_child_create name=wsa_swr_ctrl id=wsa");
	KMSG(132, "FX3V211 phase_swrm_probe_enter dev=wsa_swr_ctrl");
	KMSG(132, "FX3V211 phase_swr_clock_req stage=enter dev=wsa_swr_ctrl rc=pending");
	KMSG(132, "FX3V211 phase_swr_clock_req stage=return dev=wsa_swr_ctrl rc=0");
	KMSG(132, "FX3V211 phase_swr_first_reg_access stage=enter dev=wsa_swr_ctrl addr=0x0 route=ahb rc=pending");
	KMSG(132, "FX3V211 phase_swr_first_reg_access stage=return dev=wsa_swr_ctrl addr=0x0 route=ahb rc=0 value=0x1050001");
	KMSG(132, "FX3V211 phase_swrm_probe_exit dev=wsa_swr_ctrl rc=0");
	KMSG(132, "FX3V211 phase_child_created name=wsa_swr_ctrl id=wsa rc=0");
	KMSG(132, "FX3V211 phase_child_work_return id=wsa rc=0 children=1");
	KMSG(133, "FX3V211 phase_wcd938x_probe_enter dev=wcd938x-codec");
	KMSG(133, "FX3V211 phase_wcd938x_probe_exit dev=wcd938x-codec rc=0");
	KMSG(133, "FX3V211 phase_wcd938x_bind_enter dev=wcd938x-codec");
	KMSG(133, "FX3V211 phase_wcd938x_bind_exit dev=wcd938x-codec rc=0");
	KMSG(134, "FX3V211 phase_child_work_stall id=wsa name=wsa_swr_ctrl timeout_ms=8000");
	KMSG(99, "FX3V211 phase_clock_first_request rc=-99 DUPLICATE_SENTINEL");
	KMSG(99, "FX3V211 phase_child_create name=wsa_swr_ctrl id=wsa DUPLICATE_SENTINEL");
	KMSG(99, "FX3V211 phase_swrm_probe_enter dev=wsa_swr_ctrl DUPLICATE_SENTINEL");
	KMSG(99, "FX3V211 phase_wcd938x_probe_enter dev=wcd938x-codec DUPLICATE_SENTINEL");
	drain_all();

	host_ms = 129000;
	for (repeat = 0; repeat < 500; repeat++) {
		char body[200];

		snprintf(body, sizeof(body),
			 "init: shutdown_noise_%zu apexd-unmount stopping service com.android.apex.%zu",
			 repeat, repeat % 32);
		KMSG(1, body);
	}
	drain_all();
	while (process_disk(64) > 0)
		;
	host_ms = 132000;
	persist_heartbeat((const u8 *)0, 0);

	require(evn_written == EVN_SLOT_COUNT, "all 64 durable event slots written");
	require(evn_write_errors == 0, "zero durable event write errors");
	require(ckp_seq > 500, "checkpoint ring wrapped multiple times");

	check_watchdog();
	fp = fopen(argv[2], "wb");
	require(fp != NULL, "tail open");
	require(fwrite(fake_disk + DISK_BASE_OFF, 1, 2 * 1024 * 1024, fp) ==
		2 * 1024 * 1024, "tail write");
	require(!fclose(fp), "tail close");
	printf("CAPTURE REPLAY PASS main_blocks=%llu durable_events=%u checkpoints_total=%u\n",
	       (unsigned long long)disk_blocks_written, evn_written, ckp_seq);
	return 0;
}
