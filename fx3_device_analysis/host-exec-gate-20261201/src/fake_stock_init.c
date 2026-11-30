/* Freestanding AArch64 /init.stock fixture for the QEMU H0/H1 gate. */
typedef unsigned long usize;
typedef long ssize;
typedef unsigned long u64;
typedef long s64;

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_NONBLOCK 04000
#define O_APPEND 02000
#define CLOCK_MONOTONIC 1
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
#define SYS_write 64
#define SYS_readlinkat 78
#define SYS_fcntl 25
#define SYS_getpid 172
#define SYS_clock_gettime 113
#define SYS_nanosleep 101
#define EINTR 4
#define EBADF 9
#define EAGAIN 11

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

static usize slen(const char *s)
{
	usize n = 0;
	while (s[n]) n++;
	return n;
}

static void put_text(s64 fd, const char *s)
{
	usize left = slen(s);
	while (left) {
		s64 n = sc3(SYS_write, fd, (s64)s, (s64)left);
		if (n == -EINTR) continue;
		if (n <= 0) return;
		s += n;
		left -= (usize)n;
	}
}

static void put_u64(s64 fd, u64 n)
{
	char b[24];
	usize p = sizeof(b);
	do { b[--p] = (char)('0' + (n % 10)); n /= 10; } while (n);
	put_text(fd, "");
	while (p < sizeof(b)) {
		s64 r = sc3(SYS_write, fd, (s64)&b[p], (s64)(sizeof(b) - p));
		if (r == -EINTR) continue;
		if (r <= 0) return;
		p += (usize)r;
	}
}

static s64 open_path(const char *p, s64 flags)
{
	return sc4(SYS_openat, AT_FDCWD, (s64)p, flags, 0);
}

static s64 read_start_ns(void)
{
	u64 n = 0;
	s64 fd = open_path("/gate/start-ns", O_RDONLY);
	if (fd < 0) return -1;
	s64 r = sc3(SYS_read, fd, (s64)&n, sizeof(n));
	sc1(SYS_close, fd);
	return r == sizeof(n) ? (s64)n : -1;
}

static void append_text(char *b, usize *p, const char *s)
{
	while (*s) b[(*p)++] = *s++;
}

static void append_u64(char *b, usize *p, u64 n)
{
	char tmp[24];
	usize q = sizeof(tmp);
	do { tmp[--q] = (char)('0' + (n % 10)); n /= 10; } while (n);
	while (q < sizeof(tmp)) b[(*p)++] = tmp[q++];
}

static void read_fd_target(char *out, usize *pos, int fd)
{
	char path[32] = "/proc/self/fd/0";
	char target[128];
	path[14] = (char)('0' + fd);
	path[15] = 0;
	s64 n = sc4(SYS_readlinkat, AT_FDCWD, (s64)path, (s64)target,
		    sizeof(target) - 1);
	if (n < 0 || n >= (s64)sizeof(target)) {
		append_text(out, pos, "<unavailable>");
		return;
	}
	target[n] = 0;
	append_text(out, pos, target);
}

static usize report_fd_state(char *out)
{
	int good = 1;
	int fd;
	usize pos = 0;
	append_text(out, &pos, "FD_MAP");
	for (fd = 0; fd < 3; fd++) {
		append_text(out, &pos, " ");
		append_text(out, &pos, fd == 0 ? "0=" : fd == 1 ? "1=" : "2=");
		read_fd_target(out, &pos, fd);
	}
	append_text(out, &pos, "\nFD_LEAKS");
	for (fd = 3; fd < 64; fd++) {
		s64 r = sc3(SYS_fcntl, fd, 1, 0);
		if (r != -EBADF) {
			good = 0;
			append_text(out, &pos, " ");
			append_u64(out, &pos, (u64)fd);
		}
	}
	if (good) append_text(out, &pos, " none");
	append_text(out, &pos, "\nFD_ASSERT=");
	/* Readlink outputs are printed above; target equality is independently
	 * checked here without relying on path formatting or a libc stat layout. */
	for (fd = 0; fd < 3; fd++) {
		char path[32] = "/proc/self/fd/0";
		char target[32];
			path[14] = (char)('0' + fd);
			path[15] = 0;
		s64 n = sc4(SYS_readlinkat, AT_FDCWD, (s64)path, (s64)target,
			    sizeof(target) - 1);
		if (n != 9) good = 0;
		else {
			const char *want = "/dev/null";
			int j;
			for (j = 0; j < 9; j++) if (target[j] != want[j]) good = 0;
		}
	}
	append_text(out, &pos, good ? "PASS\n" : "FAIL\n");
	out[pos] = 0;
	return pos;
}

static void echo_kmsg(s64 out)
{
	char b[512];
	s64 fd = open_path("/dev/kmsg", O_RDONLY | O_NONBLOCK);
	if (fd < 0) {
		put_text(out, "KMSG_CAPTURE=unavailable\n");
		return;
	}
	put_text(out, "KMSG_CAPTURE_BEGIN\n");
	for (;;) {
		s64 n = sc3(SYS_read, fd, (s64)b, sizeof(b));
		if (n == -EINTR) continue;
		if (n == -EAGAIN) break;
		if (n <= 0) break;
		usize p = 0;
		while (p < (usize)n) {
			s64 w = sc3(SYS_write, out, (s64)(b + p), n - (s64)p);
			if (w == -EINTR) continue;
			if (w <= 0) break;
			p += (usize)w;
		}
	}
	put_text(out, "\nKMSG_CAPTURE_END\n");
	sc1(SYS_close, fd);
}

void _start(void)
{
	struct timespec now;
	char fd_report[1024];
	usize fd_report_len = report_fd_state(fd_report);
	s64 out;
	s64 pid = sc0(SYS_getpid);
	s64 start = read_start_ns();
	s64 dt = -1;
	if (sc3(SYS_clock_gettime, CLOCK_MONOTONIC, (s64)&now, 0) == 0 && start >= 0)
		dt = (now.sec * 1000000000LL + now.nsec) - start;
	out = open_path("/dev/ttyAMA0", O_WRONLY);

	if (out >= 0) {
		put_text(out, "FX3H0_FAKE_INIT_ENTER token=FX3H0_EXEC_TOKEN_20261201 PID=");
		put_u64(out, (u64)pid);
		put_text(out, "\nEXEC_DELTA_NS=");
		if (dt < 0) put_text(out, "unknown\n");
		else { put_u64(out, (u64)dt); put_text(out, "\n"); }
		(void)sc3(SYS_write, out, (s64)fd_report, (s64)fd_report_len);
	}

	s64 km = open_path("/dev/kmsg", O_WRONLY | O_APPEND);
	if (km >= 0) {
		put_text(km, "FX3H0_EXEC_TOKEN_20261201\n");
		sc1(SYS_close, km);
	}
	if (out >= 0) echo_kmsg(out);
	if (out >= 0) {
		put_text(out, "FAKE_INIT_SLEEPING\n");
		sc1(SYS_close, out);
	}
	for (;;) {
		struct timespec delay = { 60, 0 };
		sc3(SYS_nanosleep, (s64)&delay, 0, 0);
	}
}
