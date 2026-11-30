/* PID-1 bootstrap: mount guest procfs, apply fd fixture, then exec wrapper. */
typedef unsigned long usize;
typedef long s64;
typedef unsigned long u64;
typedef int s32;

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_TRUNC 01000
#define F_GETFD 1
#define F_SETFD 2
#define FD_CLOEXEC 1
#define F_GETFD 1
#define F_SETFD 2
#define FD_CLOEXEC 1
#define MS_NOSUID 2
#define MS_NODEV 4
#define MS_NOEXEC 8
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
#define SYS_write 64
#define SYS_mount 40
#define SYS_execve 221
#define SYS_exit 93
#define SYS_clock_gettime 113
#define SYS_fcntl 25
#define SYS_clone 220
#define SYS_seccomp 277
#define SYS_ioctl 29
#define SYS_nanosleep 101
#define CLOCK_MONOTONIC 1
#define PR_SET_NO_NEW_PRIVS 38
#define SECCOMP_SET_MODE_FILTER 1
#define SECCOMP_FILTER_FLAG_NEW_LISTENER 8
#define SECCOMP_RET_USER_NOTIF 0x7fc00000U
#define SECCOMP_USER_NOTIF_FLAG_CONTINUE 1
#define SIGCHLD 17
#define EINTR 4
#define EPERM 1
#define EIO 5
#define SECCOMP_IOCTL_NOTIF_RECV 0xc0502100UL
#define SECCOMP_IOCTL_NOTIF_SEND 0xc0182101UL

struct seccomp_data {
	s32 nr;
	unsigned int arch;
	u64 instruction_pointer;
	u64 args[6];
};
struct seccomp_notif {
	u64 id;
	unsigned int pid;
	unsigned int flags;
	struct seccomp_data data;
};
struct seccomp_notif_resp {
	u64 id;
	s64 val;
	s32 error;
	unsigned int flags;
};
struct sock_filter { unsigned short code; unsigned char jt, jf; unsigned int k; };
struct sock_fprog { unsigned short len; struct sock_filter *filter; };
#define BPF_LD_W_ABS 0x20
#define BPF_JMP_JEQ_K 0x15
#define BPF_RET_K 0x06
#define SECCOMP_RET_ALLOW 0x7fff0000U

struct timespec { s64 sec; s64 nsec; };

static inline s64 sc0(s64 n)
{
	register s64 x8 __asm__("x8") = n;
	register s64 x0 __asm__("x0");
	__asm__ volatile("svc #0" : "=r"(x0) : "r"(x8) : "memory");
	return x0;
}

static inline s64 sc1(s64 n, s64 a)
{
	register s64 x8 __asm__("x8") = n;
	register s64 x0 __asm__("x0") = a;
	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8) : "memory");
	return x0;
}

static inline s64 sc3(s64 n, s64 a, s64 b, s64 c)
{
	register s64 x8 __asm__("x8") = n;
	register s64 x0 __asm__("x0") = a;
	register s64 x1 __asm__("x1") = b;
	register s64 x2 __asm__("x2") = c;
	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2) : "memory");
	return x0;
}

static inline s64 sc4(s64 n, s64 a, s64 b, s64 c, s64 d)
{
	register s64 x8 __asm__("x8") = n;
	register s64 x0 __asm__("x0") = a;
	register s64 x1 __asm__("x1") = b;
	register s64 x2 __asm__("x2") = c;
	register s64 x3 __asm__("x3") = d;
	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3) : "memory");
	return x0;
}

static inline s64 sc5(s64 n, s64 a, s64 b, s64 c, s64 d, s64 e)
{
	register s64 x8 __asm__("x8") = n;
	register s64 x0 __asm__("x0") = a;
	register s64 x1 __asm__("x1") = b;
	register s64 x2 __asm__("x2") = c;
	register s64 x3 __asm__("x3") = d;
	register s64 x4 __asm__("x4") = e;
	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4) : "memory");
	return x0;
}

static s64 sleep_ns(s64 ns)
{
	struct timespec req = { ns / 1000000000LL, ns % 1000000000LL };
	return sc3(SYS_nanosleep, (s64)&req, 0, 0);
}

static usize slen(const char *s)
{
	usize n = 0;
	while (s[n]) n++;
	return n;
}

static void say(const char *s)
{
	s64 fd = sc4(SYS_openat, AT_FDCWD, (s64)"/dev/ttyAMA0", O_WRONLY, 0);
	if (fd >= 0) {
		(void)sc3(SYS_write, fd, (s64)s, slen(s));
		(void)sc1(SYS_close, fd);
	}
}

static void save_start_time(void)
{
	struct timespec ts;
	u64 ns;
	s64 fd;
	if (sc3(SYS_clock_gettime, CLOCK_MONOTONIC, (s64)&ts, 0) < 0) return;
	ns = (u64)ts.sec * 1000000000ULL + (u64)ts.nsec;
	fd = sc4(SYS_openat, AT_FDCWD, (s64)"/gate/start-ns", O_WRONLY | O_TRUNC, 0);
	if (fd >= 0) {
		(void)sc3(SYS_write, fd, (s64)&ns, sizeof(ns));
		(void)sc1(SYS_close, fd);
	}
}

static void apply_fd_mode(void)
{
	char mode[16];
	s64 fd = sc4(SYS_openat, AT_FDCWD, (s64)"/gate/fd-mode", O_RDONLY, 0);
	s64 n = -1;
	if (fd >= 0) {
		n = sc3(SYS_read, fd, (s64)mode, sizeof(mode));
		(void)sc1(SYS_close, fd);
	}
	if (n <= 0) return;
	if (mode[0] == 'c') {
		(void)sc1(SYS_close, 0); (void)sc1(SYS_close, 1); (void)sc1(SYS_close, 2);
	} else if (mode[0] == 'p') {
		(void)sc1(SYS_close, 1);
	}
}

static void supervisor_loop(s64 listener, char mode)
{
	for (;;) {
		/* SECCOMP_IOCTL_NOTIF_RECV requires a fully zeroed user buffer
		 * (check_zeroed_user); an uninitialized stack struct returns EINVAL. */
		struct seccomp_notif n = {0};
		struct seccomp_notif_resp resp = {0};
		s64 r = sc3(SYS_ioctl, listener, SECCOMP_IOCTL_NOTIF_RECV, (s64)&n);
		if (r < 0) {
			sleep_ns(100000000LL);
			continue;
		}
		resp.id = n.id;
		resp.val = 0;
		resp.error = 0;
		resp.flags = SECCOMP_USER_NOTIF_FLAG_CONTINUE;
		if (mode == 'd' && n.data.nr == 64 && n.data.args[0] == 5) {
			sleep_ns(1100000000LL);
		} else if (mode == 'x' && n.data.nr == 64 && n.data.args[0] == 5) {
			resp.flags = 0;
			resp.error = -EIO;
		} else if (mode == 'h' && n.data.nr == 25 &&
			   n.data.args[0] == 4 && n.data.args[1] == 4) {
			resp.flags = 0;
			resp.error = -EPERM;
		} else if (mode == 'h' && n.data.nr == 64 && n.data.args[0] == 5) {
			/* Hold the pipe write forever. With failed F_SETFL the PID1
			 * parent remains in a blocking read until the outer VM timeout. */
			continue;
		} else if (mode == 'u' && n.data.nr == 24) {
			resp.flags = 0;
			resp.error = -EPERM;
		} else if (mode == 'c' && n.data.nr == 113) {
			resp.flags = 0;
			resp.error = -EIO;
		} else if (mode == 'c' && n.data.nr == 64 && n.data.args[0] == 5) {
			/* Hold ack while every monotonic clock read fails. */
			continue;
		} else if (mode == 'e' && n.data.nr == 63 &&
			   n.data.args[0] == 4 && n.data.args[2] == 1) {
			resp.flags = 0;
			resp.error = -EINTR;
		}
		(void)sc3(SYS_ioctl, listener, SECCOMP_IOCTL_NOTIF_SEND, (s64)&resp);
	}
}

static char read_ack_mode(void)
{
	char b[24];
	s64 fd = sc4(SYS_openat, AT_FDCWD, (s64)"/gate/ack-mode", O_RDONLY, 0);
	s64 n;
	if (fd < 0) return 'n';
	n = sc3(SYS_read, fd, (s64)b, sizeof(b));
	(void)sc1(SYS_close, fd);
	if (n <= 0) return 'n';
	if (b[0] == 'd' && b[1] == 'e') return 'd'; /* delayed ack */
	if (b[0] == 'd' && b[1] == 'r') return 'x'; /* dropped ack */
	if (b[0] == 'h') return 'h'; /* F_SETFL error + held ack */
	if (b[0] == 'e') return 'e'; /* repeated EINTR on pipe read */
	if (b[0] == 'u') return 'u'; /* dup3 failure */
	if (b[0] == 'c') return 'c'; /* monotonic clock failure + held ack */
	return 'n';
}

static void fill_exec_cloexec_placeholders(void)
{
	int fd;
	for (fd = 0; fd < 3; fd++) {
		if (sc3(SYS_fcntl, fd, F_GETFD, 0) == -9) {
			s64 nfd = sc4(SYS_openat, AT_FDCWD, (s64)"/dev/null", 2, 0);
			if (nfd >= 0 && nfd < 3)
				(void)sc3(SYS_fcntl, nfd, F_SETFD, FD_CLOEXEC);
		}
	}
}

static void install_ack_injector(char mode)
{
	struct sock_filter write_filter[] = {
		{ BPF_LD_W_ABS, 0, 0, 0 },
		{ BPF_JMP_JEQ_K, 0, 3, 64 },
		{ BPF_LD_W_ABS, 0, 0, 16 },
		{ BPF_JMP_JEQ_K, 2, 0, 5 },
		{ BPF_JMP_JEQ_K, 1, 0, 6 },
		{ BPF_RET_K, 0, 0, SECCOMP_RET_ALLOW },
		{ BPF_RET_K, 0, 0, SECCOMP_RET_USER_NOTIF },
	};
	struct sock_filter write_fcntl_filter[] = {
		{ BPF_LD_W_ABS, 0, 0, 0 },
		{ BPF_JMP_JEQ_K, 0, 3, 64 },
		{ BPF_LD_W_ABS, 0, 0, 16 },
		{ BPF_JMP_JEQ_K, 8, 0, 5 },
		{ BPF_JMP_JEQ_K, 7, 0, 6 },
		{ BPF_LD_W_ABS, 0, 0, 0 },
		{ BPF_JMP_JEQ_K, 0, 4, 25 },
		{ BPF_LD_W_ABS, 0, 0, 16 },
		{ BPF_JMP_JEQ_K, 0, 2, 4 },
		{ BPF_LD_W_ABS, 0, 0, 24 },
		{ BPF_JMP_JEQ_K, 1, 0, 4 },
		{ BPF_RET_K, 0, 0, SECCOMP_RET_ALLOW },
		{ BPF_RET_K, 0, 0, SECCOMP_RET_USER_NOTIF },
	};
	struct sock_filter read_filter[] = {
		{ BPF_LD_W_ABS, 0, 0, 0 },
		{ BPF_JMP_JEQ_K, 0, 4, 63 },
		{ BPF_LD_W_ABS, 0, 0, 16 },
		{ BPF_JMP_JEQ_K, 0, 2, 4 },
		{ BPF_LD_W_ABS, 0, 0, 32 },
		{ BPF_JMP_JEQ_K, 1, 0, 1 },
		{ BPF_RET_K, 0, 0, SECCOMP_RET_ALLOW },
		{ BPF_RET_K, 0, 0, SECCOMP_RET_USER_NOTIF },
	};
	struct sock_filter dup3_filter[] = {
		{ BPF_LD_W_ABS, 0, 0, 0 },
		{ BPF_JMP_JEQ_K, 1, 0, 24 },
		{ BPF_RET_K, 0, 0, SECCOMP_RET_ALLOW },
		{ BPF_RET_K, 0, 0, SECCOMP_RET_USER_NOTIF },
	};
	struct sock_filter clock_write_filter[] = {
		{ BPF_LD_W_ABS, 0, 0, 0 },
		{ BPF_JMP_JEQ_K, 0, 3, 64 },
		{ BPF_LD_W_ABS, 0, 0, 16 },
		{ BPF_JMP_JEQ_K, 3, 0, 5 },
		{ BPF_LD_W_ABS, 0, 0, 0 },
		{ BPF_JMP_JEQ_K, 1, 0, 113 },
		{ BPF_RET_K, 0, 0, SECCOMP_RET_ALLOW },
		{ BPF_RET_K, 0, 0, SECCOMP_RET_USER_NOTIF },
	};
	struct sock_fprog prog;
	s64 listener;
	s64 pid;
	if (mode == 'n') return;
	if (mode == 'd' || mode == 'x') {
		prog.len = sizeof(write_filter) / sizeof(write_filter[0]);
		prog.filter = write_filter;
	} else if (mode == 'h') {
		prog.len = sizeof(write_fcntl_filter) / sizeof(write_fcntl_filter[0]);
		prog.filter = write_fcntl_filter;
	} else if (mode == 'u') {
		prog.len = sizeof(dup3_filter) / sizeof(dup3_filter[0]);
		prog.filter = dup3_filter;
	} else if (mode == 'c') {
		prog.len = sizeof(clock_write_filter) / sizeof(clock_write_filter[0]);
		prog.filter = clock_write_filter;
	} else {
		prog.len = sizeof(read_filter) / sizeof(read_filter[0]);
		prog.filter = read_filter;
	}
	/* Keep the listener above fd 2 while preserving deliberately closed
	 * standard descriptors across the bootstrap exec. */
	fill_exec_cloexec_placeholders();
	(void)sc5(167, PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
	listener = sc3(SYS_seccomp, SECCOMP_SET_MODE_FILTER,
		       SECCOMP_FILTER_FLAG_NEW_LISTENER, (s64)&prog);
	if (listener < 0) {
		say("BOOT_INIT_SECCOMP_USER_NOTIF_UNAVAILABLE\n");
		return;
	}
	{
		s64 flags = sc3(SYS_fcntl, listener, F_GETFD, 0);
		if (flags >= 0 && !(flags & FD_CLOEXEC))
			(void)sc3(SYS_fcntl, listener, F_SETFD, flags | FD_CLOEXEC);
	}
	pid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
	if (pid == 0)
		supervisor_loop(listener, mode);
}

void _start(void)
{
	char *argv[2];
	char *envp[2];
	s64 mr;
	char ack_mode;
	/* procfs is an in-guest virtual filesystem, not a host mount. */
	mr = sc5(SYS_mount, (s64)"proc", (s64)"/proc", (s64)"proc",
		 MS_NOSUID | MS_NODEV | MS_NOEXEC, 0);
	if (mr < 0) say("BOOT_INIT_PROC_MOUNT_FAILED\n");
	apply_fd_mode();
	save_start_time();
	ack_mode = read_ack_mode();
	install_ack_injector(ack_mode);
	argv[0] = (char *)"/init";
	argv[1] = 0;
	envp[0] = (char *)"PATH=/sbin:/system/bin";
	envp[1] = 0;
	(void)sc3(SYS_execve, (s64)"/init.wrapper", (s64)argv, (s64)envp);
	say("BOOT_INIT_EXEC_WRAPPER_FAILED\n");
	(void)sc1(SYS_exit, 111);
	for (;;) {}
}
