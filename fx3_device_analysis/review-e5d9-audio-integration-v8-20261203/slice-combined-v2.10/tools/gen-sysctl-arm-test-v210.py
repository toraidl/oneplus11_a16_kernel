#!/usr/bin/env python3
"""Generate tools/fx3-sysctl-arm-test-v210.c.

The generated host program extracts the sysctl block (sysctl_knob and
sysctl_arm_child) verbatim from tools/init-v210.c, removes only its
#ifndef FX3_HOST_TEST device guard, and runs it against a fake procfs:

  A  /proc mounts at poll 37: the child waits 36 ms, pins /proc, writes
     hung_task_timeout_secs=10, hung_task_all_cpu_backtrace=1,
     softlockup_all_cpu_backtrace=1, reads each back, never opens
     hung_task_panic for writing, and logs one FX3E5D10 line.
  B  /proc mounts at poll 5 and softlockup_all_cpu_backtrace is missing:
     the missing file is logged as w=-2 rb=-2; the other knobs still apply.
  C  /proc never mounts: the child gives up after 60000 ms, writes nothing,
     and logs proc=unmounted.

Only the syscall layer and the clock are simulated.  The block itself is
the code that ships in the ramdisk /init.
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
INIT = HERE / "init-v210.c"
BASE = HERE / "fx3-logger-host-test-v210.c"
OUT = HERE / "fx3-sysctl-arm-test-v210.c"

init_txt = INIT.read_text()
start = init_txt.index("/*\n * v2.10 diagnostic: arm kernel stack dumps")
fn = init_txt.index("static void sysctl_arm_child(void)", start)
end = init_txt.index("#endif /* !FX3_HOST_TEST */", fn) + len("#endif /* !FX3_HOST_TEST */")
block = init_txt[start:end]
guard = "#ifndef FX3_HOST_TEST\n"
assert block.count(guard) == 1
block = block.replace(guard, "", 1)
assert block.endswith("#endif /* !FX3_HOST_TEST */")
block = block[: -len("#endif /* !FX3_HOST_TEST */")]

base = BASE.read_text()
head, sep, _ = base.partition("static long host_sc(long n, long a, long b, long c, long d)\n{\n")
assert sep, "host_sc anchor missing"

stubs = r'''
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
''' + block + r'''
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
'''
OUT.write_text(head + stubs)
print(f"wrote {OUT}")
