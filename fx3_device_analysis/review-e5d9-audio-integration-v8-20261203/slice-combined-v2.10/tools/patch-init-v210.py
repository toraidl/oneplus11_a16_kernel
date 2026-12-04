#!/usr/bin/env python3
"""Derive tools/init-v210.c from the v2.9 /init source (tools/init-v27.c).

Every change is an exact, asserted replacement, so the delta is auditable.
Changes:
  1. O_CREAT / O_TRUNC defines.
  2. kmsg_head_retain(): bounded 512 KiB head-keep copy after populate_enter.
  3. drain_kmsg(): call kmsg_head_retain() once the populate latch is open.
  4. sysctl_arm_child(): polls for procfs, writes three sysctl knobs,
     reads each back, logs one FX3E5D10 confirmation line.
  5. _start(): fork the arming child before the kmsg write fd closes.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC_V29 = HERE.parent.parent / "slice-combined-v2.9" / "tools" / "init-v27.c"
OUT = HERE / "init-v210.c"

src = SRC_V29.read_text()


def rep(old, new):
    global src
    n = src.count(old)
    assert n == 1, (n, old[:80])
    src = src.replace(old, new)


rep("#define O_NOFOLLOW 0100000 /* arm64 arch/arm64/include/uapi/asm/fcntl.h */\n",
    "#define O_NOFOLLOW 0100000 /* arm64 arch/arm64/include/uapi/asm/fcntl.h */\n"
    "#define O_CREAT 0100\n#define O_TRUNC 01000\n")

HEAD_BLOCK = r'''/*
 * v2.10 bounded head-keep copy of kmsg after populate_enter.  It keeps the
 * first KMSG_HEAD_CAP bytes after the latch so the first hung-task and
 * per-CPU backtrace lines survive a later flood.  Two classes are excluded,
 * matching the checkpoint path: FX3SEL heartbeats (periodic) and the sscrpcd
 * dev_open storm.  The file is created in the initramfs rootfs (ramfs, RAM
 * only, no new mount).  It is lost at power-off.
 */
#define KMSG_HEAD_CAP (512UL * 1024UL)
#define KMSG_HEAD_PATH "/fx3-kmsg-after-populate.log"
static long kmsg_head_fd = -1;
static int kmsg_head_opened;
static u64 kmsg_head_bytes;
static u64 kmsg_head_records;
static u64 kmsg_head_skip_full;
static u64 kmsg_head_skip_filtered;
static u64 kmsg_head_write_errors;

static void kmsg_head_retain(const u8 *buf, u32 len)
{
	char b[160];
	u32 p = 0;
	long r;

	if (contains_tag(buf, len, "FX3SEL hb ", 10) || is_sscrpcd_dev_open(buf, len)) {
		kmsg_head_skip_filtered++;
		return;
	}
	if (!kmsg_head_opened) {
		kmsg_head_opened = 1;
		kmsg_head_fd = sc4(SYS_openat, AT_FDCWD, (long)KMSG_HEAD_PATH,
				   O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
		if (kmsg_head_fd < 0) {
			sappend(b, &p, sizeof(b), "FX3E5D10 kmsg_head_open_fail rc=");
			append_s64(b, &p, sizeof(b), kmsg_head_fd);
			sappend(b, &p, sizeof(b), "\n");
			write_kmsg_best_effort(kmsg_write_fd, b, p);
		}
	}
	if (kmsg_head_fd < 0)
		return;
	if (kmsg_head_bytes + len > KMSG_HEAD_CAP) {
		if (kmsg_head_skip_full == 0) {
			sappend(b, &p, sizeof(b), "FX3E5D10 kmsg_head_full bytes=");
			append_u64(b, &p, sizeof(b), kmsg_head_bytes);
			sappend(b, &p, sizeof(b), " records=");
			append_u64(b, &p, sizeof(b), kmsg_head_records);
			sappend(b, &p, sizeof(b), "\n");
			write_kmsg_best_effort(kmsg_write_fd, b, p);
		}
		kmsg_head_skip_full++;
		return;
	}
	r = write_all(kmsg_head_fd, buf, len);
	if (r != (long)len) {
		kmsg_head_write_errors++;
		return;
	}
	kmsg_head_bytes += len;
	kmsg_head_records++;
}

'''
rep("static int drain_kmsg(int kfd, int max_records)\n{\n",
    HEAD_BLOCK + "static int drain_kmsg(int kfd, int max_records)\n{\n")

rep("\t\t\tif (is_populate_enter(rbuf, (u32)n))\n\t\t\t\tckp_capture_all = 1;\n",
    "\t\t\tif (is_populate_enter(rbuf, (u32)n))\n\t\t\t\tckp_capture_all = 1;\n"
    "\t\t\tif (ckp_capture_all)\n\t\t\t\tkmsg_head_retain(rbuf, (u32)n);\n")

SYSCTL_BLOCK = r'''/*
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

#ifndef FX3_HOST_TEST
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
#endif /* !FX3_HOST_TEST */

'''
rep("#ifndef FX3_HOST_TEST\nvoid _start(void)\n{\n",
    SYSCTL_BLOCK + "#ifndef FX3_HOST_TEST\nvoid _start(void)\n{\n")

rep('\tparent_kmsg(wfd, "FX3E4: EXEC_STOCK_INIT\\n");\n\tparent_close(wfd, wfd, "KMSG_WRITE_FD_CLOSE");\n',
    '\tparent_kmsg(wfd, "FX3E4: EXEC_STOCK_INIT\\n");\n'
    '\t{\n\t\tlong spid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);\n\n'
    '\t\tif (spid == 0) {\n\t\t\tsysctl_arm_child();\n\t\t\tsc1(SYS_exit, 0);\n\t\t}\n'
    '\t\tif (spid < 0)\n\t\t\tparent_emit(wfd, "SYSCTL_ARM_FORK_FAIL", spid, 0, 0);\n\t}\n'
    '\tparent_close(wfd, wfd, "KMSG_WRITE_FD_CLOSE");\n')

OUT.write_text(src)
print(f"wrote {OUT} ({len(src.splitlines())} lines)")
