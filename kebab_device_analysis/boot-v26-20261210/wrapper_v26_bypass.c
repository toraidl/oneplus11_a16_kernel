// SPDX-License-Identifier: GPL-2.0-only
/*
 * Pure-bypass SM8250 diagnostic PID 1 wrapper (OnePlus 8T / kebab v26).
 *
 * Design rules (learned from Find X3 E4f init_e4f.c + kebab v24/v25 audit):
 *  1. NEVER load modules manually and NEVER rewrite modules.load; PID 1 only
 *     creates /dev/{kmsg,console,null}, forks the passive logger child, waits
 *     for its ready ack, and execve("/init.stock") untouched so stock init
 *     loads every .ko with exact modules.options (incl. fx3_shmbridge_nodt=1).
 *  2. NEVER pre-mount /proc or /sys in PID 1; wait for init.stock to mount
 *     procfs (verified via /proc/1/status) and capture an open procfs fd
 *     before SwitchRoot so post-SwitchRoot snapshots can fchdir(proc_fd) +
 *     chroot("1/root") to run Android's native /system/bin/logcat & /system/bin/sh.
 *  3. Scan /sys/class/block with a full SYS_getdents64 loop (fixing v24's
 *     SYS_read-on-dir bug) with fallback to proc_fd:"1/root/dev/block/by-name/kernel_log".
 *  4. Keep kmsg ring offsets strictly separate from the linear partition write
 *     cursor (kernel_log @ 20..31 MiB, disjoint from 4..20 MiB PHOENIX2.0 slots).
 *  5. Trigger logcat + VINTF/service/USB snapshots on a CLOCK_MONOTONIC 10 s
 *     timer regardless of kmsg traffic, with bounded 6 s pipe timeout + wait4.
 */

typedef unsigned long u64;
typedef long s64;

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define O_NONBLOCK 04000
#define O_DIRECTORY 040000 /* AArch64 asm/fcntl.h */
#define O_CLOEXEC 02000000
#define S_IFCHR 020000
#define S_IFBLK 060000
#define SEEK_SET 0

/* AArch64 asm-generic/unistd.h */
#define SYS_dup3 24
#define SYS_mknodat 33
#define SYS_chdir 49
#define SYS_fchdir 50
#define SYS_chroot 51
#define SYS_openat 56
#define SYS_close 57
#define SYS_pipe2 59
#define SYS_getdents64 61
#define SYS_lseek 62
#define SYS_read 63
#define SYS_write 64
#define SYS_fstat 80
#define SYS_fsync 82
#define SYS_exit 93
#define SYS_nanosleep 101
#define SYS_clock_gettime 113
#define SYS_kill 129
#define SYS_reboot 142
#define SYS_clone 220
#define SYS_execve 221
#define SYS_wait4 260

#define CLOCK_MONOTONIC 1
#define SIGKILL 9
#define SIGCHLD 17
#define WNOHANG 1
#define EAGAIN 11
#define EINTR 4
#define EEXIST 17
#define EPIPE 32

#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567

#define LOG_DISK_OFF (20LL * 1024 * 1024)
#define LOG_DISK_LIMIT (31LL * 1024 * 1024)
#define KBUF_CAP (4 * 1024 * 1024)

struct timespec {
	long sec;
	long nsec;
};

struct kernel_stat {
	unsigned long st_dev, st_ino, st_mode, st_nlink, st_uid, st_gid,
		st_rdev, __pad1, st_size, st_blksize, st_blocks;
	unsigned long st_atime[2], st_mtime[2], st_ctime[2], __unused[3];
};

static inline long sc1(long n, long a)
{
	register long x0 asm("x0") = a;
	register long x8 asm("x8") = n;
	asm volatile("svc #0" : "+r"(x0) : "r"(x8) : "memory");
	return x0;
}

static inline long sc2(long n, long a, long b)
{
	register long x0 asm("x0") = a;
	register long x1 asm("x1") = b;
	register long x8 asm("x8") = n;
	asm volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x8) : "memory");
	return x0;
}

static inline long sc3(long n, long a, long b, long c)
{
	register long x0 asm("x0") = a;
	register long x1 asm("x1") = b;
	register long x2 asm("x2") = c;
	register long x8 asm("x8") = n;
	asm volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x8) : "memory");
	return x0;
}

static inline long sc4(long n, long a, long b, long c, long d)
{
	register long x0 asm("x0") = a;
	register long x1 asm("x1") = b;
	register long x2 asm("x2") = c;
	register long x3 asm("x3") = d;
	register long x8 asm("x8") = n;
	asm volatile("svc #0"
		     : "+r"(x0)
		     : "r"(x1), "r"(x2), "r"(x3), "r"(x8)
		     : "memory");
	return x0;
}

static inline long sc5(long n, long a, long b, long c, long d, long e)
{
	register long x0 asm("x0") = a;
	register long x1 asm("x1") = b;
	register long x2 asm("x2") = c;
	register long x3 asm("x3") = d;
	register long x4 asm("x4") = e;
	register long x8 asm("x8") = n;
	asm volatile("svc #0"
		     : "+r"(x0)
		     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x8)
		     : "memory");
	return x0;
}

void *memcpy(void *dst, const void *src, unsigned long n)
{
	char *d = (char *)dst;
	const char *s = (const char *)src;
	while (n--)
		*d++ = *s++;
	return dst;
}

void *memset(void *dst, int c, unsigned long n)
{
	char *d = (char *)dst;
	while (n--)
		*d++ = (char)c;
	return dst;
}

static int slen(const char *s)
{
	int i = 0;
	while (s[i])
		i++;
	return i;
}

static int scontains(const char *s, int n, const char *needle)
{
	int nl = slen(needle), i, j;
	for (i = 0; i + nl <= n; i++) {
		for (j = 0; j < nl; j++)
			if (s[i + j] != needle[j])
				break;
		if (j == nl)
			return 1;
	}
	return 0;
}

static void num2str(long v, char *b)
{
	int i = 0, j = 0;
	unsigned long u;
	char t[24];
	if (v < 0) {
		b[i++] = '-';
		u = (unsigned long)(-v);
	} else {
		u = (unsigned long)v;
	}
	if (!u)
		t[j++] = '0';
	while (u) {
		t[j++] = (char)('0' + (u % 10));
		u /= 10;
	}
	while (j)
		b[i++] = t[--j];
	b[i] = 0;
}

static void nsleep_ms(int ms)
{
	struct timespec ts;
	ts.sec = ms / 1000;
	ts.nsec = (long)(ms % 1000) * 1000000L;
	(void)sc2(SYS_nanosleep, (long)&ts, 0);
}

static long mono_ms(void)
{
	struct timespec ts;
	if (sc2(SYS_clock_gettime, CLOCK_MONOTONIC, (long)&ts) < 0)
		return 0;
	return ts.sec * 1000L + ts.nsec / 1000000L;
}

static void sys_close(long fd)
{
	if (fd >= 0)
		(void)sc1(SYS_close, fd);
}

static long write_all(long fd, const char *buf, int len)
{
	int off = 0;
	while (off < len) {
		long r = sc3(SYS_write, fd, (long)(buf + off), len - off);
		if (r == -EINTR)
			continue;
		if (r <= 0)
			return r;
		off += (int)r;
	}
	return off;
}

static int exists_at(long dirfd, const char *path)
{
	long fd = sc4(SYS_openat, dirfd, (long)path, O_RDONLY | O_CLOEXEC, 0);
	if (fd < 0)
		return 0;
	sys_close(fd);
	return 1;
}

static int read_small_file(const char *path, char *buf, int cap)
{
	long fd = sc4(SYS_openat, AT_FDCWD, (long)path,
		      O_RDONLY | O_NONBLOCK | O_CLOEXEC, 0);
	long n;
	if (fd < 0)
		return -1;
	n = sc3(SYS_read, fd, (long)buf, cap - 1);
	sys_close(fd);
	if (n < 0)
		return -1;
	buf[n] = 0;
	return (int)n;
}

static unsigned long encode_dev(unsigned int maj, unsigned int min)
{
	return ((maj & 0xfffff000UL) << 32) | ((maj & 0xfffUL) << 8) |
	       ((min & 0xfffff000UL) << 12) | (min & 0xffUL);
}

static long mknod_one(const char *path, long mode, unsigned int maj,
		      unsigned int min)
{
	long r = sc4(SYS_mknodat, AT_FDCWD, (long)path, mode,
		     (long)encode_dev(maj, min));
	if (r < 0 && r != -EEXIST)
		return r;
	return 0;
}

static void klog_fd(long wfd, const char *s)
{
	if (wfd >= 0)
		(void)write_all(wfd, s, slen(s));
}

static void klog_num(long wfd, const char *pre, long v, const char *suf)
{
	char nb[24];
	num2str(v, nb);
	klog_fd(wfd, pre);
	klog_fd(wfd, nb);
	klog_fd(wfd, suf);
}

static void ensure_std_fds(void)
{
	int i;
	for (i = 0; i < 3; i++) {
		struct kernel_stat st;
		if (sc2(SYS_fstat, i, (long)&st) < 0) {
			long fd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/null",
				      O_RDWR, 0);
			if (fd >= 0 && fd != i) {
				(void)sc3(SYS_dup3, fd, i, 0);
				sys_close(fd);
			}
		}
	}
}

/* ---- Partition discovery & linear disk append ---- */

static char kbuf[KBUF_CAP];
static int kbuf_len;
static int kbuf_flushed;

static int disk_append(long dfd, long *disk_off, const char *data, int len)
{
	long avail;
	int to_write;
	long w;

	if (dfd < 0 || len <= 0)
		return 0;
	if (*disk_off >= LOG_DISK_LIMIT)
		return 0;
	avail = LOG_DISK_LIMIT - *disk_off;
	to_write = (long)len > avail ? (int)avail : len;
	if (sc3(SYS_lseek, dfd, *disk_off, SEEK_SET) < 0)
		return -1;
	w = write_all(dfd, data, to_write);
	if (w > 0) {
		*disk_off += w;
		return (int)w;
	}
	return -1;
}

static int disk_append_str(long dfd, long *disk_off, const char *s)
{
	return disk_append(dfd, disk_off, s, slen(s));
}

static int scan_sys_block_kernel_log(unsigned int *maj, unsigned int *min)
{
	static char dbuf[8192];
	long fd = sc4(SYS_openat, AT_FDCWD, (long)"/sys/class/block",
		      O_RDONLY | O_DIRECTORY | O_CLOEXEC, 0);
	if (fd < 0)
		return 0;
	for (;;) {
		long n = sc3(SYS_getdents64, fd, (long)dbuf, sizeof(dbuf));
		long pos = 0;
		if (n <= 0)
			break;
		while (pos + 19 < n) {
			unsigned short reclen = (unsigned short)(
				(unsigned char)dbuf[pos + 16] |
				((unsigned char)dbuf[pos + 17] << 8));
			char *name = dbuf + pos + 19;
			if (reclen < 20 || pos + reclen > n)
				break;
			if (name[0] && name[0] != '.') {
				char path[128], fbuf[512];
				int p = 0, i, fl;
				const char *pre = "/sys/class/block/";
				const char *uev = "/uevent";
				const char *dev = "/dev";
				while (*pre)
					path[p++] = *pre++;
				for (i = 0; name[i] && p < 110; i++)
					path[p++] = name[i];
				for (i = 0; uev[i] && p < 126; i++)
					path[p++] = uev[i];
				path[p] = 0;
				fl = read_small_file(path, fbuf, sizeof(fbuf));
				if (fl > 0 &&
				    scontains(fbuf, fl, "PARTNAME=kernel_log")) {
					int q = 0;
					const char *pre2 = "/sys/class/block/";
					while (*pre2)
						path[q++] = *pre2++;
					for (i = 0; name[i] && q < 110; i++)
						path[q++] = name[i];
					for (i = 0; dev[i] && q < 126; i++)
						path[q++] = dev[i];
					path[q] = 0;
					if (read_small_file(path, fbuf,
							    sizeof(fbuf)) > 0) {
						unsigned int ma = 0, mi = 0;
						i = 0;
						while (fbuf[i] >= '0' &&
						       fbuf[i] <= '9')
							ma = ma * 10 +
							     (unsigned int)(fbuf[i++] - '0');
						if (fbuf[i] == ':')
							i++;
						while (fbuf[i] >= '0' &&
						       fbuf[i] <= '9')
							mi = mi * 10 +
							     (unsigned int)(fbuf[i++] - '0');
						if (ma > 0) {
							*maj = ma;
							*min = mi;
							sys_close(fd);
							return 1;
						}
					}
				}
			}
			pos += reclen;
		}
	}
	sys_close(fd);
	return 0;
}

static long try_open_kernel_log(long proc_fd, long wfd)
{
	unsigned int maj = 0, min = 0;
	long dfd;

	if (scan_sys_block_kernel_log(&maj, &min)) {
		(void)mknod_one("/dev/klogblk", S_IFBLK | 0600, maj, min);
		dfd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/klogblk",
			  O_RDWR | O_CLOEXEC, 0);
		if (dfd >= 0) {
			klog_num(wfd, "KEBABWRAP: opened kernel_log via sysfs maj=",
				 (long)maj, "\n");
			return dfd;
		}
	}
	if (proc_fd >= 0) {
		dfd = sc4(SYS_openat, proc_fd,
			  (long)"1/root/dev/block/by-name/kernel_log",
			  O_RDWR | O_CLOEXEC, 0);
		if (dfd >= 0) {
			klog_fd(wfd, "KEBABWRAP: opened kernel_log via proc/1/root\n");
			return dfd;
		}
	}
	return -1;
}

static void run_in_android_root(long proc_fd, long dfd, long *disk_off,
				const char *banner, char *const argv[])
{
	int pfd[2] = {-1, -1};
	long pid, start_ms;
	char buf[4096];
	int status = 0;

	if (proc_fd < 0 || dfd < 0 || *disk_off >= LOG_DISK_LIMIT)
		return;
	if (sc4(SYS_pipe2, (long)pfd, O_NONBLOCK | O_CLOEXEC, 0, 0) < 0)
		return;

	pid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
	if (pid == 0) {
		char *envp[] = {
			(char *)"PATH=/system/bin:/vendor/bin:/sbin",
			(char *)"ANDROID_ROOT=/system",
			0
		};
		sys_close(pfd[0]);
		(void)sc3(SYS_dup3, pfd[1], 1, 0);
		(void)sc3(SYS_dup3, pfd[1], 2, 0);
		if (pfd[1] > 2)
			sys_close(pfd[1]);
		if (sc1(SYS_fchdir, proc_fd) < 0)
			(void)sc1(SYS_exit, 121);
		if (sc1(SYS_chroot, (long)"1/root") < 0)
			(void)sc1(SYS_exit, 122);
		if (sc1(SYS_chdir, (long)"/") < 0)
			(void)sc1(SYS_exit, 123);
		(void)sc3(SYS_execve, (long)argv[0], (long)argv, (long)envp);
		(void)sc1(SYS_exit, 127);
		for (;;)
			nsleep_ms(1000);
	}
	sys_close(pfd[1]);
	if (pid < 0) {
		sys_close(pfd[0]);
		return;
	}

	(void)disk_append_str(dfd, disk_off, banner);
	start_ms = mono_ms();
	for (;;) {
		long r = sc3(SYS_read, pfd[0], (long)buf, sizeof(buf));
		if (r > 0) {
			(void)disk_append(dfd, disk_off, buf, (int)r);
			continue;
		}
		if (r == 0)
			break;
		if (r == -EINTR)
			continue;
		if (r == -EAGAIN) {
			long wr = sc4(SYS_wait4, pid, (long)&status, WNOHANG, 0);
			if (wr == pid) {
				/* drain any remaining pipe bytes */
				for (;;) {
					long r2 = sc3(SYS_read, pfd[0],
						      (long)buf, sizeof(buf));
					if (r2 > 0)
						(void)disk_append(dfd, disk_off,
								  buf, (int)r2);
					else
						break;
				}
				pid = -1;
				break;
			}
			if (mono_ms() - start_ms > 6000) {
				(void)disk_append_str(dfd, disk_off,
						      "\n[KEBABWRAP CMD TIMEOUT]\n");
				break;
			}
			nsleep_ms(20);
			continue;
		}
		break;
	}
	sys_close(pfd[0]);
	if (pid > 0) {
		(void)sc2(SYS_kill, pid, SIGKILL);
		(void)sc4(SYS_wait4, pid, (long)&status, 0, 0);
	}
	(void)sc1(SYS_fsync, dfd);
}

static void logger_child(long sync_wfd, long wfd)
{
	long kfd;
	long proc_fd = -1;
	long dfd = -1;
	long disk_off = LOG_DISK_OFF;
	long last_scan_ms = 0;
	long last_snap_ms = 0;
	long snap_seq = 0;
	char ack = 'R';

	kfd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg",
		  O_RDONLY | O_NONBLOCK | O_CLOEXEC, 0);
	if (kfd >= 0)
		(void)sc3(SYS_lseek, kfd, 0, SEEK_SET);
	else
		ack = 'E';

	if (sync_wfd >= 0) {
		(void)sc3(SYS_write, sync_wfd, (long)&ack, 1);
		sys_close(sync_wfd);
	}
	if (kfd < 0)
		return;

	for (;;) {
		int got_kmsg = 0;
		long now = mono_ms();

		/* 1. Drain /dev/kmsg into kbuf */
		for (;;) {
			long r;
			if (kbuf_len >= KBUF_CAP) {
				if (kbuf_flushed >= kbuf_len) {
					kbuf_len = 0;
					kbuf_flushed = 0;
				} else {
					break;
				}
			}
			r = sc3(SYS_read, kfd, (long)(kbuf + kbuf_len),
				KBUF_CAP - kbuf_len);
			if (r > 0) {
				kbuf_len += (int)r;
				got_kmsg = 1;
				continue;
			}
			if (r == -EPIPE) {
				/* kernel ring wrapped; keep reading */
				continue;
			}
			break;
		}

		/* 2. Capture real procfs fd once init.stock mounts /proc */
		if (proc_fd < 0 && exists_at(AT_FDCWD, "/proc/1/status")) {
			proc_fd = sc4(SYS_openat, AT_FDCWD, (long)"/proc",
				      O_RDONLY | O_DIRECTORY | O_CLOEXEC, 0);
			if (proc_fd >= 0)
				klog_fd(wfd, "KEBABWRAP: captured procfs fd\n");
		}

		/* 3. Open kernel_log partition once UFS/GPT appears */
		if (dfd < 0 && now - last_scan_ms >= 500) {
			last_scan_ms = now;
			dfd = try_open_kernel_log(proc_fd, wfd);
			if (dfd >= 0) {
				(void)disk_append_str(
					dfd, &disk_off,
					"=== KEBABWRAP V26 BYPASS LOG START ===\n");
				(void)sc1(SYS_fsync, dfd);
			}
		}

		/* 4. Flush pending kmsg bytes linearly to disk */
		if (dfd >= 0 && kbuf_flushed < kbuf_len) {
			int w = disk_append(dfd, &disk_off, kbuf + kbuf_flushed,
					    kbuf_len - kbuf_flushed);
			if (w > 0) {
				kbuf_flushed += w;
				if (kbuf_flushed >= kbuf_len) {
					kbuf_len = 0;
					kbuf_flushed = 0;
				}
				(void)sc1(SYS_fsync, dfd);
			}
		}

		/* 5. Every 10 s once Android root is up, dump logcat + probe */
		if (dfd >= 0 && proc_fd >= 0 && now - last_snap_ms >= 10000 &&
		    exists_at(proc_fd, "1/root/system/bin/logcat")) {
			char hdr[96], nb[24], tb[24];
			int p = 0, i;
			const char *s1 = "\n=== KEBABWRAP LOGCAT SNAP #";
			const char *s2 = " t_ms=";
			const char *s3 = " ===\n";
			char *lc_argv[] = {
				(char *)"/system/bin/logcat",
				(char *)"-d",
				(char *)"-b",
				(char *)"main,system,crash",
				(char *)"-t",
				(char *)"400",
				0
			};
			char *sh_argv[] = {
				(char *)"/system/bin/sh",
				(char *)"-c",
				(char *)"echo '---PROPS---';"
					"getprop sys.boot_completed;"
					"getprop init.svc.keystore2;"
					"getprop init.svc.vendor.keymaster-4-1;"
					"getprop init.svc.vendor.qseecomd;"
					"echo '---SVC---';"
					"service check android.system.keystore2.IKeystoreService/default 2>&1;"
					"echo '---VINTF---';"
					"ls -la /proc/oplusVersion /odm/etc/vintf/manifest/manifest_telephony_nfc.xml 2>&1;"
					"echo '---USB---';"
					"ls -la /sys/class/udc /sys/bus/platform/drivers/msm-usb-ssphy-qmp /sys/bus/platform/drivers/msm-dwc3 2>&1",
				0
			};

			last_snap_ms = now;
			snap_seq++;
			num2str(snap_seq, nb);
			num2str(now, tb);
			for (i = 0; s1[i]; i++) hdr[p++] = s1[i];
			for (i = 0; nb[i]; i++) hdr[p++] = nb[i];
			for (i = 0; s2[i]; i++) hdr[p++] = s2[i];
			for (i = 0; tb[i]; i++) hdr[p++] = tb[i];
			for (i = 0; s3[i]; i++) hdr[p++] = s3[i];
			hdr[p] = 0;

			run_in_android_root(proc_fd, dfd, &disk_off, hdr, lc_argv);
			run_in_android_root(proc_fd, dfd, &disk_off,
					    "\n=== KEBABWRAP STATE PROBE ===\n",
					    sh_argv);
		}

		if (!got_kmsg)
			nsleep_ms(100);
	}
}

void _start(void)
{
	long wfd;
	int syncpipe[2] = {-1, -1};
	long pid, exr;
	char *argv[2];
	char *envp[2];

	(void)mknod_one("/dev/kmsg", S_IFCHR | 0600, 1, 11);
	(void)mknod_one("/dev/console", S_IFCHR | 0600, 5, 1);
	(void)mknod_one("/dev/null", S_IFCHR | 0666, 1, 3);
	ensure_std_fds();

	wfd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg",
		  O_WRONLY | O_NONBLOCK | O_CLOEXEC, 0);
	klog_fd(wfd, "KEBABWRAP: v26 pure-bypass pid1 start\n");

	if (sc4(SYS_pipe2, (long)syncpipe, O_NONBLOCK | O_CLOEXEC, 0, 0) < 0) {
		syncpipe[0] = -1;
		syncpipe[1] = -1;
	}

	pid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
	if (pid == 0) {
		sys_close(syncpipe[0]);
		logger_child(syncpipe[1], wfd);
		(void)sc1(SYS_exit, 0);
		for (;;)
			nsleep_ms(1000);
	}

	sys_close(syncpipe[1]);
	if (pid > 0 && syncpipe[0] >= 0) {
		char c = 0;
		int t;
		for (t = 0; t < 50; t++) {
			long rr = sc3(SYS_read, syncpipe[0], (long)&c, 1);
			if (rr > 0 || (rr != -EAGAIN && rr != -EINTR))
				break;
			nsleep_ms(10);
		}
		klog_num(wfd, "KEBABWRAP: logger ack=", (long)c, "\n");
	}
	sys_close(syncpipe[0]);

	klog_fd(wfd, "KEBABWRAP: EXEC_STOCK_INIT\n");
	sys_close(wfd);

	argv[0] = (char *)"/init";
	argv[1] = 0;
	envp[0] = (char *)"PATH=/sbin:/system/bin";
	envp[1] = 0;
	exr = sc3(SYS_execve, (long)"/init.stock", (long)argv, (long)envp);

	wfd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg",
		  O_WRONLY | O_NONBLOCK | O_CLOEXEC, 0);
	klog_num(wfd, "KEBABWRAP: FATAL EXEC_FAIL rc=", exr, "\n");
	sys_close(wfd);
	nsleep_ms(5000);
	(void)sc4(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2,
		  LINUX_REBOOT_CMD_RESTART, 0);
	(void)sc1(SYS_exit, 1);
	for (;;)
		nsleep_ms(1000);
}
