/*
 * Minimal AArch64 /init.stock fixture for the QEMU-virt execution gate.
 * Writes a token and the inherited fd state to ttyAMA0, then exits.
 * Leak checks run before opening ttyAMA0 so the fixture cannot count its
 * own output descriptor as a wrapper leak.
 */
typedef unsigned long usize;
typedef long s64;
typedef unsigned long u64;
typedef unsigned int u32;
typedef int s32;

#define AT_FDCWD (-100)
#define O_WRONLY 1
#define O_APPEND 02000
#define SYS_openat 56
#define SYS_write 64
#define SYS_fstat 80
#define SYS_getpid 172
#define SYS_exit 93
#define SYS_fcntl 25
#define SYS_nanosleep 101
#define EINTR 4

struct arm64_stat {
	u64 st_dev; u64 st_ino; u32 st_mode; u32 st_nlink;
	u32 st_uid; u32 st_gid; u64 st_rdev; u64 p1;
	s64 st_size; s32 st_blksize; s32 p2; s64 st_blocks;
	s64 a1; s64 a2; s64 m1; s64 m2; s64 c1; s64 c2;
	u32 u1; u32 u2;
};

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
	while (s[n])
		n++;
	return n;
}

static void puts_fd(s64 fd, const char *s)
{
	usize left = slen(s);
	while (left) {
		s64 r = sc3(SYS_write, fd, (s64)s, (s64)left);
		if (r == -EINTR)
			continue;
		if (r <= 0)
			return;
		s += r;
		left -= (usize)r;
	}
}

static void put_u64(s64 fd, u64 n)
{
	char b[24];
	usize p = 24;
	do {
		b[--p] = (char)('0' + (n % 10));
		n /= 10;
	} while (n);
	sc3(SYS_write, fd, (s64)&b[p], (s64)(24 - p));
}

static void put_hex(s64 fd, u64 n)
{
	char b[18];
	usize i;
	b[0] = '0';
	b[1] = 'x';
	for (i = 0; i < 16; i++) {
		u32 v = (u32)((n >> ((15 - i) * 4)) & 0xf);
		b[2 + i] = (char)(v < 10 ? '0' + v : 'a' + v - 10);
	}
	sc3(SYS_write, fd, (s64)b, 18);
}

void _start(void)
{
	int leaked[8];
	int nleak = 0;
	int i;
	s64 fd;

	/* Must run before opening the output tty. */
	for (i = 3; i < 32; i++) {
		if (sc3(SYS_fcntl, i, 1, 0) != -9) {
			if (nleak < 8)
				leaked[nleak] = i;
			nleak++;
		}
	}

	fd = sc4(SYS_openat, AT_FDCWD, (s64)"/dev/ttyAMA0", O_WRONLY | O_APPEND, 0);
	if (fd < 0)
		fd = sc4(SYS_openat, AT_FDCWD, (s64)"/dev/console", O_WRONLY | O_APPEND, 0);
	if (fd < 0)
		fd = 1;

	puts_fd(fd, "\nFX3H0_VM_EXEC_TOKEN pid=");
	put_u64(fd, (u64)sc0(SYS_getpid));
	puts_fd(fd, "\n");
	for (i = 0; i < 3; i++) {
		struct arm64_stat st;
		s64 r = sc3(SYS_fstat, i, (s64)&st, 0);
		puts_fd(fd, "FD ");
		put_u64(fd, (u64)i);
		if (r < 0) {
			puts_fd(fd, " ERR\n");
		} else {
			puts_fd(fd, " mode=");
			put_hex(fd, st.st_mode);
			puts_fd(fd, " rdev=");
			put_hex(fd, st.st_rdev);
			puts_fd(fd, "\n");
		}
	}
	puts_fd(fd, "LEAKS_BEFORE_OUTPUT");
	if (nleak == 0) {
		puts_fd(fd, " none");
	} else {
		for (i = 0; i < nleak && i < 8; i++) {
			puts_fd(fd, " ");
			put_u64(fd, (u64)leaked[i]);
		}
	}
	puts_fd(fd, "\n");

	{
		struct timespec { s64 s; s64 n; } ts = { 1, 0 };
		sc3(SYS_nanosleep, (s64)&ts, 0, 0);
	}
	sc1(SYS_exit, 0);
}
