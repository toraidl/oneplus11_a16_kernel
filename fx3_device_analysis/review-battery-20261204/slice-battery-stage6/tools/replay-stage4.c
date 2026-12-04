/* Uses the packed wrapper's real logger and substitutes only system calls. */
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static long sc1(long, long);
static long sc3(long, long, long, long);
static long sc4(long, long, long, long, long);
static long sc5(long, long, long, long, long, long);

#define FX3_HOST_TEST
#include "init-stage4.c"

static u64 fake_ms;
static u8 tail[DISK_AREA_LEN];
static const char *incoming;
static char storm[128][8192];
static u64 fault_at;
static int tear_once;
static u32 read_eipes;
static int sysctl_test, mount_error;
static u32 knob_opens, knob_writes;

static long sc1(long n, long a)
{
	(void)a;
	assert(n == SYS_fsync || n == SYS_close);
	return 0;
}

static long sc3(long n, long a, long b, long c)
{
	if (n == SYS_clock_gettime) {
		assert(a == CLOCK_MONOTONIC);
		struct arm64_timespec *ts = (void *)b;
		ts->sec = fake_ms / 1000;
		ts->nsec = fake_ms % 1000 * 1000000;
		return 0;
	}
	if (n == SYS_read) {
		assert(a == 6);
		if (read_eipes) {
			read_eipes--;
			return -EPIPE;
		}
		if (!incoming)
			return -EAGAIN;
		size_t len = strlen(incoming);
		assert(len <= (size_t)c);
		memcpy((void *)b, incoming, len);
		incoming = NULL;
		return len;
	}
	if (n == SYS_fsync)
		return 0;
	if (sysctl_test) {
		if (n == SYS_write) {
			size_t knob = a - 21;
			assert(knob < sizeof(lockup_knobs) / sizeof(*lockup_knobs));
			assert((size_t)c == strlen(lockup_knobs[knob].value));
			assert(!memcmp((void *)b, lockup_knobs[knob].value, c));
			knob_writes++;
			return knob == 3 ? -EACCES : c;
		}
		assert(n == SYS_mkdirat || n == SYS_umount2 || n == SYS_unlinkat);
		return 0;
	}
	if (n == SYS_write)
		return c;
	if (n == SYS_nanosleep)
		return 0;
	fprintf(stderr, "unexpected sc3 %ld\n", n);
	abort();
}

static long sc4(long n, long a, long b, long c, long d)
{
	if (n == SYS_openat && sysctl_test) {
		const char *path = (const char *)b;
		if (a == AT_FDCWD) {
			assert(!strcmp(path, "/fx3-stage4-proc"));
			return 20;
		}
		assert(a == 20);
		if (!strcmp(path, "self/ns/mnt"))
			return 31;
		assert(!strncmp(path, "sys/kernel/", 11));
		u32 knob = knob_opens++;
		assert(knob < sizeof(lockup_knobs) / sizeof(*lockup_knobs));
		assert(!strcmp(path + 11, lockup_knobs[knob].name));
		return knob == 6 ? -ENOENT : 21L + knob;
	}
	if (n == SYS_openat)
		return -ENOENT; /* volatile head unavailable in the replay */
	assert(n == SYS_pwrite64 && a == 5 && c == DISK_BLOCK_SIZE);
	assert(d >= (long)DISK_BASE_OFF && d + c <= (long)(DISK_BASE_OFF + DISK_AREA_LEN));
	if (tear_once && (u64)d == fault_at) {
		/* Change the header and only part of the data, invalidating the CRC. */
		memcpy(tail + d - DISK_BASE_OFF, (void *)b, EVN_DATA_OFF + 10);
		tear_once = 0;
		return EVN_DATA_OFF + 10;
	}
	memcpy(tail + d - DISK_BASE_OFF, (void *)b, c);
	return c;
}

static long sc5(long n, long a, long b, long c, long d, long e)
{
	(void)d;
	(void)e;
	if (!sysctl_test)
		return -ENODEV;
	assert(n == SYS_mount);
	assert(!strcmp((const char *)a, "proc"));
	assert(!strcmp((const char *)b, "/fx3-stage4-proc"));
	assert(!strcmp((const char *)c, "proc"));
	return mount_error;
}

static void feed(const char *line)
{
	incoming = line;
	assert(drain_kmsg(6, 24) == 1 && !incoming);
}

static void snapshot(u64 time)
{
	const char *data = " view=init_mount_ns udc_count=1 udc1=mock:configured role_count=1"
		" role1=mock:device usb_config=adb usb_state=adb adbd=running"
		" boot_completed=1 ss_pid=123 ss_start_ticks=5 ss_main_obs_ms=1234"
		" st_hidl=android.hardware.soundtrigger@2.3::ISoundTriggerHw/default"
		" st_aidl=not_listed";

	fake_ms = progress_start_ms = time;
	progress_probe_len = strlen(data);
	memcpy(progress_probe, data, progress_probe_len);
	emit_progress(time, "ok");
}

static void commit(void)
{
	do {
		while (disk_next_seq < mem_next_seq)
			assert(process_disk(6) > 0);
		assert(flush_disk_block());
	} while (disk_next_seq < mem_next_seq);
	assert(!disk_frozen && disk_next_seq == mem_next_seq);
}

static void check_edges(void)
{
	const char *const protected_words[] = {
		"ssr", "IOMMU", "Oops", "PANIC", "Call trace", "WATCHDOG", "shutdown",
	};
	char line[256];

	assert(retry_admission((const u8 *)"X;FX3E5BQ init_done rc=-5",
			       sizeof("X;FX3E5BQ init_done rc=-5") - 1) == 2);
	assert(retry_admission((const u8 *)"X;FX3E5BQ init_done rc=-5",
			       sizeof("X;FX3E5BQ init_done rc=-5") - 1) == 0);
	assert(retry_admission((const u8 *)"X;FX3E5BQ init_done errno=22",
			       sizeof("X;FX3E5BQ init_done errno=22") - 1) == 2);
	assert(retry_admission((const u8 *)"X;FX3E5BQ init_done rc=-22",
			       sizeof("X;FX3E5BQ init_done rc=-22") - 1) == 0);
	for (size_t i = 0; i < sizeof(protected_words) / sizeof(*protected_words); i++) {
		int n = snprintf(line, sizeof(line), "X;FX3E5BQ init_done rc=-5 %s",
				 protected_words[i]);
		assert(retry_admission((const u8 *)line, n) == 2);
		assert(retry_admission((const u8 *)line, n) == 2);
	}
	assert(retry_admission((const u8 *)"X;fastrpc_get_info: max concurrent sessions limit",
			       sizeof("X;fastrpc_get_info: max concurrent sessions limit") - 1) == 2);
	assert(retry_admission((const u8 *)"X;fastrpc_get_info: max concurrent sessions limit",
			       sizeof("X;fastrpc_get_info: max concurrent sessions limit") - 1) == 0);
	printf("PASS errno novelty, fastrpc_get_info, protected repeats\n");
}

static void check_lockup_config(void)
{
	char line[768];
	long nsfd;

	sysctl_test = 1;
	mount_error = -EPERM;
	(void)configure_lockups(line, sizeof(line), &nsfd);
	assert(nsfd == -EPERM && !knob_opens && !knob_writes);
	assert(strstr(line, "proc_mount_rc=-1") && strstr(line, "panic_on_rcu_stall=-1"));
	mount_error = 0;
	u32 len = configure_lockups(line, sizeof(line), &nsfd);
	assert(nsfd == 31 && knob_opens == 10 && knob_writes == 9);
	assert(strstr(line, "panic=0") && strstr(line, "panic_on_warn=0"));
	assert(strstr(line, "hung_task_timeout_secs=-13") && strstr(line, "hardlockup_panic=-2"));
	assert(strstr(line, "detach_rc=0 remove_rc=0"));
	sysctl_test = 0;
	record_durable_event(LOCKUP_EVENT_SLOT, (const u8 *)line, len);
	printf("PASS lockup_config handles mount failure, retains per-knob errno and continues after errors\n");
}

static void collect_storm(const char *path)
{
	FILE *input = fopen(path, "r");
	char *line = NULL;
	size_t allocated = 0, sources = 0;
	u64 seq, ts;

	assert(input);
	while (getline(&line, &allocated, input) >= 0) {
		if (sscanf(line, "%*u,%llu,%llu,", &seq, &ts) != 2)
			continue;
		char *body = strchr(line, ';');
		if (!body)
			continue;
		for (size_t i = 0; i < RETRY_FAMILIES; i++) {
			if (!strstr(body, retry_families[i].tag))
				continue;
			assert(sources < sizeof(storm) / sizeof(*storm));
			assert(strlen(body + 1) < sizeof(*storm));
			strcpy(storm[sources++], body + 1);
			break;
		}
	}
	assert(!fclose(input) && sources > 0);
	free(line);
	printf("Stage 2 source: %zu captured retry records\n", sources);
}

int main(int argc, char **argv)
{
	assert(argc == 5);
	FILE *input = fopen(argv[1], "r");
	assert(input);
	char *line = NULL;
	size_t allocated = 0;
	u64 input_rows = 0, seq = 0, ts = 0, max_ts = 0;

	check_lockup_config();
	check_edges();
	disk_fd = 5;
	disk_opened = 1;
	boot_magic = 0x465833535434abcdULL;
	while (getline(&line, &allocated, input) >= 0) {
		if (sscanf(line, "%*u,%llu,%llu,", &seq, &ts) != 2)
			continue;
		fake_ms = ts / 1000;
		feed(line);
		(void)process_disk(6);
		if (ts > max_ts)
			max_ts = ts;
		input_rows++;
	}
	free(line);
	assert(!fclose(input));
	flush_pending_durable_events();
	commit();
	assert(input_rows > 8000 && max_ts == 215146243);
	printf("PASS Stage 3 committed kmsg rows=%llu through %llu us, blocks=%llu\n",
	       input_rows, max_ts, disk_blocks_written);
	assert(kmsg_context_count == 3);
	u32 last = (kmsg_context_next + KMSG_CONTEXT_LINES - 1) % KMSG_CONTEXT_LINES;
	assert(kmsg_context[last].timestamp_us == 215146243 &&
	       !strncmp(kmsg_context[last].message, "[IO_METRICS]", 12) &&
	       strlen(kmsg_context[last].message) == KMSG_CONTEXT_CHARS);
	collect_storm(argv[2]);

	/* Extend the captured retry sequence past a ring wrap. Each burst ends
	 * with a known ordinary line, so the exact context can be asserted. */
	u64 before_stress = disk_blocks_written;
	u64 stress_rows = 0, stress_admitted = 0;
	for (u64 t = 216000; t <= 568000; t += 250) {
		fake_ms = t;
		u64 previous = mem_next_seq;
		for (size_t i = 0; i < sizeof(storm) / sizeof(*storm) && storm[i][0]; i++) {
			char rec[8400];

			snprintf(rec, sizeof(rec), "6,%llu,%llu,-;%.8191s",
				 ++seq, t * 1000, storm[i]);
			feed(rec);
			stress_rows++;
		}
		stress_admitted += mem_next_seq - previous;
		if (t % 5000 == 0)
			snapshot(t);
		char control[256];
		snprintf(control, sizeof(control), "6,%llu,%llu,-;replay_control t_ms=%llu "
			 "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890 EXTRA\n",
			 ++seq, t * 1000, t);
		feed(control);
		last_known_poll(t);
		logger_tick(t);
		commit();
		persist_heartbeat(NULL, 0);
	}
	assert(stress_admitted <= 2 * RETRY_FAMILIES);
	assert(disk_blocks_written > DISK_BLOCK_COUNT && disk_ring_wrap_count > 0);
	assert(disk_blocks_written > before_stress && !ram_evicted_unpersisted);
	assert(fake_ms == 568000 && disk_next_seq == mem_next_seq && !disk_frozen);
	printf("PASS storm stretch through %llu ms: inputs=%llu newly admitted=%llu "
	       "main_commits=%llu wraps=%llu ram_evicted=%llu disk_frozen=%d\n",
	       fake_ms, stress_rows, stress_admitted, disk_blocks_written,
	       disk_ring_wrap_count, ram_evicted_unpersisted, disk_frozen);
	FILE *clean = fopen(argv[3], "wb");
	assert(clean && fwrite(tail, 1, sizeof(tail), clean) == sizeof(tail));
	assert(!fclose(clean));

	/* 177 samples means the next writer attempts slot 79. */
	fault_at = evn_page_off(LAST_KNOWN_FIRST + 1);
	tear_once = 1;
	fake_ms = 570000;
	last_known_poll(fake_ms);
	assert(!tear_once && evn_write_errors == 1);
	read_eipes = 50;
	assert(!drain_kmsg(6, 24) && read_eipes == 26);
	commit();
	persist_heartbeat(NULL, 0);
	FILE *torn = fopen(argv[4], "wb");
	assert(torn && fwrite(tail, 1, sizeof(tail), torn) == sizeof(tail));
	assert(!fclose(torn));
	printf("PASS short write injected in alternate last_known and EPIPE drain bounded\n");
	return 0;
}
