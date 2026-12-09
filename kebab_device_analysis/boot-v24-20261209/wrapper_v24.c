// SPDX-License-Identifier: GPL-2.0-only
/*
 * Generic SM8250 first-stage diagnostic wrapper init (PID 1).
 *
 * Adapted from the Find X3 E4f/r46 wrapper lineage: set up /dev/kmsg,
 * fork a kmsg logger that streams the kernel ring buffer into the
 * crash partition (kernel_log) once it appears, fork the borrowed
 * early-adb helper (fd17 = kmsg writer, fd18 = ready pipe, r46
 * protocol), then perform staged manual loading of the early module
 * cohort with waits/polls and checkpoint logging to /dev/kmsg.
 * Finally it rewrites modules.load without the already-loaded
 * modules and execve("/init.stock") so the stock first-stage init
 * loads the remainder and mounts normally.
 *
 * Diagnostic use only: checkpoints go to the kmsg ring buffer, which
 * oplus_kmsg_wb also dumps to the partition, and the logger streams
 * the same ring to offset 20 MiB of kernel_log as a raw text log.
 */
typedef unsigned long u64;
typedef long s64;

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define O_CREAT 0100
#define O_TRUNC 01000
#define O_NONBLOCK 04000
#define O_CLOEXEC 02000000
#define S_IFCHR 020000
#define S_IFBLK 060000
#define SEEK_SET 0
#define MS_NOEXEC 8

#define SYS_read 63
#define SYS_write 64
#define SYS_openat 56
#define SYS_close 57
#define SYS_fstat 80
#define SYS_lseek 62
#define SYS_getdents64 61
#define SYS_nanosleep 101
#define SYS_mount 40
#define SYS_clone 220
#define SYS_execve 221
#define SYS_exit 93
#define SYS_mknodat 33
#define SYS_dup3 24
#define SYS_fcntl 25
#define SYS_fsync 83
#define SYS_pipe2 59
#define SYS_finit_module 273
#define SYS_reboot_cmd 142

#define SIGCHLD 17
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
#define EEXIST 17
#define EAGAIN 11
#define EINTR 4
#define ENOENT 2

struct timespec { long sec; long nsec; };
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
	asm volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x8) : "memory");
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
	asm volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x8) : "memory");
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
static int sccmp(const char *a, const char *b)
{
	while (*a && *a == *b) {
		a++;
		b++;
	}
	return (unsigned char)*a - (unsigned char)*b;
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
	int i = 0, j;
	unsigned long u;
	char t[24];
	if (v < 0) {
		b[i++] = '-';
		u = (unsigned long)(-v);
	} else {
		u = (unsigned long)v;
	}
	j = 0;
	if (!u)
		t[j++] = '0';
	while (u) {
		t[j++] = '0' + (u % 10);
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
	sc2(SYS_nanosleep, (long)&ts, 0);
}
static long write_all(long fd, const char *buf, int len)
{
	int off = 0;
	while (off < len) {
		long r = sc3(SYS_write, fd, (long)(buf + off), len - off);
		if (r < 0)
			return r;
		off += (int)r;
	}
	return off;
}
static long sys_close(long fd)
{
	if (fd >= 0)
		return sc1(SYS_close, fd);
	return 0;
}
static int exists(const char *p)
{
	long fd = sc4(SYS_openat, AT_FDCWD, (long)p, O_RDONLY, 0);
	if (fd < 0)
		return 0;
	sys_close(fd);
	return 1;
}
static int read_file(const char *path, char *buf, int cap)
{
	long fd = sc4(SYS_openat, AT_FDCWD, (long)path, O_RDONLY | O_NONBLOCK, 0);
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

static long kmsg_wfd = -1;

static void klog(const char *s)
{
	if (kmsg_wfd >= 0) {
		write_all(kmsg_wfd, s, slen(s));
		return;
	}
	{
		long fd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg", O_WRONLY, 0);
		if (fd >= 0) {
			write_all(fd, s, slen(s));
			sys_close(fd);
		}
	}
}
static void klog2(const char *a, const char *b)
{
	klog(a);
	klog(b);
}
static void klog3(const char *a, long v, const char *b)
{
	char nb[24];
	num2str(v, nb);
	klog(a);
	klog(nb);
	klog(b);
}

/* ---- kmsg logger child: stream ring buffer to kernel_log @20MiB ---- */
#define LOG_BUF_CAP (8 * 1024 * 1024)
#define LOG_DISK_OFF (20LL * 1024 * 1024)
static char logbuf[LOG_BUF_CAP];
static int log_total;

static int scan_kernel_log(unsigned int *maj, unsigned int *min)
{
	static char buf[8192];
	long fd = sc4(SYS_openat, AT_FDCWD, (long)"/sys/class/block", O_RDONLY, 0);
	long n;
	long pos = 0;
	if (fd < 0)
		return 0;
	n = sc3(SYS_read, fd, (long)buf, sizeof(buf) - 1);
	sys_close(fd);
	if (n <= 0)
		return 0;
	buf[n] = 0;
	/* getdents64 records: ino(8) off(8) reclen(2) type(1) name... */
	while (pos + 19 < n) {
		unsigned short reclen = (unsigned short)((unsigned char)buf[pos + 16] |
						((unsigned char)buf[pos + 17] << 8));
		char *name = buf + pos + 19;
		char path[128], fbuf[256];
		int p = 0, fl;
		if (reclen < 20 || pos + reclen > n)
			break;
		if (name[0] && name[0] != '.') {
			const char *pre = "/sys/class/block/";
			while (*pre)
				path[p++] = *pre++;
			for (int i = 0; name[i] && p < 110; i++)
				path[p++] = name[i];
			/* .../uevent */
			{
				const char *suf = "/uevent";
				int i;
				for (i = 0; suf[i] && p < 120; i++)
					path[p++] = suf[i];
			}
			path[p] = 0;
			fl = read_file(path, fbuf, sizeof(fbuf));
			if (fl > 0 && scontains(fbuf, fl, "PARTNAME=kernel_log")) {
				char dpath[128];
				int q = 0;
				const char *pre2 = "/sys/class/block/";
				while (*pre2)
					dpath[q++] = *pre2++;
				for (int i = 0; name[i] && q < 110; i++)
					dpath[q++] = name[i];
				{
					const char *suf2 = "/dev";
					int i;
					for (i = 0; suf2[i] && q < 120; i++)
						dpath[q++] = suf2[i];
				}
				dpath[q] = 0;
				if (read_file(dpath, fbuf, sizeof(fbuf)) > 0) {
					unsigned int ma = 0, mi = 0;
					int i = 0;
					while (fbuf[i] >= '0' && fbuf[i] <= '9')
						ma = ma * 10 + (fbuf[i++] - '0');
					if (fbuf[i] == ':')
						i++;
					while (fbuf[i] >= '0' && fbuf[i] <= '9')
						mi = mi * 10 + (fbuf[i++] - '0');
					*maj = ma;
					*min = mi;
					return 1;
				}
			}
		}
		pos += reclen;
	}
	return 0;
}

static unsigned long encode_dev(unsigned int maj, unsigned int min)
{
	return ((maj & 0xfffff000UL) << 32) | ((maj & 0xfffUL) << 8) |
	       ((min & 0xfffff000UL) << 12) | (min & 0xffUL);
}

/*
 * Periodically dump logcat (main,system,crash) into the same
 * sequential partition stream so userspace HAL/keystore failures
 * that never reach kmsg are captured in kernel_log for REC pull.
 */
static int logcat_dump(long dfd, int *written_io)
{
	int pfd[2] = {-1, -1};
	long pr = sc4(SYS_pipe2, (long)pfd, O_CLOEXEC, 0, 0);
	long pid;
	char buf[4096];
	int total = 0;

	if (pr < 0)
		return 0;
	pid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
	if (pid == 0) {
		char *argv[] = {(char *)"/system/bin/logcat", (char *)"-d",
				(char *)"-b", (char *)"main,system,crash",
				(char *)"-t", (char *)"400", 0};
		char *envp[] = {0};
		sys_close(pfd[0]);
		(void)sc3(SYS_dup3, pfd[1], 1, 0);
		(void)sc3(SYS_dup3, pfd[1], 2, 0);
		if (pfd[1] > 2)
			sys_close(pfd[1]);
		(void)sc3(SYS_execve, (long)"/system/bin/logcat",
			  (long)argv, (long)envp);
		(void)sc1(SYS_exit, 127);
		for (;;)
			nsleep_ms(1000);
	}
	if (pid < 0) {
		sys_close(pfd[0]);
		sys_close(pfd[1]);
		return 0;
	}
	sys_close(pfd[1]);
	for (;;) {
		long r = sc3(SYS_read, pfd[0], (long)buf, sizeof(buf));
		if (r > 0) {
			long off = LOG_DISK_OFF + *written_io;
			long w;
			(void)sc3(SYS_lseek, dfd, off, SEEK_SET);
			w = sc3(SYS_write, dfd, (long)buf, (int)r);
			if (w > 0) {
				*written_io += (int)w;
				total += (int)w;
			}
		} else if (r == 0) {
			break;
		} else if (r == -EINTR) {
			continue;
		} else {
			break;
		}
	}
	sys_close(pfd[0]);
	(void)sc1(SYS_fsync, dfd);
	return total;
}

static void logger_child(void)
{
	long kfd;
	long dfd = -1;
	int written = 0;
	long scans = 0;
	long idle_loops = 0;

	kfd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg",
		  O_RDONLY | O_NONBLOCK | O_CLOEXEC, 0);
	if (kfd < 0)
		return;
	(void)sc3(SYS_lseek, kfd, 0, SEEK_SET);
	for (;;) {
		int got = 0;
		if (log_total < LOG_BUF_CAP) {
			long r = sc3(SYS_read, kfd, (long)(logbuf + log_total),
				     LOG_BUF_CAP - log_total);
			if (r > 0) {
				log_total += (int)r;
				got = 1;
			}
		}
		if (dfd < 0) {
			if (scans++ % 5 == 0) {
				unsigned int maj = 0, min = 0;
				if (scan_kernel_log(&maj, &min)) {
					long mr = sc4(SYS_mknodat, AT_FDCWD,
						      (long)"/dev/klogblk",
						      S_IFBLK | 0600,
						      (long)encode_dev(maj, min));
					(void)mr;
					dfd = sc4(SYS_openat, AT_FDCWD,
						  (long)"/dev/klogblk", O_RDWR, 0);
					if (dfd >= 0)
						klog("KEBABWRAP: logger opened kernel_log\n");
				}
			}
		} else if (log_total > written) {
			long off = LOG_DISK_OFF + written;
			int chunk = log_total - written;
			long r;
			(void)sc3(SYS_lseek, dfd, off, SEEK_SET);
			r = sc3(SYS_write, dfd, (long)(logbuf + written), chunk);
			if (r > 0) {
				written += (int)r;
				(void)sc1(SYS_fsync, dfd);
			}
		}
		if (!got) {
			nsleep_ms(100);
			if (dfd >= 0 && ++idle_loops > 150) {
				idle_loops = 0;
				if (exists("/system/bin/logcat")) {
					const char *mark =
						"\n=== KEBABWRAP LOGCAT DUMP ===\n";
					long mw;
					(void)sc3(SYS_lseek, dfd,
						  LOG_DISK_OFF + written,
						  SEEK_SET);
					mw = sc3(SYS_write, dfd, (long)mark,
						 slen(mark));
					if (mw > 0)
						written += (int)mw;
					(void)logcat_dump(dfd, &written);
				}
			}
		} else {
			idle_loops = 0;
		}
	}
}

/* ---- staged module loading ---- */
static long loadmod(const char *name)
{
	char path[96];
	int p = 0;
	const char *pre = "/lib/modules/5.15/";
	long fd, r;
	while (*pre)
		path[p++] = *pre++;
	for (int i = 0; name[i] && p < 90; i++)
		path[p++] = name[i];
	path[p] = 0;
	fd = sc4(SYS_openat, AT_FDCWD, (long)path, O_RDONLY, 0);
	if (fd < 0) {
		klog3("KEBABWRAP: load ", -2, " openfail\n");
		klog2("KEBABWRAP:   path=", path);
		klog("\n");
		return -2;
	}
	r = sc3(SYS_finit_module, fd, 0, 0);
	sys_close(fd);
	klog3("KEBABWRAP: load ", r, " ");
	klog2(name, "\n");
	return r;
}

static void wait_bound(const char *path, int tries, const char *label)
{
	int i;
	for (i = 0; i < tries; i++) {
		if (exists(path)) {
			klog3("KEBABWRAP: bound ", i * 100, "ms ");
			klog2(label, "\n");
			return;
		}
		nsleep_ms(100);
	}
	klog2("KEBABWRAP: TIMEOUT-WAIT ", label);
	klog("\n");
}

/* modules loaded manually by this wrapper (must match load sequence) */
static const char *manual_mods[] = {
	"oplus_kmsg_wb.ko", "fx3e5d8_observer.ko", "qcom_ipc_logging.ko",
	"regmap-spmi.ko", "spmi-pmic-arb.ko", "qti-regmap-debugfs.ko",
	"qcom-spmi-pmic.ko", "rtc-pm8xxx.ko", "qcom-vadc-common.ko",
	"qcom-spmi-adc5.ko", "pinctrl-spmi-gpio.ko", "qcom_hwspinlock.ko",
	"smem.ko", "cmd-db.ko", "qcom_rpmh.ko", "clk-rpmh.ko",
	"gdsc-regulator.ko", "rpmh-regulator.ko", "clk-qcom.ko",
	"qcom-scm.ko", "secure_buffer.ko", "iommu-logger.ko",
	"qcom_iommu_util.ko", "arm_smmu.ko", "gcc-sm8250.ko",
	"device_info.ko", "minidump.ko", "crypto-qti-tz.ko",
	"crypto-qti-common.ko", "ufshcd-crypto-qti.ko", "phy-qcom-ufs.ko",
	"phy-qcom-ufs-qmp-v4.ko", "phy-qcom-ufs-qmp-v4-kona.ko",
	"ufs_qcom.ko",
	"icc-debug.ko", "icc-bcm-voter.ko", "icc-rpmh.ko",
	"qnoc-qos.ko", "qnoc-kona.ko", "pinctrl-msm.ko", "pinctrl-kona.ko",
	"phy-msm-snps-hs.ko", "usbpd.ko", "qpnp-pdphy.ko",
	"phy-msm-ssusb-qmp.ko", "phy-generic.ko", "redriver.ko", "eud.ko",
	"dwc3-msm.ko", "socinfo.ko",
};
#define N_MANUAL ((int)(sizeof(manual_mods) / sizeof(manual_mods[0])))
/* qcom-pdc.ko is loaded in a child process (see _start) */
static int is_manual(const char *line, int len)
{
	int i;
	for (i = 0; i < N_MANUAL; i++) {
		const char *m = manual_mods[i];
		int ml = slen(m), j;
		if (ml != len)
			continue;
		for (j = 0; j < len; j++)
			if (line[j] != m[j])
				break;
		if (j == len)
			return 1;
	}
	if (len == 12) {
		const char *m = "qcom-pdc.ko";
		int j;
		for (j = 0; j < len; j++)
			if (line[j] != m[j])
				break;
		if (j == len)
			return 1;
	}
	return 0;
}

static void rewrite_modules_load(void)
{
	static char content[16384];
	static char out[16384];
	int n = read_file("/lib/modules/5.15/modules.load", content, sizeof(content));
	int p = 0, kept = 0, i = 0;
	long fd;
	if (n < 0) {
		klog("KEBABWRAP: modules.load rewrite skipped (read fail)\n");
		return;
	}
	while (i < n) {
		int j = i, len;
		while (j < n && content[j] != '\n')
			j++;
		len = j - i;
		/* trim trailing CR/spaces */
		while (len > 0 && (content[i + len - 1] == '\r' ||
				   content[i + len - 1] == ' ' ||
				   content[i + len - 1] == '\t'))
			len--;
		if (len > 0 && !is_manual(content + i, len)) {
			int t;
			for (t = 0; t < len && p < (int)sizeof(out) - 1; t++)
				out[p++] = content[i + t];
			if (p < (int)sizeof(out) - 1)
				out[p++] = '\n';
			kept++;
		}
		i = j + 1;
	}
	out[p] = 0;
	fd = sc4(SYS_openat, AT_FDCWD, (long)"/lib/modules/5.15/modules.load",
		 O_WRONLY | O_TRUNC, 0);
	if (fd < 0) {
		klog3("KEBABWRAP: modules.load rewrite openfail rc=", fd, "\n");
		return;
	}
	write_all(fd, out, p);
	sys_close(fd);
	klog3("KEBABWRAP: modules.load rewritten remaining=", kept, "\n");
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

static void ensure_std_fds(void)
{
	int i;
	for (i = 0; i < 3; i++) {
		struct kernel_stat st;
		long r = sc2(SYS_fstat, i, (long)&st);
		if (r < 0) {
			long fd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/null",
				      O_RDWR, 0);
			if (fd >= 0 && fd != i) {
				(void)sc3(SYS_dup3, fd, i, 0);
				sys_close(fd);
			}
		}
	}
}

/*
 * Stop-point readout: after reaching a bisect stop, warm-reboot.
 * ABL drops to fastboot (USB QUSB_BULK on the host) after repeated
 * failed attempts, so "fastboot appears" = stop reached, while
 * "stuck on logo forever" = hung inside a load before the stop.
 */
static void stop_reboot_loop(void)
{
	for (;;) {
		nsleep_ms(15000);
		(void)sc4(SYS_reboot_cmd, LINUX_REBOOT_MAGIC1,
			  LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART, 0);
	}
}

static void fatal_reboot(const char *ev, long err)
{
	klog3("KEBABWRAP: FATAL ", err, " ");
	klog2(ev, "\n");
	for (;;) {
		nsleep_ms(5000);
		(void)sc4(SYS_reboot_cmd, LINUX_REBOOT_MAGIC1,
			  LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART, 0);
	}
}

void _start(void)
{
	long pid;
	int i;
	char *argv[2];
	char *envp[2];

	(void)mknod_one("/dev/kmsg", S_IFCHR | 0600, 1, 11);
	(void)mknod_one("/dev/console", S_IFCHR | 0600, 5, 1);
	(void)mknod_one("/dev/null", S_IFCHR | 0666, 1, 3);
	ensure_std_fds();

	kmsg_wfd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg",
		       O_WRONLY | O_NONBLOCK, 0);
	klog("KEBABWRAP: wrapper alive\n");

	(void)sc5(SYS_mount, (long)"proc", (long)"/proc", (long)"proc", 0, 0);
	(void)sc5(SYS_mount, (long)"sysfs", (long)"/sys", (long)"sysfs", 0, 0);

	/* logger child: streams kmsg ring to kernel_log once it appears */
	pid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
	if (pid == 0) {
		logger_child();
		(void)sc1(SYS_exit, 0);
		for (;;)
			nsleep_ms(1000);
	}
	klog3("KEBABWRAP: logger fork pid=", pid, "\n");
	nsleep_ms(50);

	/* do not panic on a single driver oops during the staged loads */
	{
		long fd = sc4(SYS_openat, AT_FDCWD,
			      (long)"/proc/sys/kernel/panic_on_oops",
			      O_WRONLY, 0);
		if (fd >= 0) {
			write_all(fd, "0", 1);
			sys_close(fd);
		}
	}

#ifdef KEBABWRAP_MINIMAL
	/*
	 * Bisect build: prove the kernel reaches PID1 at all. If this
	 * build stays alive (device does not drop to fastboot), the
	 * failure is inside the staged loads / stock phase; if it still
	 * resets to fastboot quickly, the failure is pre-PID1
	 * (built-in kernel path, DT, or cmdline).
	 */
	klog("KEBABWRAP: MINIMAL STOP-HERE pid1 alive, no module loads\n");
	stop_reboot_loop();
#endif

	/*
	 * Staged manual loads, in donor modules.load order, with the
	 * special handling learned on Find X3 (E2c era):
	 *  - qcom-pdc.ko loaded in a child, parent waits 6 s
	 *  - after ufs_qcom.ko, poll for the UFS host driver link
	 *  - after the ICC/NoC cohort, poll for the apps-SMMU link
	 *  - then pinctrl-msm.ko
	 * manual_mods[] above is the flat list minus pdc/icc/pinctrl
	 * segments handled inline below; keep the two in sync.
	 */
	/* segment A: up to gcc-sm8250.ko (indices 0..24 of manual_mods) */
	for (i = 0; manual_mods[i] && sccmp(manual_mods[i], "gcc-sm8250.ko"); i++)
		(void)loadmod(manual_mods[i]);
	if (manual_mods[i])
		(void)loadmod(manual_mods[i++]);

#ifdef KEBABWRAP_STOP_AFTER_GCC
	klog("KEBABWRAP: STOP-AFTER-GCC pid1 alive\n");
	stop_reboot_loop();
#endif

	/* PDC in a child process, then settle wait (E2c pattern) */
	{
		long ppid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
		if (ppid == 0) {
			(void)loadmod("qcom-pdc.ko");
			for (;;)
				nsleep_ms(1000);
		}
		klog3("KEBABWRAP: pdc child pid=", ppid, " settling 6s\n");
		for (i = 0; i < 6; i++)
			nsleep_ms(1000);
		if (exists("/sys/bus/platform/devices/b220000.interrupt-controller/driver"))
			klog("KEBABWRAP: pdc BOUND\n");
		else
			klog("KEBABWRAP: pdc not-bound\n");
	}

#ifdef KEBABWRAP_STOP_AFTER_PDC
	klog("KEBABWRAP: STOP-AFTER-PDC pid1 alive\n");
	stop_reboot_loop();
#endif

	/* segment B1: device_info .. ufshcd-crypto-qti.ko */
	for (; manual_mods[i] && sccmp(manual_mods[i], "phy-qcom-ufs.ko"); i++)
		(void)loadmod(manual_mods[i]);

#ifdef KEBABWRAP_STOP_AFTER_CRYPTO
	klog("KEBABWRAP: STOP-AFTER-CRYPTO pid1 alive\n");
	stop_reboot_loop();
#endif

	/* segment B2: phy cohort */
	(void)loadmod(manual_mods[i++]); /* phy-qcom-ufs.ko */

#ifdef KEBABWRAP_STOP_AFTER_PHY1
	klog("KEBABWRAP: STOP-AFTER-PHY1 pid1 alive\n");
	stop_reboot_loop();
#endif

	(void)loadmod(manual_mods[i++]); /* phy-qcom-ufs-qmp-v4.ko */

#ifdef KEBABWRAP_STOP_AFTER_PHY2
	klog("KEBABWRAP: STOP-AFTER-PHY2 pid1 alive\n");
	stop_reboot_loop();
#endif

	(void)loadmod(manual_mods[i++]); /* phy-qcom-ufs-qmp-v4-kona.ko */

#ifdef KEBABWRAP_STOP_AFTER_PHY
	klog("KEBABWRAP: STOP-AFTER-PHY pid1 alive\n");
	stop_reboot_loop();
#endif

	/*
	 * Deps-first order (v17 test): ICC/NoC and pinctrl before
	 * ufs_qcom so its probe can complete synchronously instead
	 * of deferring; if it binds, the crash partition opens and
	 * oplus_kmsg_wb dumps the whole ring buffer.
	 */
	(void)loadmod("socinfo.ko");
	(void)loadmod("icc-debug.ko");
	(void)loadmod("icc-bcm-voter.ko");
	(void)loadmod("icc-rpmh.ko");

#ifdef KEBABWRAP_STOP_AFTER_ICCRPMH
	klog("KEBABWRAP: STOP-AFTER-ICCRPMH pid1 alive\n");
	stop_reboot_loop();
#endif

	(void)loadmod("qnoc-qos.ko");
	(void)loadmod("qnoc-kona.ko");

	if (exists("/sys/bus/platform/devices/15000000.apps-smmu/driver"))
		klog("KEBABWRAP: apps-smmu BOUND\n");
	else if (exists("/sys/bus/platform/drivers/arm-smmu/15000000.apps-smmu"))
		klog("KEBABWRAP: apps-smmu BOUND (driver dir)\n");
	else
		klog("KEBABWRAP: apps-smmu not-bound (continuing)\n");

#ifdef KEBABWRAP_STOP_AFTER_ICC
	klog("KEBABWRAP: STOP-AFTER-ICC pid1 alive\n");
	stop_reboot_loop();
#endif

	(void)loadmod("pinctrl-msm.ko");
	(void)loadmod("pinctrl-kona.ko");

	(void)loadmod("ufs_qcom.ko");

#ifdef KEBABWRAP_STOP_AFTER_UFSLOAD
	klog("KEBABWRAP: STOP-AFTER-UFSLOAD pid1 alive\n");
	stop_reboot_loop();
#endif

	wait_bound("/sys/bus/platform/devices/1d84000.ufshc/driver", 300,
		   "ufshc host driver");

#ifdef KEBABWRAP_STOP_AFTER_UFS2
	klog("KEBABWRAP: STOP-AFTER-UFS2 pid1 alive\n");
	stop_reboot_loop();
#endif

	/* segment D: USB stack */
	(void)loadmod("phy-msm-snps-hs.ko");
	(void)loadmod("usbpd.ko");
	(void)loadmod("qpnp-pdphy.ko");
	(void)loadmod("phy-msm-ssusb-qmp.ko");
	(void)loadmod("phy-generic.ko");
	(void)loadmod("redriver.ko");
	(void)loadmod("eud.ko");
	(void)loadmod("dwc3-msm.ko");

	klog("KEBABWRAP: staged loads done, rewriting modules.load\n");
	rewrite_modules_load();

	/* early-adb helper (r46 protocol): fd17=kmsg, fd18=ready pipe */
	if (exists("/kebab-early-adb")) {
		int ready[2] = {-1, -1};
		long pr = sc4(SYS_pipe2, (long)ready, O_NONBLOCK | O_CLOEXEC, 0, 0);
		long early = -1;
		if (pr >= 0)
			early = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
		if (early == 0) {
			char *early_argv[] = {(char *)"/kebab-early-adb", 0};
			char *early_env[] = {0};
			long r;
			sys_close(ready[0]);
			r = (kmsg_wfd == 17) ? sc3(SYS_fcntl, 17, 2, 0)
					     : sc3(SYS_dup3, kmsg_wfd, 17, 0);
			if (r >= 0)
				r = (ready[1] == 18)
					? sc3(SYS_fcntl, 18, 2, 0)
					: sc3(SYS_dup3, ready[1], 18, 0);
			if (r >= 0)
				r = sc3(SYS_execve, (long)early_argv[0],
					(long)early_argv, (long)early_env);
			klog3("KEBABWRAP: early-adb execfail rc=", r, "\n");
			(void)sc1(SYS_exit, 127);
			for (;;)
				nsleep_ms(1000);
		}
		klog3("KEBABWRAP: early-adb fork pid=", early, "\n");
		if (ready[1] >= 0)
			sys_close(ready[1]);
		if (early > 0) {
			char ack = 0;
			long result = -EAGAIN;
			int t;
			for (t = 0; t < 50; t++) {
				result = sc3(SYS_read, ready[0], (long)&ack, 1);
				if (result != -EAGAIN && result != -EINTR)
					break;
				nsleep_ms(10);
			}
			klog3("KEBABWRAP: early-adb ack rc=", result, "\n");
		}
		if (ready[0] >= 0)
			sys_close(ready[0]);
	} else {
		klog("KEBABWRAP: no early-adb helper present\n");
	}

#ifdef KEBABWRAP_STOP_AFTER_PINCTRL
	klog("KEBABWRAP: STOP-AFTER-PINCTRL+USB pid1 alive, early-adb forked\n");
	stop_reboot_loop();
#endif

	klog("KEBABWRAP: EXEC_STOCK_INIT\n");
	if (kmsg_wfd >= 0) {
		sys_close(kmsg_wfd);
		kmsg_wfd = -1;
	}

	argv[0] = (char *)"/init";
	argv[1] = 0;
	envp[0] = (char *)"PATH=/sbin:/system/bin";
	envp[1] = 0;
	(void)sc3(SYS_execve, (long)"/init.stock", (long)argv, (long)envp);
	fatal_reboot("EXEC_FAIL", -1);
}
