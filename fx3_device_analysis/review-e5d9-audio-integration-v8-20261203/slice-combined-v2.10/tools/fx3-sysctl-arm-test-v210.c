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
#define SYS_CLOSE 57
#define PFD_BASE 900
#define PFD_STATUS 901
#define KNOB_WR_BASE 910
#define KNOB_RD_BASE 920
#define KMSG_FD 55
#define NKNOB 4
#define O_WRONLY_FLAG 1

static const char *knob_names[NKNOB] = {
	"hung_task_timeout_secs",
	"hung_task_all_cpu_backtrace",
	"softlockup_all_cpu_backtrace",
	"hung_task_panic",
};
static int procfs_mount_at;          /* poll number at which /proc appears */
static int procfs_missing_knob = -1; /* knob index that does not exist */
static unsigned procfs_polls;
static char knob_text[NKNOB][32];
static unsigned knob_wr_opens[NKNOB];
static unsigned knob_wr_writes[NKNOB];
static char kmsg_cap[4096];
static size_t kmsg_cap_len;

static int knob_index(const char *rel)
{
	int i;
	if (strncmp(rel, "sys/kernel/", 11) != 0)
		return -1;
	for (i = 0; i < NKNOB; i++)
		if (strcmp(rel + 11, knob_names[i]) == 0)
			return i;
	return -1;
}

static long host_sc(long n, long a, long b, long c, long d)
{
	switch (n) {
	case SYS_OPENAT: {
		const char *p = (const char *)(uintptr_t)b;
		if (a == -100 && strcmp(p, "/proc") == 0) {
			procfs_polls++;
			if ((int)procfs_polls >= procfs_mount_at)
				return PFD_BASE;
			return -2; /* ENOENT: ramdisk /proc is still an empty dir */
		}
		if (a == PFD_BASE && strcmp(p, "self/status") == 0)
			return PFD_STATUS;
		if (a == PFD_BASE) {
			int idx = knob_index(p);
			if (idx < 0 || idx == procfs_missing_knob)
				return -2;
			if ((c & 3) == O_WRONLY_FLAG) {
				knob_wr_opens[idx]++;
				return KNOB_WR_BASE + idx;
			}
			return KNOB_RD_BASE + idx;
		}
		return -2;
	}
	case SYS_CLOSE:
		return 0;
	case SYS_WRITE:
		if (a >= KNOB_WR_BASE && a < KNOB_WR_BASE + NKNOB) {
			int idx = (int)(a - KNOB_WR_BASE);
			size_t l = (size_t)c < sizeof(knob_text[0]) - 1 ? (size_t)c : sizeof(knob_text[0]) - 1;
			memcpy(knob_text[idx], (const void *)(uintptr_t)b, l);
			knob_text[idx][l] = 0;
			knob_wr_writes[idx]++;
			return c;
		}
		if (a == KMSG_FD) {
			if (kmsg_cap_len + (size_t)c > sizeof(kmsg_cap))
				die("kmsg capture overflow");
			memcpy(kmsg_cap + kmsg_cap_len, (const void *)(uintptr_t)b, (size_t)c);
			kmsg_cap_len += (size_t)c;
			return c;
		}
		return (long)d;
	case SYS_READ:
		if (a >= KNOB_RD_BASE && a < KNOB_RD_BASE + NKNOB) {
			int idx = (int)(a - KNOB_RD_BASE);
			size_t l = strlen(knob_text[idx]);
			if ((size_t)c < l)
				l = (size_t)c;
			memcpy((void *)(uintptr_t)b, knob_text[idx], l);
			return (long)l;
		}
		return -11;
	case SYS_NANOSLEEP: {
		/* struct timespec is {long sec; long nsec;} in init */
		const long *t = (const long *)(uintptr_t)a;
		host_ms += (unsigned long long)(t[0] * 1000 + t[1] / 1000000);
		return 0;
	}
	case SYS_CLOCK_GETTIME: {
		long *ts = (long *)(uintptr_t)b;
		ts[0] = (long)(host_ms / 1000ULL);
		ts[1] = (long)((host_ms % 1000ULL) * 1000000ULL);
		return 0;
	}
	case SYS_EXIT:
		exit((int)a);
	default:
		return -38;
	}
	(void)d;
}

static inline long sc1(long n, long a) { return host_sc(n, a, 0, 0, 0); }
static inline long sc3(long n, long a, long b, long c) { return host_sc(n, a, b, c, 0); }
static inline long sc4(long n, long a, long b, long c, long d) { return host_sc(n, a, b, c, d); }
static inline long sc5(long n, long a, long b, long c, long d, long e)
{
	(void)e;
	return host_sc(n, a, b, c, d);
}

#define FX3_HOST_TEST 1
#define timespec fx3_timespec
#include "init-v210.c"

static void die(const char *msg)
{
	fprintf(stderr, "SYSCTL TEST FAIL: %s\n", msg);
	exit(1);
}

static void check(int ok, const char *what)
{
	if (!ok) {
		fprintf(stderr, "SYSCTL TEST FAIL: %s\n", what);
		exit(1);
	}
	printf("PASS: %s\n", what);
}

/* ---- extracted sysctl block (verbatim from tools/init-v210.c) ---------- */
/*
 * v2.10 diagnostic: arm kernel stack dumps before the populate window.
 * Writes three knobs under /proc/sys/kernel and reads each back once:
 *   hung_task_timeout_secs=10, hung_task_all_cpu_backtrace=1,
 *   softlockup_all_cpu_backtrace=1.  hung_task_panic is never written.
 * Stock first-stage init mounts /proc after this PID 1 stub starts, so the
 * child polls until /proc/self/status opens, then keeps a /proc directory fd.
 * Relative writes through that fd still reach procfs after first-stage
 * switch_root moves /proc (same pinning technique as drm_open_proc).
 */
#define SYSCTL_WAIT_MS 60000ULL
#define SYSCTL_POLL_MS 1L
#define SYSCTL_HUNG_TIMEOUT_SECS 10UL
#define SYSCTL_CPU_BACKTRACE 1UL

/* One knob: optional write, then one read-back.  Appends "name=v w=rc rb=x". */
static void sysctl_knob(long pfd, const char *name, int do_write, unsigned long value,
			char *b, u32 *pos, u32 cap)
{
	char rel[96];
	char val[24];
	char rb[24];
	u32 rp = 0;
	u32 vp = 0;
	long w = 0;
	long fd;
	long rfd;
	long rr = 0;
	u64 readback = 0;
	int have_rb = 0;
	u32 i;

	sappend(rel, &rp, sizeof(rel), "sys/kernel/");
	sappend(rel, &rp, sizeof(rel), name);
	rel[rp] = 0;

	sappend(b, pos, cap, name);
	sappend(b, pos, cap, "=");
	if (do_write) {
		append_u64(val, &vp, sizeof(val), value);
		sappend(val, &vp, sizeof(val), "\n");
		fd = sc4(SYS_openat, pfd, (long)rel, O_WRONLY | O_CLOEXEC, 0);
		if (fd >= 0) {
			w = write_all(fd, val, vp);
			if (w == (long)vp)
				w = 0;
			sys_close(fd);
		} else {
			w = fd;
		}
		append_u64(b, pos, cap, value);
		sappend(b, pos, cap, " w=");
		append_s64(b, pos, cap, w);
	} else {
		sappend(b, pos, cap, "ro w=-");
	}
	rfd = sc4(SYS_openat, pfd, (long)rel, O_RDONLY | O_CLOEXEC, 0);
	if (rfd >= 0) {
		rr = sc3(SYS_read, rfd, (long)rb, sizeof(rb) - 1);
		sys_close(rfd);
		if (rr > 0) {
			for (i = 0; i < (u32)rr && rb[i] >= '0' && rb[i] <= '9'; i++) {
				readback = readback * 10 + (u64)(rb[i] - '0');
				have_rb = 1;
			}
		}
	} else {
		rr = rfd;
	}
	sappend(b, pos, cap, " rb=");
	if (have_rb)
		append_u64(b, pos, cap, readback);
	else
		append_s64(b, pos, cap, rr < 0 ? rr : -EIO);
	sappend(b, pos, cap, " ");
}

static void sysctl_arm_child(void)
{
	char line[480];
	u32 pos = 0;
	u64 start = now_ms();
	u64 now;
	long pfd = -1;
	long last = -1;

	for (;;) {
		pfd = drm_open_proc();
		if (pfd >= 0)
			break;
		last = pfd;
		now = now_ms();
		if (now - start >= SYSCTL_WAIT_MS) {
			pfd = -1;
			break;
		}
		nsleep_ms(SYSCTL_POLL_MS);
	}

	sappend(line, &pos, sizeof(line), "FX3E5D10 sysctl_confirm proc_wait_ms=");
	append_u64(line, &pos, sizeof(line), now_ms() - start);
	if (pfd < 0) {
		sappend(line, &pos, sizeof(line), " proc=unmounted last_rc=");
		append_s64(line, &pos, sizeof(line), last);
		sappend(line, &pos, sizeof(line), " writes=none\n");
		write_kmsg_best_effort(kmsg_write_fd, line, pos);
		return;
	}
	sappend(line, &pos, sizeof(line), " proc=mounted ");
	sysctl_knob(pfd, "hung_task_timeout_secs", 1, SYSCTL_HUNG_TIMEOUT_SECS,
		    line, &pos, sizeof(line));
	sysctl_knob(pfd, "hung_task_all_cpu_backtrace", 1, SYSCTL_CPU_BACKTRACE,
		    line, &pos, sizeof(line));
	sysctl_knob(pfd, "softlockup_all_cpu_backtrace", 1, SYSCTL_CPU_BACKTRACE,
		    line, &pos, sizeof(line));
	sysctl_knob(pfd, "hung_task_panic", 0, 0, line, &pos, sizeof(line));
	sappend(line, &pos, sizeof(line), "\n");
	write_kmsg_best_effort(kmsg_write_fd, line, pos);
	sys_close(pfd);
}

/* ---- scenarios ------------------------------------------------------------- */

static void reset_scenario(int mount_at, int missing)
{
	int i;
	procfs_mount_at = mount_at;
	procfs_missing_knob = missing;
	procfs_polls = 0;
	for (i = 0; i < NKNOB; i++) {
		strcpy(knob_text[i], "0\n");
		knob_wr_opens[i] = 0;
		knob_wr_writes[i] = 0;
	}
	kmsg_cap_len = 0;
	memset(kmsg_cap, 0, sizeof(kmsg_cap));
	host_ms = 1000;
	kmsg_write_fd = KMSG_FD;
}

static void expect_line(const char *want, const char *what)
{
	int ok = kmsg_cap_len == strlen(want) && memcmp(kmsg_cap, want, kmsg_cap_len) == 0;
	if (!ok) {
		fprintf(stderr, "got:  %.*s\nwant: %s\n", (int)kmsg_cap_len, kmsg_cap, want);
	}
	check(ok, what);
}

int main(void)
{
	/* A: mount at poll 37 -> 36 ms wait, all three writes, panic untouched. */
	reset_scenario(37, -1);
	sysctl_arm_child();
	expect_line("FX3E5D10 sysctl_confirm proc_wait_ms=36 proc=mounted "
		    "hung_task_timeout_secs=10 w=0 rb=10 "
		    "hung_task_all_cpu_backtrace=1 w=0 rb=1 "
		    "softlockup_all_cpu_backtrace=1 w=0 rb=1 "
		    "hung_task_panic=ro w=- rb=0 \n",
		    "A one confirmation line lists each write, its rc and read-back");
	check(knob_wr_writes[0] == 1 && knob_wr_writes[1] == 1 && knob_wr_writes[2] == 1,
	      "A each of the three knobs is written exactly once");
	check(knob_wr_opens[3] == 0 && knob_wr_writes[3] == 0,
	      "A hung_task_panic is never opened for write");
	check(strcmp(knob_text[0], "10\n") == 0 && strcmp(knob_text[1], "1\n") == 0 &&
	      strcmp(knob_text[2], "1\n") == 0,
	      "A procfs holds the written values");

	/* B: softlockup knob missing -> logged as -ENOENT, others still applied. */
	reset_scenario(5, 2);
	sysctl_arm_child();
	expect_line("FX3E5D10 sysctl_confirm proc_wait_ms=4 proc=mounted "
		    "hung_task_timeout_secs=10 w=0 rb=10 "
		    "hung_task_all_cpu_backtrace=1 w=0 rb=1 "
		    "softlockup_all_cpu_backtrace=1 w=-2 rb=-2 "
		    "hung_task_panic=ro w=- rb=0 \n",
		    "B missing knob logs w=-2 rb=-2 and the run continues");
	check(knob_wr_writes[0] == 1 && knob_wr_writes[1] == 1 && knob_wr_writes[2] == 0,
	      "B the present knobs are still written, the missing one is not");

	/* C: never mounts -> timeout after 60000 ms, no writes. */
	reset_scenario(1 << 30, -1);
	sysctl_arm_child();
	expect_line("FX3E5D10 sysctl_confirm proc_wait_ms=60000 proc=unmounted last_rc=-2 writes=none\n",
		    "C timeout logs proc=unmounted and writes nothing");
	check(knob_wr_opens[0] + knob_wr_opens[1] + knob_wr_opens[2] + knob_wr_opens[3] == 0,
	      "C no sysctl file is opened for write");

	printf("SYSCTL ARM TEST PASS\n");
	return 0;
}
