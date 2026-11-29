typedef unsigned long u64;
typedef unsigned int u32;

#define SYS_openat 56
#define SYS_write 64
#define SYS_nanosleep 101
#define SYS_reboot 142
#define AT_FDCWD (-100)
#define O_WRONLY 1
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567

struct timespec { long sec; long nsec; };

static inline long syscall3(long n, long a, long b, long c)
{
	register long x0 asm("x0") = a;
	register long x1 asm("x1") = b;
	register long x2 asm("x2") = c;
	register long x8 asm("x8") = n;
	asm volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x8) : "memory");
	return x0;
}

static inline long syscall4(long n, long a, long b, long c, long d)
{
	register long x0 asm("x0") = a;
	register long x1 asm("x1") = b;
	register long x2 asm("x2") = c;
	register long x3 asm("x3") = d;
	register long x8 asm("x8") = n;
	asm volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x8) : "memory");
	return x0;
}

static u64 strlen_(const char *s)
{
	u64 n = 0;
	while (s[n]) n++;
	return n;
}

static void kmsg(const char *s)
{
	long fd = syscall4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg", O_WRONLY, 0);
	if (fd >= 0) {
		syscall3(SYS_write, fd, (long)s, strlen_(s));
	}
}

void _start(void)
{
	struct timespec ts = { 3, 0 };
	kmsg("6,0,0,-;FINDX3_515_INIT_START\n");
	kmsg("6,0,0,-;FINDX3_515_INIT_PSTORE_MARKER\n");
	syscall3(SYS_nanosleep, (long)&ts, 0, 0);
	kmsg("6,0,0,-;FINDX3_515_INIT_REBOOT\n");
	syscall4(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2,
		LINUX_REBOOT_CMD_RESTART, 0);
	for (;;) { }
}
