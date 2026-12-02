// SPDX-License-Identifier: Apache-2.0
#ifndef FX3_PID1_DIAG_HELPER_H
#define FX3_PID1_DIAG_HELPER_H

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static int kmsg_fd = -1;
static int proc_fd = -1;

static long long boot_ms(void)
{
	struct timespec now;

	if (clock_gettime(CLOCK_BOOTTIME, &now) < 0)
		return LLONG_MAX;
	return (long long)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

static void pause_ms(long ms)
{
	struct timespec delay = { .tv_sec = ms / 1000,
				  .tv_nsec = ms % 1000 * 1000000 };

	while (nanosleep(&delay, &delay) < 0 && errno == EINTR)
		;
}

static void mark(const char *fmt, ...)
{
	char detail[384], line[512];
	va_list ap;
	int n;

	va_start(ap, fmt);
	vsnprintf(detail, sizeof(detail), fmt, ap);
	va_end(ap);
	n = snprintf(line, sizeof(line), "FX3SEL " FX3_DIAG_TAG " t_ms=%lld %s\n",
		     boot_ms(), detail);
	if (n <= 0 || (size_t)n >= sizeof(line))
		return;
	if (kmsg_fd < 0 || write(kmsg_fd, line, n) != n)
		(void)write(STDERR_FILENO, line, n);
}

static int inherited_fd(const char *arg)
{
	char *end;
	long fd;

	errno = 0;
	fd = strtol(arg, &end, 10);
	if (errno || end == arg || *end || fd < 0 || fd > INT_MAX)
		return -1;
	return fcntl((int)fd, F_GETFD) < 0 ? -1 : (int)fd;
}

static int read_attr(int dir, const char *name, char *out, size_t len)
{
	int fd = openat(dir, name, O_RDONLY | O_CLOEXEC);
	int error;
	ssize_t n;

	if (fd < 0)
		return -errno;
	do {
		n = read(fd, out, len - 1);
	} while (n < 0 && errno == EINTR);
	error = errno;
	close(fd);
	if (n < 0)
		return -error;
	while (n && (out[n - 1] == '\n' || out[n - 1] == '\r'))
		n--;
	out[n] = '\0';
	return 0;
}

static int write_attr(int dir, const char *name, const char *value)
{
	int fd = openat(dir, name, O_WRONLY | O_CLOEXEC);
	size_t len = strlen(value);
	ssize_t n;
	int result;

	if (fd < 0)
		return -errno;
	n = write(fd, value, len);
	result = n < 0 ? -errno : (size_t)n != len ? -EIO : 0;
	if (close(fd) < 0 && !result)
		result = -errno;
	return result;
}

static int pid1_root(void)
{
	int fd = openat(proc_fd, "1/root", O_PATH | O_DIRECTORY | O_CLOEXEC);

	return fd < 0 ? -errno : fd;
}

static void init_diagnostics(int argc, char **argv)
{
	int card_fd = -1, rc;
	char boot_id[64];

	if (argc == 4) {
		kmsg_fd = inherited_fd(argv[1]);
		proc_fd = inherited_fd(argv[2]);
		card_fd = inherited_fd(argv[3]);
	}
	if (kmsg_fd < 0)
		kmsg_fd = open("/dev/kmsg", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
	if (proc_fd < 0)
		proc_fd = open("/proc", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (card_fd >= 0)
		close(card_fd);
	rc = read_attr(proc_fd, "sys/kernel/random/boot_id", boot_id, sizeof(boot_id));
	mark("helper_start pid=%ld euid=%ld proc_fd=%d boot_id=%s",
	     (long)getpid(), (long)geteuid(), proc_fd, rc ? "?" : boot_id);
}

#endif
